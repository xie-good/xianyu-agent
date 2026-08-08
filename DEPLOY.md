# 部署到服务器（Docker）

以 DigitalOcean Ubuntu 24.04 / 1vCPU 2GB 为例。整套跑下来占用约 200MB 内存。

---

## 一、装 Docker

```bash
ssh root@你的服务器IP

curl -fsSL https://get.docker.com | sh
docker --version
docker compose version
```

Ubuntu 24.04 的官方脚本会一并装上 compose 插件。

---

## 二、传代码

代码里有 Cookie 和 API Key（在 `.env` 里，已被 `.gitignore` 排除），**仓库必须设为私有**。

```bash
# 本地：先把代码推上去
cd f:\闲鱼自动发货
git init                      # 若还没初始化
git add .
git commit -m "闲鱼自动客服 + 只读工作台"
git remote add origin git@github.com:你的用户名/你的私有仓库.git
git push -u origin main
```

```bash
# 服务器：拉下来
mkdir -p /opt && cd /opt
git clone git@github.com:你的用户名/你的私有仓库.git xianyu
cd xianyu
```

---

## 三、配置

`.env` 不进 git，要在服务器上单独建。注意路径是 `config/` 而非项目内——
容器里 Cookie 续期用 `os.replace` 原子替换会换掉 inode，单文件挂载会失效，
所以挂的是整个目录。

```bash
mkdir -p config
cp XianyuAutoAgent/.env.example config/.env
vim config/.env
```

必填两项：

| 项 | 从哪来 |
|---|---|
| `API_KEY` | DeepSeek / 百炼平台申请 |
| `COOKIES_STR` | 浏览器登录 goofish.com → F12 → Network → 任一请求的完整 cookie |

`MODEL_BASE_URL` 和 `MODEL_NAME` 按你用的模型填（当前是 `https://api.deepseek.com` + `deepseek-chat`）。

**目录权限** —— 容器内以 UID 1000 运行，需要写 `config/` 和 `data/`：

```bash
mkdir -p XianyuAutoAgent/data
chown -R 1000:1000 config XianyuAutoAgent/data
chmod 600 config/.env        # 只有属主可读，里面是全套凭据
```

---

## 四、启动

```bash
docker compose up -d --build      # 首次，约 3-5 分钟
docker compose logs -f bot
```

看到这几行说明正常：

```
已加载 .env 配置
成功加载所有提示词
Token获取成功
连接注册完成
```

---

## 五、看工作台

工作台**不对公网开放**（compose 里绑的是 `127.0.0.1:8080`，公网扫不到）。
用 SSH 隧道访问：

```bash
# 在你自己的电脑上执行，保持这个窗口开着
ssh -L 8080:localhost:8080 root@你的服务器IP
```

然后本地浏览器打开 <http://localhost:8080>

---

## 日常运维

### 换 Cookie（最高频）

Cookie 失效或触发风控时，机器人会**主动退出**（非交互环境下不会挂住等输入）。
飞书配了的话会收到告警。

```bash
# 浏览器过一遍滑块，复制新 cookie
vim /opt/xianyu/config/.env
docker compose restart bot
```

### 改提示词

`prompts/` 是挂载进去的，改完重启即可，不用 rebuild：

```bash
vim /opt/xianyu/XianyuAutoAgent/prompts/price_prompt.txt
docker compose restart bot
```

### 改代码

```bash
cd /opt/xianyu
git pull
docker compose up -d --build
```

### 看日志

```bash
docker compose logs -f bot          # 实时
docker compose logs --tail=100 bot  # 最近 100 行
```

日志按 10MB × 3 份轮转，不会撑爆磁盘。

### 备份

数据库和配置是全部家当：

```bash
tar czf ~/xianyu-backup-$(date +%F).tar.gz \
    /opt/xianyu/config /opt/xianyu/XianyuAutoAgent/data
```

---

## 可选：飞书告警

建飞书群 → 设置 → 群机器人 → 添加自定义机器人 → 复制 Webhook，
填进 `config/.env`：

```
FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/xxxx
```

会推送的事件：Cookie 失效、触发风控、心跳超时、订单状态变化、
买家提到退款/情绪负面/议价超 5 轮。

不填则完全静默，不影响机器人运行。

---

## 可选：工作台开公网

**不推荐** —— 里面是买家的聊天记录和昵称，属于他人隐私，且是明文 HTTP。
除非你确实需要在手机上随时看，否则用 SSH 隧道。

真要开：

```bash
# 1. 生成令牌
docker compose run --rm dashboard python -c "import secrets;print(secrets.token_urlsafe(32))"

# 2. 填进 docker-compose.yml 的 dashboard.environment
#    DASHBOARD_TOKEN: 刚才生成的值

# 3. 端口改成对外
#    ports: - "8080:8080"

docker compose up -d
```

访问时带令牌：`http://服务器IP:8080/?token=你的令牌`
（令牌会存进浏览器 localStorage 并从地址栏抹掉）

没设 `DASHBOARD_TOKEN` 就对外暴露的话，server.py 会拒绝启动。

---

## 排查

**机器人反复重启** —— `docker compose logs bot` 看退出原因。
最常见是 Cookie 失效，需要人工过滑块。

**工作台 500 报 `no such column: user_name`** ——
机器人还没启动过，数据库缺列。先 `docker compose up -d bot` 跑一次。

**工作台空白** —— 数据库里还没数据，等买家发消息，或
`docker compose exec dashboard python -c "import sqlite3;print(sqlite3.connect('/data/chat_history.db').execute('select count(*) from messages').fetchone())"`

**容器起不来报权限错误** —— `chown -R 1000:1000 config XianyuAutoAgent/data`
