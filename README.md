# 闲鱼自动客服

在闲鱼上自动回买家消息的机器人，配一个只读工作台看聊天记录。

基于 [shaxiu/XianyuAutoAgent](https://github.com/shaxiu/XianyuAutoAgent) 改造，主要变更见文末。

```
买家消息 ──► WebSocket ──► 意图识别(LLM) ──► 议价/咨询/售后 Agent ──► 回复
                                │
                                ├──► SQLite ──► 工作台(只读)
                                └──► 飞书告警(可选)
```

## 组成

| 目录 | 说明 |
|---|---|
| `XianyuAutoAgent/` | 机器人本体。连闲鱼 WebSocket，收消息、判意图、调大模型回复 |
| `dashboard/` | 工作台。FastAPI + Vue 3，只读打开机器人的 SQLite 看会话 |
| `deploy/` | Linux systemd 服务单元，负责后台运行和失败重启 |

## 快速开始（本地）

```bash
cd XianyuAutoAgent
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt      # Windows
# .venv/bin/python -m pip install -r requirements.txt        # Linux/Mac

cp .env.example .env
# 编辑 .env，填 API_KEY 和 COOKIES_STR

.venv/Scripts/python main.py
```

工作台另开一个终端：

```bash
cd dashboard
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt      # Windows
# .venv/bin/python -m pip install -r requirements.txt        # Linux/Mac
cd web && npm ci && npm run build && cd ..
.venv/Scripts/python server.py                               # Windows
# .venv/bin/python server.py                                 # Linux/Mac
```

机器人与工作台是两个独立进程。本地开发时分别放在两个终端运行；工作台前端
只在首次安装或修改 Vue 源码后需要重新构建。

## 部署到服务器

见 [DEPLOY.md](DEPLOY.md)。服务器使用 systemd 管理机器人和工作台两个服务，
支持开机启动、失败重启和 journald 日志。2GB 内存的机器足够。

## 必填配置

| 项 | 从哪来 |
|---|---|
| `API_KEY` | [DeepSeek](https://platform.deepseek.com) 或[百炼](https://bailian.console.aliyun.com) |
| `COOKIES_STR` | 浏览器登录 goofish.com → F12 → Network → 任一请求的完整 cookie |

其余配置项在 [.env.example](XianyuAutoAgent/.env.example) 里有注释说明。

**Cookie 会过期**，失效或触发风控时机器人会主动退出（配了飞书则告警）。
需要人工过一遍滑块，重新复制 cookie 填进 `.env` 再重启。

程序会持久化 `XIANYU_DEVICE_ID`，并让 Token、普通 HTTP 与 WebSocket 请求使用
一致的 Chrome 主版本，减少因每次启动更换设备身份、请求头版本不一致造成的误判。
Windows 会自动读取本机 Chrome 版本；Linux 可在 `.env` 中设置
`XIANYU_CHROME_MAJOR`。`RGV587` 属于服务端账号/会话校验，新 Cookie 重试一次仍失败时
程序会停止请求，需等网页端“消息”恢复正常后再启动。

## 它怎么回消息

**意图识别**走大模型（[XianyuAgent.py](XianyuAutoAgent/XianyuAgent.py) 的 `IntentRouter`），
只保留一条零歧义短路：买家直接报数字 → 议价。其余全交给 LLM 判断。

早期版本用关键词表短路，对口语化问法（"这咋买""多少米"）覆盖不足，
且"技术词优先"会把"这个型号能便宜点吗"误判成技术咨询。

分出四类，各走各的提示词：

| 意图 | 处理 |
|---|---|
| `price` | 议价。温度随轮次递增，越谈越松口 |
| `tech` | 商品属性咨询（格式、数量、能否商用） |
| `default` | 打招呼、发货、售后 |
| `no_reply` | 试探 AI 身份、诱导改指令、无关话题 → 不回复 |

**提示词在 [prompts/](XianyuAutoAgent/prompts/)**，改完重启即可，不用改代码。
它们会读商品描述里的 `desc` 字段——你在闲鱼后台写的售后承诺、卖点，
AI 答质保和挡价时会引用，所以商品描述写得越具体，回复越准。

## 飞书告警（可选）

不配则完全静默，不影响运行。配置见 [飞书机器人Webhook接入教程.md](飞书机器人Webhook接入教程.md)。

会推送：Cookie 失效、触发风控、心跳超时、订单状态变化、
买家提到退款 / 情绪负面 / 议价超阈值。

## 工作台

只读，独立进程，机器人挂了也能看历史。默认只绑 `127.0.0.1`，
远程访问用 SSH 隧道：

```bash
ssh -L 8080:localhost:8080 user@server
```

里面是买家的聊天记录和昵称。真要对外暴露必须设 `DASHBOARD_TOKEN`，
否则 [server.py](dashboard/server.py) 会拒绝启动。

## 安全

- **凭据不进仓库**：`.env`、`*.db`、日志都在 [.gitignore](.gitignore) 里。
  如果 fork 后要推公开仓库，先确认 `git status` 里没有这些文件
- **日志脱敏**：Token 和 Cookie 写日志前过 `redact()`，不会明文落盘
- **工作台只读**：SQLite 连接串带 `mode=ro`，物理上写不进去
- **非交互环境保护**：后台部署时检测到 stdin 不是终端，
  需要人工输入的场景直接退出而不是挂住

## 相对上游的改动

| 变更 | 原因 |
|---|---|
| 意图识别改为全走 LLM | 关键词短路误判率高 |
| msgpack 库替换手写解码器 | 200 行手写实现换成 20 行 |
| 提示词重写 | 上游是音响店话术，且"每句≤10字"的约束让回复很像机器 |
| 价格单位修正 | `soldPrice` 是元不是分，兜底路径多除了 100 |
| 新增工作台 | 上游只有日志，没法回看会话 |
| 新增飞书告警 | Cookie 失效时无感知 |
| 日志脱敏、`.env` 原子写入、工作台鉴权 | 见上方安全一节 |
