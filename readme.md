# 元宝免费 API（个人构建版）

这是基于本仓库维护的腾讯元宝 OpenAI 兼容 API 服务。后续安装包和 Docker 镜像均由本仓库的 GitHub Actions 自动构建，不需要克隆上游仓库，也不需要自己编译。

- **你的仓库：** https://github.com/xxcccccccdswvbna/yuanbao-free-api
- **构建记录与非 Docker 安装包：** https://github.com/xxcccccccdswvbna/yuanbao-free-api/actions
- **Docker 镜像：** `ghcr.io/xxcccccccdswvbna/yuanbao-free-api:latest`
- **服务端口：** `8000`
- **API 地址：** `http://服务器IP:8000/v1`

> 使用前请注意：本项目通过浏览器自动化访问腾讯元宝，存在账号风控或封禁风险。仅供学习研究，请自行遵守腾讯元宝使用条款。请勿将服务端口直接暴露到公网；API Key 请设置为自己的随机密钥。

---

## 一、最简单的安装方式：Docker（推荐）

适用于已安装 Docker Engine 和 Docker Compose 插件的 Linux 服务器/NAS。支持 `linux/amd64` 和 `linux/arm64`。

### 不使用 Compose：直接运行 Docker 命令（更简单）

如果服务器只有 Docker Engine、没有 Docker Compose 插件，直接复制下面整段命令即可。它会自动生成并保存 API Key、创建持久化数据卷、拉取镜像并启动容器：

```bash
mkdir -p ~/yuanbao-free-api
cd ~/yuanbao-free-api

# 首次运行时生成 API Key；后续重建容器会沿用同一个 Key
if [ ! -f .env ]; then
  echo "API_KEYS=sk-$(openssl rand -hex 24)" > .env
fi
. ./.env

docker pull ghcr.io/xxcccccccdswvbna/yuanbao-free-api:latest
docker volume create yuanbao-data >/dev/null
docker rm -f yuanbao-free-api 2>/dev/null || true
docker run -d \
  --name yuanbao-free-api \
  --restart unless-stopped \
  -p 8000:8000 \
  -e API_KEYS="$API_KEYS" \
  -e QRCODE_PATH=/data/qrcode.png \
  -v yuanbao-data:/data \
  ghcr.io/xxcccccccdswvbna/yuanbao-free-api:latest

echo "你的 API Key：$API_KEYS"
docker logs -f yuanbao-free-api
```

首次启动后，查看日志中的二维码并使用微信扫码登录。按 `Ctrl+C` 只会退出日志查看，不会停止后台容器。API Key 保存在 `~/yuanbao-free-api/.env`，二维码数据保存在 Docker 卷 `yuanbao-data` 中。

常用管理命令：

```bash
# 查看日志
docker logs -f yuanbao-free-api

# 查看运行状态
docker ps --filter name=yuanbao-free-api

# 重启
docker restart yuanbao-free-api

# 停止
docker stop yuanbao-free-api

# 更新镜像并重建容器（保留 API Key 和二维码数据）
cd ~/yuanbao-free-api
. ./.env
docker pull ghcr.io/xxcccccccdswvbna/yuanbao-free-api:latest
docker rm -f yuanbao-free-api
docker run -d --name yuanbao-free-api --restart unless-stopped -p 8000:8000 -e API_KEYS="$API_KEYS" -e QRCODE_PATH=/data/qrcode.png -v yuanbao-data:/data ghcr.io/xxcccccccdswvbna/yuanbao-free-api:latest
```

上面的命令不依赖 Compose。若镜像拉取提示 `denied`，请按下方“如果拉取镜像提示 denied”说明登录 GHCR。

---

### 1. 创建部署目录并下载本仓库的配置

直接复制执行：

```bash
mkdir -p ~/yuanbao-free-api
cd ~/yuanbao-free-api
curl -fL -o docker-compose.yml https://raw.githubusercontent.com/xxcccccccdswvbna/yuanbao-free-api/main/docker-compose.yml
```

### 2. 自动生成你自己的 API Key

```bash
echo "API_KEYS=sk-$(openssl rand -hex 24)" > .env
cat .env
```

请保存终端显示的密钥。以后调用 API 时要使用它，不要把它发给别人。

### 3. 启动服务

```bash
docker compose pull
docker compose up -d
docker compose logs -f
```

首次启动会初始化 Chromium 浏览器，并在日志中显示微信扫码二维码。使用微信扫码登录腾讯元宝。看到登录成功相关日志后，按 `Ctrl+C` 退出日志查看即可，容器会继续在后台运行。

常用管理命令（先进入部署目录 `cd ~/yuanbao-free-api`）：

```bash
# 查看运行状态
docker compose ps

# 查看实时日志
docker compose logs -f

# 重启
docker compose restart

# 停止
docker compose down

# 更新到本仓库最新镜像
docker compose pull && docker compose up -d
```

二维码文件保存在 Docker 持久化卷中，容器重建不会因为普通更新而删除该卷。

### 4. 调用 API

- **Base URL：** `http://服务器IP:8000/v1`
- **API Key：** 第 2 步生成并保存在 `.env` 中的 `sk-...`
- **聊天接口：** `POST /v1/chat/completions`

在支持 OpenAI 兼容接口的客户端中，按上面填写 Base URL 和 API Key 即可。请先确认客户端与服务器处于可互通的网络。

### 如果拉取镜像提示 denied

GHCR 镜像若尚未设为公开，需要先登录 GitHub Container Registry，并使用具有 `read:packages` 权限的 GitHub Personal Access Token：

```bash
echo "你的GitHub_Personal_Access_Token" | docker login ghcr.io -u xxcccccccdswvbna --password-stdin
```

不要把 Token 写进公开文件或发到聊天群。登录成功后重新执行 `docker compose pull`。

---

## 二、不使用 Docker：Linux 安装包

适用于 Debian/Ubuntu 等 Linux 系统。这个版本不是单文件绿色程序：安装脚本会创建 Python 虚拟环境、安装项目依赖，并安装 Playwright Chromium 及其系统依赖。

### 1. 下载本仓库最新成功构建的安装包

打开：

**https://github.com/xxcccccccdswvbna/yuanbao-free-api/actions**

进入最上方最新的 **成功（绿色勾）** 的 `Build and Release` 记录，在页面底部的 **Artifacts** 区域下载：

- `yuanbao-free-api-linux`：里面包含 `yuanbao-free-api-linux.tar.gz`、ZIP 和 SHA256 校验文件。

注意：不要下载失败或仍在运行的构建记录。每次推送代码后，Actions 会自动生成新安装包。

### 2. 安装系统基础依赖

Debian/Ubuntu 执行：

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip curl unzip
```

### 3. 解压并安装

把下载的 `yuanbao-free-api-linux.tar.gz` 上传到 Linux 服务器，然后在文件所在目录执行：

```bash
tar -xzf yuanbao-free-api-linux.tar.gz
cd yuanbao-free-api
chmod +x install.sh start.sh
./install.sh
```

安装脚本会自动创建 `.venv`、安装 Python 依赖和 Chromium。安装 Chromium 系统依赖时会请求 sudo 权限。

### 4. 设置自己的 API Key 并启动

安装脚本会从 `.env.example` 生成 `.env`。执行：

```bash
nano .env
```

把 `API_KEYS=` 改成你自己的随机密钥，例如：

```ini
API_KEYS=sk-请替换成你自己的长随机密钥
```

保存后启动：

```bash
./start.sh
```

首次启动时，在终端查看二维码并使用微信扫码登录。服务默认监听 `0.0.0.0:8000`。保持终端会话运行即可；关闭终端会停止前台服务。

---

## 三、模型与接口

OpenAI 兼容接口：

- Base URL：`http://服务器IP:8000/v1`
- 认证方式：`Authorization: Bearer 你的API_KEY`
- 聊天接口：`POST /v1/chat/completions`

当前项目支持的模型名称：

| 模型 | 说明 |
|---|---|
| `deepseek-v3` | DeepSeek V3 |
| `deepseek-r1` | DeepSeek R1 |
| `deepseek-v3-search` | DeepSeek V3（搜索） |
| `deepseek-r1-search` | DeepSeek R1（搜索） |
| `hunyuan` | 混元 |
| `hunyuan-t1` | 混元 T1 |
| `hunyuan-search` | 混元（搜索） |
| `hunyuan-t1-search` | 混元 T1（搜索） |

---

## 四、更新与下载入口

- **Docker 更新：** 在部署目录执行 `docker compose pull && docker compose up -d`。
- **非 Docker 安装包：** 每次构建成功后，到 [Actions 页面](https://github.com/xxcccccccdswvbna/yuanbao-free-api/actions) 下载最新成功构建的 Artifact。
- **源码与配置：** [本仓库 main 分支](https://github.com/xxcccccccdswvbna/yuanbao-free-api)。

## 五、安全提醒

1. 请务必修改默认 API Key，不要使用示例密钥。
2. 不要把 `.env`、GitHub Token、元宝登录二维码或账号 Cookie 上传到仓库。
3. 默认端口为 `8000`。建议仅在可信局域网内使用；如需远程访问，请通过 VPN 或带认证的反向代理，不要直接裸露公网。
4. 首次扫码登录由腾讯元宝账号本人完成。登录失败时先查看容器/终端日志。
