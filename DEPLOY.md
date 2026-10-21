# 部署到 Linux 服务器（Python 虚拟环境 + systemd）

以下以 Ubuntu 24.04、代码目录 `/opt/xianyu`、运行用户 `xianyu` 为例。
机器人和工作台是两个独立进程，由 systemd 负责开机启动、失败重启和日志收集。

---

## 一、安装系统依赖

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip nodejs npm
python3 --version
node --version
```

建议使用 Python 3.12。Node.js 只用于构建工作台前端，构建完成后不需要常驻。

---

## 二、创建用户并取得代码

```bash
sudo useradd --system --create-home --shell /usr/sbin/nologin xianyu || true
sudo mkdir -p /opt/xianyu
sudo chown xianyu:xianyu /opt/xianyu

sudo -u xianyu git clone git@github.com:你的用户名/你的私有仓库.git /opt/xianyu
cd /opt/xianyu
```

仓库中不应包含 `.env`、数据库和日志。部署前可运行 `git status` 再确认一次。

---

## 三、安装机器人

```bash
cd /opt/xianyu/XianyuAutoAgent
sudo -u xianyu python3 -m venv .venv
sudo -u xianyu .venv/bin/python -m pip install --upgrade pip
sudo -u xianyu .venv/bin/python -m pip install -r requirements.txt

sudo -u xianyu cp .env.example .env
sudo -u xianyu mkdir -p data
sudo chmod 600 .env
sudo -u xianyu nano .env
```

必填配置：

| 配置 | 说明 |
|---|---|
| `API_KEY` | DeepSeek 或百炼等兼容接口的密钥 |
| `COOKIES_STR` | 闲鱼网页版请求中的完整 Cookie |
| `MODEL_BASE_URL` | 模型兼容接口地址 |
| `MODEL_NAME` | 模型名称 |

机器人从 `/opt/xianyu/XianyuAutoAgent` 启动，因此会直接读取该目录下的 `.env`、
`prompts/` 和 `data/`。

---

## 四、安装工作台

```bash
cd /opt/xianyu/dashboard
sudo -u xianyu python3 -m venv .venv
sudo -u xianyu .venv/bin/python -m pip install --upgrade pip
sudo -u xianyu .venv/bin/python -m pip install -r requirements.txt

cd /opt/xianyu/dashboard/web
sudo -u xianyu npm ci
sudo -u xianyu npm run build
```

工作台后端会从 `dashboard/web/dist/` 提供构建后的页面，并以只读方式访问
`XianyuAutoAgent/data/chat_history.db`。

---

## 五、先做一次前台检查

```bash
cd /opt/xianyu/XianyuAutoAgent
sudo -u xianyu .venv/bin/python main.py
```

看到 Token 获取成功和 WebSocket 注册完成后按 `Ctrl+C` 停止，再检查工作台：

```bash
cd /opt/xianyu/dashboard
sudo -u xianyu .venv/bin/python server.py
```

服务器本机执行 `curl http://127.0.0.1:8080/api/stats`，能返回 JSON 即可。

---

## 六、安装 systemd 服务

仓库已经提供两个服务单元：

```bash
sudo cp /opt/xianyu/deploy/xianyu-bot.service /etc/systemd/system/
sudo cp /opt/xianyu/deploy/xianyu-dashboard.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now xianyu-bot xianyu-dashboard
sudo systemctl status xianyu-bot xianyu-dashboard --no-pager
```

服务职责：

- `xianyu-bot`：运行机器人；异常退出时限频重启。
- `xianyu-dashboard`：运行只读工作台；默认只监听 `127.0.0.1:8080`。

---

## 七、访问工作台

工作台默认不开放公网。在自己的电脑上建立 SSH 隧道：

```bash
ssh -L 8080:localhost:8080 user@你的服务器IP
```

浏览器打开 <http://127.0.0.1:8080>。

如确实需要监听公网地址，先编辑服务单元并同时设置：

```ini
Environment=DASHBOARD_HOST=0.0.0.0
Environment=DASHBOARD_TOKEN=使用-secrets.token_urlsafe-生成的随机令牌
```

随后执行：

```bash
sudo systemctl daemon-reload
sudo systemctl restart xianyu-dashboard
```

未配置 `DASHBOARD_TOKEN` 时，程序会拒绝绑定非本机地址。

---

## 日常运维

### 查看日志

```bash
sudo journalctl -u xianyu-bot -f
sudo journalctl -u xianyu-dashboard -f
sudo journalctl -u xianyu-bot -n 100 --no-pager
```

### 更新 Cookie

Cookie 失效或触发风控后，机器人会退出并发送飞书告警。更新后重启：

```bash
sudo -u xianyu nano /opt/xianyu/XianyuAutoAgent/.env
sudo systemctl restart xianyu-bot
```

### 修改提示词

```bash
sudo -u xianyu nano /opt/xianyu/XianyuAutoAgent/prompts/price_prompt.txt
sudo systemctl restart xianyu-bot
```

### 更新代码

```bash
cd /opt/xianyu
sudo -u xianyu git pull

sudo -u xianyu XianyuAutoAgent/.venv/bin/python -m pip install \
  -r XianyuAutoAgent/requirements.txt
sudo -u xianyu dashboard/.venv/bin/python -m pip install \
  -r dashboard/requirements.txt

cd dashboard/web
sudo -u xianyu npm ci
sudo -u xianyu npm run build

sudo systemctl restart xianyu-bot xianyu-dashboard
```

### 备份

```bash
sudo systemctl stop xianyu-bot
sudo tar czf ~/xianyu-backup-$(date +%F).tar.gz \
  /opt/xianyu/XianyuAutoAgent/.env \
  /opt/xianyu/XianyuAutoAgent/data
sudo systemctl start xianyu-bot
```

---

## 排查

### 机器人启动失败

```bash
sudo systemctl status xianyu-bot --no-pager
sudo journalctl -u xianyu-bot -n 200 --no-pager
```

重点检查 `.env`、Cookie、模型 API Key、网络连接和文件权限。

### 工作台返回数据库不存在

先启动机器人，让它创建数据库和表结构：

```bash
sudo systemctl start xianyu-bot
ls -l /opt/xianyu/XianyuAutoAgent/data/chat_history.db
```

### 修改服务文件后没有生效

```bash
sudo systemctl daemon-reload
sudo systemctl restart xianyu-bot xianyu-dashboard
```
