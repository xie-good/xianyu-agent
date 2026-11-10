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

### 登录工作台

设置环境变量 `DASHBOARD_TOKEN` 后启动后端，浏览器会先显示登录界面。
输入同一个访问令牌，验证成功后进入工作台；这不是闲鱼账号登录，不需要输入闲鱼密码。
令牌校验独立于数据库，数据库未就绪时会在工作台中显示加载错误。

浏览器保留已验证的令牌供刷新后复用。点击右上角“退出登录”会清除本机保存的令牌和当前会话数据；
服务端变更令牌后，下一次请求会返回登录界面。旧的 `?token=...` 链接仍兼容，载入后会清理地址栏中的令牌。
未设置 `DASHBOARD_TOKEN` 的本机模式保持直接进入工作台。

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
| `DASHBOARD_TOKEN` | 空 | 工作台登录令牌；对外绑定时必填 |

## API

| 路由 | 返回 |
|---|---|
| `GET /api/session` | 校验登录令牌，返回登录状态与是否启用令牌 |
| `GET /api/chats` | 会话列表（买家昵称、商品、消息数、议价轮次） |
| `GET /api/chats/{id}` | 单个会话的完整对话 |
| `GET /api/items` | 商品缓存（排查价格问题用） |
| `GET /api/stats` | 概览数字 |
| `GET /api/docs` | Swagger 文档 |

## 已知限制

- **买家昵称**依赖 `messages.user_name` 列，该列是后加的。此前的旧数据没有值，会回退显示 `user_id`。
- **被判定"无需回复"的买家消息不入库**（机器人在写库前就 return 了），这些消息在工作台上看不到。
- 数据每 10 秒轮询刷新一次，不是实时推送。
