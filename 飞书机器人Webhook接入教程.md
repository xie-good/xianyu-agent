# 飞书机器人 Webhook 接入教程

> 对接你的 **闲鱼自动发货（XianyuAutoAgent）** 项目。项目已内置 `FeishuNotifier`（`notifier.py`）和告警规则（`alert_rules.py`），**只差把飞书 webhook URL 填进 `.env`**，所有告警事件就会自动推到飞书群。

---

## 教程目标

拿到飞书群自定义机器人的 **Webhook URL**，填入 `.env` 的 `FEISHU_WEBHOOK_URL`，让闲鱼机器人在以下事件发生时自动推消息到飞书群：

| 事件 | 卡片标题 | 触发位置 |
|---|---|---|
| 买家拍下待付款 | 💰 买家已拍下，等待付款 | main.py:426 |
| 交易关闭 | ❌ 交易关闭 | main.py:434 |
| 买家已付款待发货 | 📦 买家已付款，等待发货 | main.py:442 |
| 买家负面情绪 | 😡 买家情绪负面 | alert_rules → main.py:564 |
| 买家提到退款 | 💸 买家提到退款 | alert_rules → main.py:564 |
| 议价拉锯 | 🔁 议价久拖未成交 | alert_rules → main.py:564 |
| 心跳超时 | ⚠️ 心跳超时，连接可能已断开 | main.py:633 |

---

## 第一步：创建飞书告警群

1. 打开**飞书客户端**（桌面端或网页版 https://www.feishu.cn）
2. 建一个专门接收告警的群（例如命名「闲鱼告警」），把自己和相关运营拉进来
   - 也可以用已有的群，但建议单独建群，避免告警淹没日常沟通

> 群至少要有 1 个成员（自己），否则无法添加机器人。

---

## 第二步：在群里添加「自定义机器人」

1. 进入刚建的群，点右上角 **群设置**（⚙️ 图标）
2. 找到 **「群机器人」** → 点 **「添加机器人」**
3. 在机器人列表里选 **「自定义机器人 - 通过 Webhook 接收消息」**
   - 名称：填一个好认的，如「闲鱼小助手」
   - 描述：可选，如「闲鱼自动发货告警通知」
   - 头像：可上传，也可用默认
4. 点 **「下一步」** 进入安全设置（关键，见第三步）

> 飞书路径如有微调：群设置 → 群机器人 → 添加机器人 → 自定义机器人。

---

## 第三步：安全设置（关键，决定能不能发出去）

飞书强制三选一。**你的 `notifier.py` 当前没有做签名校验**，所以选错会导致消息发不出去。三个选项对比：

| 选项 | 是否要改代码 | 适合场景 | 推荐度 |
|---|---|---|---|
| ① 自定义关键词 | 需小改 3 行（见下） | 本地开发 / 最简单 | ⭐⭐⭐ 推荐 |
| ② IP 白名单 | 不用改 | 服务器部署（有固定公网 IP） | ⭐⭐ |
| ③ 签名校验 | 需改 notifier.py（附录 A） | 要求高安全 | ⭐ |

### 推荐：选项① 自定义关键词（配 3 行代码增强）

**为什么需要改代码**：飞书会检查请求体是否包含关键词。你的告警卡片标题是动态的（💰❌📦😡…），没有一个固定词能保证每条都命中。所以给 `notifier.py` 的卡片加一个固定 footer，让每条消息都带「闲鱼」字样，关键词填「闲鱼」就 100% 命中。

**安全设置里**：关键词填 `闲鱼`（只填这一个就够）。

**改 `notifier.py` 的 `_build_card` 方法**（在 `return` 之前加两行 footer）：

```python
        # —— 新增：固定 footer，保证「自定义关键词=闲鱼」一定命中 ——
        elements.append({"tag": "hr"})
        elements.append({
            "tag": "note",
            "elements": [{"tag": "plain_text", "content": "闲鱼自动发货 · 告警通知"}],
        })

        return {
            "msg_type": "interactive",
            "card": {
                "config": {"wide_screen_mode": True},
                "header": {
                    "title": {"tag": "plain_text", "content": title},
                    "template": _TEMPLATE_BY_LEVEL.get(level, "blue"),
                },
                "elements": elements,
            },
        }
```

> 改完后，每张卡片底部都会有一行「闲鱼自动发货 · 告警通知」，关键词「闲鱼」必中。

### 备选：选项② IP 白名单（不改代码）

在 https://ip.me 查你运行闲鱼机器人的机器的**公网 IP**，填进白名单（最多 20 个）。
- 本地开发：填本机公网 IP（注意家庭宽带 IP 可能会变）
- 服务器部署：填服务器公网 IP

### 备选：选项③ 签名校验（见附录 A）

创建时飞书会给你一个 **secret**，需要改 `notifier.py` 每次发送时计算签名。完整代码在附录 A。

---

## 第四步：复制 Webhook URL

完成创建后，飞书会显示一段 Webhook URL，形如：

```
https://open.feishu.cn/open-apis/bot/v2/hook/xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
```

**立即复制保存**（关闭后只能在群机器人设置里再次查看，且只能复制完整 URL）。

> ⚠️ 这个 URL 等同于密钥，任何人拿到都能往你群里发消息，不要泄露到 GitHub / 公开聊天。

---

## 第五步：填入 `.env`

打开 `F:\闲鱼自动发货\XianyuAutoAgent\.env`，找到第 41 行（空值）：

```env
FEISHU_WEBHOOK_URL=
```

改成（把 URL 粘贴到等号后面，**不要加引号**）：

```env
FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/你的token
```

保存。如果选了选项③签名校验，再加一行：

```env
FEISHU_SECRET=你创建机器人时拿到的secret
```

---

## 第六步：测试（三选一）

### 方式 A：curl 快速验证（最快，推荐先做这个）

直接 POST 一条文本消息，确认 webhook 本身能用：

```bash
curl -X POST "https://open.feishu.cn/open-apis/bot/v2/hook/你的token" \
  -H "Content-Type: application/json" \
  -d '{"msg_type":"text","content":{"text":"闲鱼告警测试"}}'
```

- 返回 `{"code":0,"msg":"success"}` → 飞书群里会出现一条「闲鱼告警测试」✅
- 返回 `{"code":9499,...}` → 关键词没命中，检查第三步关键词设置
- 返回 `{"code":19021,...}` → IP 不在白名单
- 返回 `{"code":11000,...}` → 签名校验失败

> 用 curl 测试时，如果你选了「自定义关键词=闲鱼」，text 里要带「闲鱼」字样（上面已带）。

### 方式 B：用项目自带的 FeishuNotifier 验证（验证代码集成）

在 `XianyuAutoAgent` 目录下跑：

```bash
cd F:/闲鱼自动发货/XianyuAutoAgent
python -c "from notifier import FeishuNotifier; n=FeishuNotifier(); print('enabled=',n.enabled); n.send('🧪 接入测试', {'状态':'飞书告警已接通','项目':'闲鱼自动发货'}, level='info')"
```

- 飞书群收到一张蓝色卡片 → 集成成功 ✅
- `enabled= False` → `.env` 没填或没加载，检查 `FEISHU_WEBHOOK_URL` 和环境变量加载方式

### 方式 C：触发真实告警（端到端验证）

启动闲鱼机器人，让测试买家发一条含退款关键词的消息（如「我要退款」），应触发 `💸 买家提到退款` 红色卡片告警。

---

## 第七步：确认告警规则（可选调参）

`alert_rules.py` 里的告警阈值可按需在 `.env` 调整：

| 环境变量 | 默认 | 作用 |
|---|---|---|
| `ALERT_BARGAIN_THRESHOLD` | 5 | 议价超过 N 轮未成交才告警 |

告警自带限流：同一 `chat_id` 的同类告警有最小间隔（`notifier.send` 的 `min_interval` 参数），网络抖动不会刷屏。

---

## 附录 A：签名校验增强版 notifier（选项③）

如果你选了「签名校验」，需要改 `notifier.py`。把 `__init__` 和 `send` 改成下面这样（新增 secret 读取 + 签名计算 + payload 注入）：

```python
import hmac, hashlib, base64

class FeishuNotifier:
    def __init__(self, webhook_url=None, timeout=3):
        self.url = webhook_url if webhook_url is not None else os.getenv("FEISHU_WEBHOOK_URL", "")
        self.secret = os.getenv("FEISHU_SECRET", "")  # 新增
        self.timeout = timeout
        self._last_sent = {}
        if not self.url:
            logger.debug("未配置 FEISHU_WEBHOOK_URL，飞书告警已禁用")

    def _gen_sign(self, timestamp: int) -> str:
        string_to_sign = f"{timestamp}\n{self.secret}"
        hmac_code = hmac.new(string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
        return base64.b64encode(hmac_code).decode("utf-8")

    def send(self, title, fields=None, link=None, level="warning", dedup_key=None, min_interval=0):
        if not self.url:
            return False
        if dedup_key and min_interval > 0:
            last = self._last_sent.get(dedup_key, 0)
            if time.time() - last < min_interval:
                return False
        try:
            payload = self._build_card(title, fields or {}, link, level)
            if self.secret:                                  # 新增：签名注入
                ts = int(time.time())
                payload["timestamp"] = str(ts)
                payload["sign"] = self._gen_sign(ts)
            resp = requests.post(self.url, json=payload, timeout=self.timeout)
            body = resp.json() if resp.content else {}
            if body.get("code", 0) != 0:
                logger.warning(f"飞书告警被拒绝: {body.get('msg', body)}")
                return False
            if dedup_key:
                self._last_sent[dedup_key] = time.time()
            return True
        except Exception as e:
            logger.warning(f"飞书告警发送失败: {e}")
            return False
```

> 签名校验的算法：`timestamp`（秒）+ `\n` + `secret` 拼成字符串，HMAC-SHA256 后 base64。飞书会校验 `timestamp`（5 分钟内有效）和 `sign`。

---

## 附录 B：常见问题

| 现象 | 原因 | 解决 |
|---|---|---|
| `{"code":9499}` | 自定义关键词没命中 | 关键词设「闲鱼」并按第三步加 footer |
| `{"code":19021}` | IP 不在白名单 | 改用关键词或签名，或把公网 IP 加入白名单 |
| `{"code":11000}` | 签名校验失败 | 检查 secret 和签名算法（附录 A） |
| HTTP 200 但群里没消息 | webhook URL 复制不全 | 重新复制完整 URL |
| `enabled=False` | `.env` 没加载 | 确认 `.env` 在 `XianyuAutoAgent/` 目录下，且程序用 `python-dotenv` 加载 |
| 告警刷屏 | 没传 `dedup_key` / `min_interval` | 调用 `notifier.send` 时传限流参数 |

---

## 附录 C：消息卡片长什么样

你的 `FeishuNotifier` 发的是 **interactive 卡片**（不是纯文本），效果：

```
┌─────────────────────────────┐
│ 💸 买家提到退款              │  ← 红色标题栏（error 级）
├─────────────────────────────┤
│ **买家**：用户xxx            │
│ **原因**：消息中出现「退款」 │
│ **建议**：需人工确认处理     │
├─────────────────────────────┤
│ 闲鱼自动发货 · 告警通知      │  ← footer（关键词命中靠它）
└─────────────────────────────┘
```

颜色：`error`=红 / `warning`=橙 / `info`=蓝（见 `notifier.py` 的 `_TEMPLATE_BY_LEVEL`）。

---

## 完整接入清单

- [ ] 建飞书告警群
- [ ] 群里添加自定义机器人
- [ ] 安全设置选「自定义关键词=闲鱼」
- [ ] 复制 Webhook URL
- [ ] 改 `notifier.py` 加 footer（第三步代码）
- [ ] 填 `.env` 的 `FEISHU_WEBHOOK_URL`
- [ ] curl 测试返回 `code:0`
- [ ] `python -c "from notifier import FeishuNotifier; ..."` 收到卡片
- [ ] 触发真实退款告警端到端验证

全勾完，飞书告警就正式接通了。
