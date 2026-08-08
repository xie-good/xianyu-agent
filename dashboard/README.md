# 闲鱼客服工作台

只读监控面板，独立于机器人进程运行。以只读模式打开机器人的 SQLite 数据库，展示会话历史、聊天记录、商品缓存。

**不写库、不调机器人**。机器人挂了依然能看历史数据。

## 安装

后端：

```bash
cd dashboard
pip install -r requirements.txt
```

前端（需要 Node.js 18+）：

```bash
cd web
npm install
npm run build
```

## 运行

```bash
cd dashboard
python server.py
```

打开 http://127.0.0.1:8080

只绑本机。服务器上要远程访问用 SSH 隧道：

```bash
ssh -L 8080:localhost:8080 user@your-server
```

## 前端开发

改前端时不用每次 build：

```bash
# 终端 1：后端
python server.py

# 终端 2：前端热更新
cd web && npm run dev
```

访问 Vite 给出的地址（通常 5173），API 请求会自动代理到 8080。

## 配置

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `DASHBOARD_DB_PATH` | `../XianyuAutoAgent/data/chat_history.db` | 数据库路径 |
| `DASHBOARD_PORT` | `8080` | 监听端口 |

## API

| 路由 | 返回 |
|---|---|
| `GET /api/chats` | 会话列表（买家昵称、商品、消息数、议价轮次） |
| `GET /api/chats/{id}` | 单个会话的完整对话 |
| `GET /api/items` | 商品缓存（排查价格问题用） |
| `GET /api/stats` | 概览数字 |
| `GET /api/docs` | Swagger 文档 |

## 已知限制

- **买家昵称**依赖 `messages.user_name` 列，该列是后加的。此前的旧数据没有值，会回退显示 `user_id`。
- **被判定"无需回复"的买家消息不入库**（机器人在写库前就 return 了），这些消息在工作台上看不到。
- 数据每 10 秒轮询刷新一次，不是实时推送。
