"""闲鱼客服工作台 —— 只读后端

独立于机器人进程运行，以只读模式打开同一个 SQLite 文件。
只读是硬保证：连接串带 mode=ro，任何写操作都会被 SQLite 拒绝。

启动：
    uvicorn server:app --host 127.0.0.1 --port 8080
或：
    python server.py
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List

import hmac
import secrets

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

DASHBOARD_DIR = Path(__file__).resolve().parent
# 只加载工作台自己的配置，不随启动目录变化；显式进程环境变量（包括空值）优先。
load_dotenv(DASHBOARD_DIR / ".env", override=False, encoding="utf-8")

# 默认指向机器人项目的数据库，可用环境变量覆盖
DEFAULT_DB = DASHBOARD_DIR.parent / "XianyuAutoAgent" / "data" / "chat_history.db"
DB_PATH = Path(os.getenv("DASHBOARD_DB_PATH", str(DEFAULT_DB)))

WEB_DIST = DASHBOARD_DIR / "web" / "dist"

# 访问令牌。留空时仅允许本机访问（见 __main__ 里的绑定检查）。
ACCESS_TOKEN = os.getenv("DASHBOARD_TOKEN", "")

# 允许查询的表名白名单。PRAGMA 不支持参数占位符，只能靠白名单挡住注入。
_ALLOWED_TABLES = frozenset({"messages", "items", "chat_bargain_counts"})


def require_token(request: Request) -> None:
    """校验访问令牌

    这里面是买家的聊天记录和昵称，属于他人隐私。未设 DASHBOARD_TOKEN 时
    服务只绑 127.0.0.1，靠网络层隔离；一旦要对外暴露就必须带令牌。
    """
    if not ACCESS_TOKEN:
        return

    supplied = request.headers.get("X-Dashboard-Token") or request.query_params.get("token", "")
    # 常量时间比较，避免按字节猜测令牌
    if not hmac.compare_digest(supplied.encode("utf-8"), ACCESS_TOKEN.encode("utf-8")):
        raise HTTPException(401, "未授权：缺少或错误的访问令牌")


app = FastAPI(title="闲鱼客服工作台", docs_url=None)

# 数据接口全部挂在这个 router 下，统一要求令牌。
# 首页和静态资源不设令牌——它们不含数据，且浏览器需要先加载页面才能带上令牌。
api = APIRouter(prefix="/api", dependencies=[Depends(require_token)])


@api.get("/session")
def session() -> Dict[str, bool]:
    """登录校验不依赖数据库，数据库未就绪也能完成登录。"""
    return {"authenticated": True, "requires_token": bool(ACCESS_TOKEN)}


@contextmanager
def read_db():
    """只读连接。机器人在写库时不会被阻塞——SQLite 允许多读一写。"""
    if not DB_PATH.exists():
        raise HTTPException(503, f"数据库不存在: {DB_PATH}")

    # uri=True 让 mode=ro 生效；写操作会抛 OperationalError
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _has_column(conn, table: str, column: str) -> bool:
    """检查列是否存在

    user_name 是后加的列，只在机器人启动时通过 ALTER TABLE 补上。
    工作台是只读的、也可能先于机器人重启运行，所以不能假设它一定存在。
    """
    # PRAGMA 不接受参数占位符，表名只能拼进 SQL，因此必须先过白名单
    if table not in _ALLOWED_TABLES:
        raise ValueError(f"不允许查询的表: {table}")
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return any(r["name"] == column for r in rows)


def _item_titles(conn, item_ids: List[str]) -> Dict[str, str]:
    """批量取商品标题。items.data 是整个 API 响应的 JSON，标题在 title 字段。"""
    if not item_ids:
        return {}

    placeholders = ",".join("?" * len(item_ids))
    rows = conn.execute(
        f"SELECT item_id, data FROM items WHERE item_id IN ({placeholders})", item_ids
    ).fetchall()

    titles = {}
    for row in rows:
        try:
            titles[row["item_id"]] = json.loads(row["data"]).get("title", "")
        except (json.JSONDecodeError, TypeError):
            titles[row["item_id"]] = ""
    return titles


@api.get("/chats")
def list_chats() -> List[Dict[str, Any]]:
    """会话列表，按最后活动时间倒序"""
    with read_db() as conn:
        rows = conn.execute(
            """
            SELECT
                chat_id,
                MAX(timestamp) AS last_time,
                COUNT(*)       AS msg_count,
                MAX(item_id)   AS item_id
            FROM messages
            WHERE chat_id IS NOT NULL
            GROUP BY chat_id
            ORDER BY last_time DESC
            """
        ).fetchall()

        chats = [dict(r) for r in rows]

        # 买家昵称：取该会话最近一条用户消息的昵称
        # user_name 列是后加的，旧库没有；此时回退显示 user_id
        has_user_name = _has_column(conn, "messages", "user_name")
        name_col = "user_name" if has_user_name else "NULL AS user_name"

        for chat in chats:
            row = conn.execute(
                f"""
                SELECT {name_col}, user_id FROM messages
                WHERE chat_id = ? AND role = 'user'
                ORDER BY timestamp DESC LIMIT 1
                """,
                (chat["chat_id"],),
            ).fetchone()
            chat["buyer_name"] = (row["user_name"] or row["user_id"]) if row else "未知"

        # 议价次数
        bargains = dict(
            conn.execute("SELECT chat_id, count FROM chat_bargain_counts").fetchall()
        )
        titles = _item_titles(conn, [c["item_id"] for c in chats if c["item_id"]])

        for chat in chats:
            chat["bargain_count"] = bargains.get(chat["chat_id"], 0)
            chat["item_title"] = titles.get(chat["item_id"], "")

        return chats


@api.get("/chats/{chat_id}")
def get_chat(chat_id: str) -> Dict[str, Any]:
    """单个会话的完整对话"""
    with read_db() as conn:
        name_col = "user_name" if _has_column(conn, "messages", "user_name") else "NULL AS user_name"
        # 返回数据库中的稳定 ID，供轮询识别保留窗口内的新消息；旧库不补列、不伪造 ID。
        has_id = _has_column(conn, "messages", "id")
        id_col = "id, " if has_id else ""
        order_by = "timestamp ASC, id ASC" if has_id else "timestamp ASC"
        rows = conn.execute(
            f"""
            SELECT {id_col}role, content, timestamp, {name_col}, user_id
            FROM messages WHERE chat_id = ?
            ORDER BY {order_by}
            """,
            (chat_id,),
        ).fetchall()

        if not rows:
            raise HTTPException(404, f"会话不存在: {chat_id}")

        bargain = conn.execute(
            "SELECT count FROM chat_bargain_counts WHERE chat_id = ?", (chat_id,)
        ).fetchone()

        return {
            "chat_id": chat_id,
            "bargain_count": bargain["count"] if bargain else 0,
            "messages": [dict(r) for r in rows],
        }


@api.get("/items")
def list_items() -> List[Dict[str, Any]]:
    """商品缓存。排查"模型看到的价格对不对"时用。"""
    with read_db() as conn:
        rows = conn.execute(
            "SELECT item_id, price, description, last_updated FROM items ORDER BY last_updated DESC"
        ).fetchall()

        items = []
        for row in rows:
            item = dict(row)
            raw = conn.execute(
                "SELECT data FROM items WHERE item_id = ?", (row["item_id"],)
            ).fetchone()
            try:
                data = json.loads(raw["data"])
                item["title"] = data.get("title", "")
                item["sold_price"] = data.get("soldPrice")
                item["sku_count"] = len(data.get("skuList", []))
            except (json.JSONDecodeError, TypeError):
                item["title"] = ""
            items.append(item)
        return items


@api.get("/stats")
def stats() -> Dict[str, Any]:
    """概览数字"""
    with read_db() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*)                                        AS total_messages,
                COUNT(DISTINCT chat_id)                         AS total_chats,
                SUM(CASE WHEN role = 'user' THEN 1 ELSE 0 END)  AS buyer_messages,
                MAX(timestamp)                                  AS last_activity
            FROM messages
            """
        ).fetchone()
        item_count = conn.execute("SELECT COUNT(*) AS c FROM items").fetchone()["c"]

        return {**dict(row), "total_items": item_count, "db_path": str(DB_PATH)}


app.include_router(api)


# 前端静态文件（Vue 构建产物）。未构建时只提供 API。
if WEB_DIST.exists():
    app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

    @app.get("/")
    def index():
        return FileResponse(WEB_DIST / "index.html")
else:
    @app.get("/")
    def index_placeholder():
        return {
            "message": "前端未构建。执行: cd web && npm install && npm run build",
            "api": ["/api/chats", "/api/items", "/api/stats", "/api/docs"],
        }


if __name__ == "__main__":
    import sys

    import uvicorn

    host = os.getenv("DASHBOARD_HOST", "127.0.0.1")
    port = int(os.getenv("DASHBOARD_PORT", "8080"))

    local_only = host in ("127.0.0.1", "localhost", "::1")

    # 库里是买家的聊天记录和昵称。对外暴露却不设令牌，等于把这些公开。
    if not local_only and not ACCESS_TOKEN:
        print(
            f"拒绝启动：绑定到 {host} 会对外暴露买家聊天记录，但未设置 DASHBOARD_TOKEN。\n"
            f"\n"
            f"  推荐做法 —— 保持只绑本机，用 SSH 隧道访问：\n"
            f"    ssh -L {port}:localhost:{port} user@server\n"
            f"\n"
            f"  确实需要对外暴露时，先生成一个令牌：\n"
            f"    DASHBOARD_TOKEN={secrets.token_urlsafe(32)}\n",
            file=sys.stderr,
        )
        sys.exit(1)

    if ACCESS_TOKEN:
        print(f"访问令牌已启用。请求需带 ?token=... 或 X-Dashboard-Token 头")

    uvicorn.run(app, host=host, port=port)
