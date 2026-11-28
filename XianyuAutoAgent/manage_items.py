"""手动/批量维护 chat_history.db 中的商品价格与信息缓存。

当服务器详情接口触发 RGV587 风控时，可直接用本脚本录入新商品或更新改价，
无需重启机器人，写入后立即生效。

常用示例（在 XianyuAutoAgent 目录下执行）：
  1. 查看当前缓存商品：
     .venv/bin/python manage_items.py list

  2. 新增或更新单个商品（已存在的商品只改价格时可省略 --title / --desc）：
     .venv/bin/python manage_items.py set --id 1104908812516 --price 88 --title "商品标题" --desc "商品描述"
     .venv/bin/python manage_items.py set --id 1188806455523 --price 120

  3. 从 JSON 文件批量导入/更新：
     .venv/bin/python manage_items.py import items.json

  4. 删除某个商品缓存：
     .venv/bin/python manage_items.py delete --id 1104908812516
"""
import argparse
import json
import os
import re
import sqlite3
import sys
from decimal import Decimal, InvalidOperation

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = os.path.join(BASE_DIR, "data", "chat_history.db")

if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from context_manager import ChatContextManager


def normalize_price(raw_price) -> str:
    """校验并格式化价格字符串（单位：元，>= 0.01）。"""
    if raw_price is None:
        raise ValueError("价格不能为空")
    cleaned = re.sub(r"[¥￥,\s]", "", str(raw_price))
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"无效价格: {raw_price!r}") from exc
    if not value.is_finite() or value < Decimal("0.01"):
        raise ValueError(f"价格必须大于等于 0.01 元，收到: {raw_price!r}")
    normalized = format(value.normalize(), "f")
    if "." in normalized:
        normalized = normalized.rstrip("0").rstrip(".")
    return normalized


def upsert_item(
    manager: ChatContextManager,
    item_id: str,
    price,
    title=None,
    desc=None,
    quantity=None,
    sku_list=None,
) -> dict:
    """新增或合并更新单条商品缓存，保留已有字段。"""
    item_id = str(item_id).strip()
    if not item_id:
        raise ValueError("item_id 不能为空")

    sold_price = normalize_price(price)
    existing = manager.get_item_info(item_id) or {}
    item_data = dict(existing)
    item_data["soldPrice"] = sold_price

    if title is not None:
        item_data["title"] = str(title)
    elif "title" not in item_data:
        item_data["title"] = ""

    if desc is not None:
        item_data["desc"] = str(desc)
    elif "desc" not in item_data:
        item_data["desc"] = ""

    if quantity is not None:
        item_data["quantity"] = int(quantity)
    elif "quantity" not in item_data:
        item_data["quantity"] = 1

    if sku_list is not None:
        item_data["skuList"] = sku_list

    manager.save_item_info(item_id, item_data)
    return item_data


def import_items_from_json(manager: ChatContextManager, json_path: str) -> list:
    """从 JSON 文件批量导入商品（支持数组或 {item_id: {...}} 字典）。"""
    with open(json_path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    records = []
    if isinstance(payload, list):
        records = payload
    elif isinstance(payload, dict):
        for key, value in payload.items():
            if not isinstance(value, dict):
                raise ValueError(f"商品 {key!r} 对应的值必须是对象")
            record = dict(value)
            record.setdefault("item_id", key)
            records.append(record)
    else:
        raise ValueError("JSON 顶层必须是数组或对象")

    saved = []
    for idx, entry in enumerate(records, start=1):
        if not isinstance(entry, dict):
            raise ValueError(f"第 {idx} 条记录不是 JSON 对象")
        item_id = entry.get("item_id") or entry.get("id")
        raw_price = entry.get("price") if "price" in entry else entry.get("soldPrice")
        desc = entry.get("desc") if "desc" in entry else entry.get("description")
        data = upsert_item(
            manager,
            item_id=item_id,
            price=raw_price,
            title=entry.get("title"),
            desc=desc,
            quantity=entry.get("quantity"),
            sku_list=entry.get("skuList"),
        )
        saved.append((str(item_id).strip(), data))
    return saved


def list_items(db_path: str) -> list:
    """列出 items 表中的全部缓存商品。"""
    ChatContextManager(db_path=db_path)
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT item_id, price, data, last_updated FROM items ORDER BY last_updated DESC"
        ).fetchall()
    finally:
        conn.close()

    results = []
    for item_id, db_price, raw_data, last_updated in rows:
        try:
            data = json.loads(raw_data)
        except Exception:
            data = {}
        results.append({
            "item_id": item_id,
            "soldPrice": data.get("soldPrice", db_price),
            "title": data.get("title", ""),
            "quantity": data.get("quantity", ""),
            "last_updated": last_updated or "",
        })
    return results


def delete_item(db_path: str, item_id: str) -> bool:
    """从 items 表删除指定商品缓存。"""
    ChatContextManager(db_path=db_path)
    conn = sqlite3.connect(db_path)
    try:
        cursor = conn.execute("DELETE FROM items WHERE item_id = ?", (str(item_id).strip(),))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="管理 chat_history.db 商品价格缓存")
    parser.add_argument("--db", default=DEFAULT_DB_PATH, help=f"SQLite 数据库路径（默认: {DEFAULT_DB_PATH}）")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="列出当前缓存的所有商品")

    set_parser = subparsers.add_parser("set", help="新增或更新单个商品缓存")
    set_parser.add_argument("--id", required=True, dest="item_id", help="闲鱼商品 ID")
    set_parser.add_argument("--price", required=True, help="当前挂牌价（元），如 99 或 99.5")
    set_parser.add_argument("--title", default=None, help="商品标题（已存在商品更新价格时可省略）")
    set_parser.add_argument("--desc", default=None, help="商品描述（已存在商品更新价格时可省略）")
    set_parser.add_argument("--quantity", type=int, default=None, help="库存数量（默认 1）")

    import_parser = subparsers.add_parser("import", help="从 JSON 文件批量导入/更新商品")
    import_parser.add_argument("json_file", help="JSON 文件路径")

    del_parser = subparsers.add_parser("delete", help="删除指定商品缓存")
    del_parser.add_argument("--id", required=True, dest="item_id", help="闲鱼商品 ID")

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "list":
        items = list_items(args.db)
        print(f"缓存商品数: {len(items)}")
        for item in items:
            print(
                f"- {item['item_id']} | ¥{item['soldPrice']} | "
                f"库存:{item['quantity']} | {item['title'] or '(无标题)'} | {item['last_updated']}"
            )
        return 0

    if args.command == "set":
        manager = ChatContextManager(db_path=args.db)
        data = upsert_item(
            manager,
            item_id=args.item_id,
            price=args.price,
            title=args.title,
            desc=args.desc,
            quantity=args.quantity,
        )
        print(f"已写入商品 {args.item_id}: ¥{data['soldPrice']} ({data.get('title') or '无标题'})")
        return 0

    if args.command == "import":
        manager = ChatContextManager(db_path=args.db)
        saved = import_items_from_json(manager, args.json_file)
        print(f"已批量导入/更新 {len(saved)} 个商品：")
        for item_id, data in saved:
            print(f"- {item_id} | ¥{data['soldPrice']} | {data.get('title') or '(无标题)'}")
        return 0

    if args.command == "delete":
        deleted = delete_item(args.db, args.item_id)
        if deleted:
            print(f"已删除商品缓存: {args.item_id}")
            return 0
        print(f"未找到商品缓存: {args.item_id}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
