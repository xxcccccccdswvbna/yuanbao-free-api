"""浏览器管理器模块"""

import asyncio
import logging
from typing import Dict, Optional

from playwright.async_api import Browser, Page, async_playwright

from src.config import settings
from src.utils.qr_utils import print_qr_to_terminal

logger = logging.getLogger(__name__)


class BrowserManager:
    """浏览器管理器 - 单例模式"""

    _instance = None
    _lock = asyncio.Lock()

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not hasattr(self, "initialized"):
            self.browser: Optional[Browser] = None
            self.page: Optional[Page] = None
            self.playwright = None
            self._route_handler = None
            self._is_logged_in = False
            self._initialized = True

    async def ensure_browser(self):
        """确保浏览器已初始化"""
        async with self._lock:
            if self.browser is None or self.page is None:
                await self._init_browser()

    async def _init_browser(self):
        """初始化浏览器"""
        if self.playwright is None:
            self.playwright = await async_playwright().start()

        if self.browser is None:
            self.browser = await self.playwright.chromium.launch(headless=True)

        if self.page is None:
            self.page = await self.browser.new_page()
            await self._load_page()

    async def _load_page(self):
        """预加载页面"""
        logger.info("[Browser] 预加载 Yuanbao 页面...")
        try:
            await self.page.goto(settings.page_url, timeout=settings.page_timeout)
            await self.page.wait_for_timeout(3000)
            logger.info("[Browser] 页面加载完成")
        except Exception as e:
            logger.error(f"[Browser] 页面加载失败: {e}")
            raise

    async def _dismiss_blocking_dialog(self) -> None:
        """关闭遮挡登录入口的公告/提示弹窗；不盲目点击弹窗内容。"""
        dialog = self.page.locator(".t-dialog__position:visible").first
        try:
            if await dialog.count() == 0:
                return

            close_candidates = [
                dialog.locator(".t-dialog__close"),
                dialog.locator('[aria-label="关闭"]'),
                dialog.locator('[aria-label="Close"]'),
                dialog.get_by_role("button", name="关闭"),
                dialog.get_by_role("button", name="我知道了"),
                dialog.get_by_role("button", name="稍后再说"),
            ]
            for candidate in close_candidates:
                try:
                    if await candidate.count() and await candidate.first.is_visible():
                        await candidate.first.click(timeout=3000)
                        await dialog.wait_for(state="hidden", timeout=5000)
                        logger.info("[Browser] 已关闭遮挡登录入口的提示弹窗")
                        return
                except Exception:
                    continue

            dialog_text = (await dialog.inner_text(timeout=2000)).strip().replace("\\n", " ")
            logger.warning(
                "[Browser] 页面存在未自动关闭的弹窗，登录入口可能被遮挡；弹窗内容：%s",
                dialog_text[:240] or "(无文本)",
            )
        except Exception as e:
            logger.debug("[Browser] 检查提示弹窗时出现异常: %s", e)

    async def _find_login_trigger(self):
        """定位真正的登录入口，避免把页面 logo 当成登录按钮。"""
        candidates = [
            self.page.get_by_role("button", name="登录", exact=True),
            self.page.get_by_text("登录", exact=True),
            self.page.get_by_role("button", name="微信登录"),
            self.page.locator('[class*="login"] button'),
            self.page.locator('[class*="login"][role="button"]'),
        ]
        for candidate in candidates:
            try:
                if await candidate.count():
                    for index in range(min(await candidate.count(), 5)):
                        item = candidate.nth(index)
                        if await item.is_visible() and await item.is_enabled():
                            return item
            except Exception:
                continue
        return None

    async def login(self) -> Dict:
        """执行登录流程，返回二维码信息。"""
        await self.ensure_browser()

        try:
            await self._dismiss_blocking_dialog()

            # 有些页面会直接展示二维码；先检查，避免重复点击登录入口。
            iframe_frame = self.page.frame_locator("iframe")
            qrcode_locator = iframe_frame.get_by_role("img").first
            qr_ready = False
            try:
                await qrcode_locator.wait_for(state="visible", timeout=1500)
                qr_ready = True
            except Exception:
                pass

            if not qr_ready:
                login_button = await self._find_login_trigger()
                if login_button is None:
                    logger.error(
                        "[Browser] 未找到明确的“登录”入口。为避免误点页面 logo，已停止自动点击。"
                    )
                    return {
                        "success": False,
                        "message": "未找到登录入口；请检查元宝页面是否有公告弹窗或页面结构已变化",
                    }

                await login_button.click(timeout=10000)
                await qrcode_locator.wait_for(state="visible", timeout=15000)

            await qrcode_locator.screenshot(path=settings.qrcode_path)
            logger.info("[Browser] 二维码已保存至 %s", settings.qrcode_path)
            print_qr_to_terminal(settings.qrcode_path)

            logger.info("[Browser] 等待扫码完成...")
            try:
                await qrcode_locator.wait_for(state="detached", timeout=settings.login_timeout)
                logger.info("[Browser] 二维码已消失，正在确认登录状态...")
                await self.page.wait_for_timeout(1500)
                self._is_logged_in = True
                return {
                    "success": True,
                    "message": "登录成功",
                    "qrcode_path": settings.qrcode_path,
                }
            except Exception:
                logger.warning("[Browser] 等待扫码完成超时或二维码仍未消失")
                return {
                    "success": False,
                    "message": "扫码超时或未检测到登录成功",
                    "qrcode_path": settings.qrcode_path,
                }
        except Exception as e:
            logger.error("[Browser] 登录失败: %s", e)
            return {
                "success": False,
                "message": f"登录失败: {str(e)}",
            }

    async def get_headers(self) -> Optional[Dict]:
        """刷新元宝页面，并等待真正携带 x-uskey 的请求头。"""
        await self.ensure_browser()
        captured_headers: Dict[str, str] = {}
        headers_event = asyncio.Event()

        async def handle_request(request):
            nonlocal captured_headers
            if settings.header_api_pattern not in request.url:
                return

            # request.headers 会省略 Cookie 等安全相关请求头；必须使用 all_headers()
            # 才能把浏览器会话凭证一并传给后续的元宝业务 API。
            raw_headers = await request.all_headers()
            # HTTP/2 pseudo-headers (e.g. :authority) are protocol control
            # fields, not ordinary headers; httpx must construct these itself.
            # Also omit hop-by-hop fields and Host, which belongs to the
            # destination URL and is generated by the HTTP client.
            hop_by_hop = {
                "connection",
                "keep-alive",
                "proxy-authenticate",
                "proxy-authorization",
                "te",
                "trailer",
                "transfer-encoding",
                "upgrade",
                "host",
            }
            headers = {
                key: value
                for key, value in raw_headers.items()
                if not key.startswith(":") and key.lower() not in hop_by_hop
            }
            if headers.get("x-uskey") and not captured_headers.get("x-uskey"):
                captured_headers = dict(headers)
                cookie_names = {
                    item.split("=", 1)[0].strip()
                    for item in headers.get("cookie", "").split(";")
                    if "=" in item
                }
                logger.info(
                    "[Browser] 已捕获认证请求头 from %s (cookie=%s, hy_user=%s, hy_token=%s)",
                    request.url,
                    bool(headers.get("cookie")),
                    "hy_user" in cookie_names,
                    "hy_token" in cookie_names,
                )
                headers_event.set()

        reload_task = None
        self.page.on("request", handle_request)
        try:
            # 监听器先注册，再刷新页面，避免漏掉页面加载初期的认证请求。
            reload_task = asyncio.create_task(
                self.page.reload(wait_until="domcontentloaded", timeout=30000)
            )

            try:
                await asyncio.wait_for(
                    headers_event.wait(),
                    timeout=max(float(settings.header_timeout), 20.0),
                )
            except asyncio.TimeoutError:
                logger.error(
                    "[Browser] 等待 x-uskey 请求头超时（%.1f 秒）",
                    max(float(settings.header_timeout), 20.0),
                )

            if reload_task and not reload_task.done():
                # 请求头已捕获即可继续；否则也要收尾，不能留下后台 reload 任务。
                reload_task.cancel()
            if reload_task:
                try:
                    await reload_task
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    logger.warning("[Browser] 刷新元宝页面时出现异常: %s", e)

        except Exception as e:
            logger.error("[Browser] 获取请求头失败: %s", e)
        finally:
            self.page.remove_listener("request", handle_request)
            if reload_task and not reload_task.done():
                reload_task.cancel()
                try:
                    await reload_task
                except BaseException:
                    pass

        return captured_headers if captured_headers.get("x-uskey") else None

    async def get_cookies(self) -> Dict[str, str]:
        """获取 Cookie

        Returns:
            Dict[str, str]: Cookie 字典
        """
        await self.ensure_browser()

        if not self.page:
            return {}

        cookies = await self.page.context.cookies()
        return {c["name"]: c["value"] for c in cookies}

    async def close(self):
        """关闭浏览器"""
        async with self._lock:
            tasks = []
            if self.page:
                tasks.append(self.page.close())
                self.page = None
            if self.browser:
                tasks.append(self.browser.close())
                self.browser = None
            if self.playwright:
                tasks.append(self.playwright.stop())
                self.playwright = None
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)


# 全局单例
browser_manager = BrowserManager()
