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

工作台登录密码使用 `DASHBOARD_TOKEN` 配置，仍通过访问令牌校验；这不是闲鱼账号登录，不需要输入闲鱼密码。

推荐使用持久化的本地配置：

1. 首次配置时，将 [`.env.example`](<.env.example>) 复制为与 [后端入口](<server.py>) 同目录的 [`.env`](<.env>)；已有文件时只修改需要的项，不要覆盖原配置。
2. 用 UTF-8 保存配置文件，将 `DASHBOARD_TOKEN` 设置为你自己的非空密码。密码只能使用**可打印 ASCII 字符（U+0020–U+007E），且首尾不得有空格**；示例默认留空，不包含可复用的真实密码。
3. 启动或重启后端，在登录页输入同一个密码即可进入工作台。登录校验不依赖数据库，数据库未就绪时会在工作台中显示加载错误。

UTF-8 仅指配置文件编码，不代表浏览器登录支持任意 Unicode 密码。浏览器通过 Fetch 请求头传递密码，
请使用英文字母、数字及常用英文符号；不要使用中文、Emoji、制表符、换行或其他控制字符。

配置只在后端进程启动（模块导入）时加载，修改后必须重启。若启动终端或服务管理器已设置 `DASHBOARD_TOKEN`，
它会优先于本地文件；需要同步修改或移除该进程环境变量，否则仍会使用旧密码。

浏览器保留已验证的令牌供刷新后复用。点击右上角“退出登录”会清除本机保存的令牌和当前会话数据；
服务端变更密码并重启后，下一次请求会返回登录界面。旧的 `?token=...` 链接仍兼容，载入后会清理地址栏中的令牌。
新调用应使用 `X-Dashboard-Token` 请求头，避免把密码写入 URL、历史记录或访问日志。

未配置密码或最终配置值为空时，仍保持本机免登录模式。密码文件以明文保存在本机，已由 [Git 忽略规则](<../.gitignore>) 排除，
不要提交或分享。短密码仅适合可信本机环境；不要将此共享密码模式直接暴露到公网。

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

后端使用 `python-dotenv`，只读取 [工作台本地配置](<.env>)，路径由 [后端入口](<server.py>) 的位置确定，
不受启动工作目录影响，也不会向上搜索或加载机器人项目的配置。优先级为 **显式进程环境变量 > 本地文件 > 默认值**；
显式设置的空字符串同样优先，因此空的 `DASHBOARD_TOKEN` 可覆盖文件中的密码并启用本机免登录模式。
缺少本地文件不会报错，原有纯环境变量启动方式保持兼容。

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `DASHBOARD_DB_PATH` | `../XianyuAutoAgent/data/chat_history.db` | 默认路径相对工作台目录定位；自定义路径建议使用绝对路径，避免随工作目录变化 |
| `DASHBOARD_HOST` | `127.0.0.1` | 监听地址，推荐保持本机回环地址 |
| `DASHBOARD_PORT` | `8080` | 监听端口 |
| `DASHBOARD_TOKEN` | 空 | 工作台登录密码（访问令牌）；可打印 ASCII、首尾无空格；空值为本机免登录模式 |

`DASHBOARD_HOST` 和 `DASHBOARD_PORT` 用于直接运行后端入口；该入口保留无令牌时拒绝对外绑定的检查。
如使用 Uvicorn CLI，自行指定 `--host 127.0.0.1`，不要绕过本机限制。远程访问优先使用上面的 SSH 隧道。

## 后端测试

从仓库根目录运行（Windows PowerShell，已创建工作台虚拟环境时）：

```powershell
.\dashboard\.venv\Scripts\python.exe -m pip install -r dashboard\requirements.txt
.\dashboard\.venv\Scripts\python.exe -m unittest discover -s dashboard\tests -v
```

测试覆盖本地配置定位、环境变量优先级（包括空值）、缺少配置时的兼容行为、登录及数据接口鉴权和本机绑定，
以及消息 ID、等长保留窗口更新、旧表结构兼容和数据库只读保证。
回归使用临时目录及测试数据库，不修改真实密码文件、不读取真实聊天数据库，也不启动服务器。

## API

以下数据和会话接口统一使用 `X-Dashboard-Token` 请求头校验密码；缺少或错误的令牌返回 `401`。
本机免登录模式不要求该请求头，旧的 `?token=...` 方式继续兼容。

| 路由 | 返回 |
|---|---|
| `GET /api/session` | 校验登录令牌，返回登录状态与是否启用令牌 |
| `GET /api/chats` | 会话列表（买家昵称、商品、消息数、议价轮次） |
| `GET /api/chats/{id}` | 单个会话当前保留的消息；支持时附带稳定消息 ID |
| `GET /api/items` | 商品缓存（排查价格问题用） |
| `GET /api/stats` | 概览数字 |
| `GET /api/docs` | Swagger 文档 |

会话详情的 `messages[].id` 来自数据库中持久化的 `messages.id`，可用于轮询时识别新消息。
机器人可能清理旧消息，因此消息数量不变也可能出现新消息，不应仅比较数组长度。
旧数据库若没有 `id` 列，消息对象保持原来的字段结构、不返回 `id`；后端不会修改表结构或生成临时 ID。

## 已知限制

- **买家昵称**依赖 `messages.user_name` 列，该列是后加的。此前的旧数据没有值，会回退显示 `user_id`。
- **被判定"无需回复"的买家消息不入库**（机器人在写库前就 return 了），这些消息在工作台上看不到。
- 数据每 10 秒轮询刷新一次，不是实时推送。

## 界面与验证

- 界面采用工具型工作台布局：单面板登录、紧凑导航与数据栏；移除口号、重复说明和装饰性卡片，将空间留给会话与商品记录。
- 登录页支持密码显隐、错误反馈、仅当前会话登录或在本设备保持登录，以及明暗主题；登录帮助默认折叠。
- 会话中心提供搜索、议价筛选、分页、分日消息与历史片段浏览；商品资料库支持搜索、分页及描述展开。所有展示都来自只读 API，不发送消息或操作机器人。
- 窄屏通过“打开会话详情”查看、复制会话 ID 和关联商品；弹窗支持 Escape 关闭、Tab 循环及关闭后恢复焦点。低高度窗口仍可从“查看数据概览”查看四项指标。
- 页面可见时每 10 秒同步，隐藏时暂停。阅读旧消息时保留当前片段，新消息根据稳定 ID 或兼容指纹判断，不依赖消息总数增加。
- 修改前端后需重新构建，再刷新原有后端地址，不会自动启用新的开发服务器。

前端单元验证（从仓库根目录执行）：

```powershell
npm --prefix dashboard/web test
npm --prefix dashboard/web run build
```

浏览器测试使用已启动的本地预览，**不会自行启动或替换服务**。Windows 默认使用已安装的 Microsoft Edge；其他系统默认使用 Playwright Chromium，也可通过环境变量指定浏览器可执行文件。首次使用自带 Chromium 需在前端目录运行 `npx playwright install chromium`。

```powershell
$env:DASHBOARD_TEST_URL='http://127.0.0.1:8080'
$env:DASHBOARD_TEST_TOKEN='<本机实际配置的工作台密码>'
# 可选：指定已经安装的浏览器
# $env:DASHBOARD_BROWSER_PATH='C:/Program Files/Google/Chrome/Application/chrome.exe'
npm --prefix dashboard/web run test:e2e
Remove-Item Env:DASHBOARD_TEST_TOKEN -ErrorAction SilentlyContinue
```

未提供测试密码时，真实登录用例会跳过；其余边界用例使用浏览器内网络拦截，**不会替换真实预览数据或写入数据库**。覆盖登录保持、退出清理、旧链接令牌清理、过期会话、慢响应竞态、损坏响应、等长历史轮换、375px/横屏、键盘操作及 WCAG 自动检查。

截图及失败跟踪位于前端 `test-results` 下，已加入 Git 忽略。真实登录测试的截图/跟踪可能包含私人会话内容及凭据，请勿随意上传。生产构建不包含测试夹具或本地密码。
