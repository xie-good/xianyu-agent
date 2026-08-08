"""打印喂给模型的商品描述 + 对话历史，定位价格来源

用法：
    python tests/dump_context.py            # 看所有会话
    python tests/dump_context.py <chat_id>  # 只看某个会话
"""
import json
import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

DB = os.path.join(ROOT, "data", "chat_history.db")
if not os.path.exists(DB):
    print(f"数据库不存在: {DB}")
    sys.exit(1)

conn = sqlite3.connect(DB)


def fmt(p):
    try:
        return round(float(p) / 100, 2)
    except (ValueError, TypeError):
        return 0.0


print("=" * 70)
print("一、items 表缓存的商品（模型看到的价格来源）")
print("=" * 70)
rows = conn.execute("SELECT item_id, price, data FROM items").fetchall()
if not rows:
    print("  (空) —— 下次收到消息会重新调 API 拉取")
for item_id, db_price, data in rows:
    d = json.loads(data)
    sku_list = d.get("skuList", [])
    print(f"\nitem_id  : {item_id}")
    print(f"title    : {d.get('title', '')[:40]}")
    print(f"soldPrice: {d.get('soldPrice')!r}   (原始值)")
    print(f"price列  : {db_price!r}")
    print(f"skuList  : {len(sku_list)} 条")
    for s in sku_list[:5]:
        print(f"    price={s.get('price')!r} qty={s.get('quantity')!r}")

    # 复刻 build_item_description 的逻辑
    valid = [fmt(s.get("price", 0)) for s in sku_list]
    valid = [p for p in valid if p > 0]
    if valid:
        lo, hi = min(valid), max(valid)
        disp = f"¥{lo}" if lo == hi else f"¥{lo} - ¥{hi}"
        path = "SKU 路径"
    else:
        disp = f"¥{fmt(d.get('soldPrice', 0))}"
        path = "兜底路径(soldPrice)"
    print(f"  => 模型看到的 price_range: {disp}   [{path}]")

print("\n" + "=" * 70)
print("二、messages 表的对话历史（会整段拼进 prompt）")
print("=" * 70)
target = sys.argv[1] if len(sys.argv) > 1 else None
if target:
    chats = [(target,)]
else:
    chats = conn.execute(
        "SELECT DISTINCT chat_id FROM messages WHERE chat_id IS NOT NULL"
    ).fetchall()

if not chats:
    print("  (空)")

for (chat_id,) in chats:
    msgs = conn.execute(
        "SELECT role, content, timestamp FROM messages WHERE chat_id = ? ORDER BY timestamp ASC",
        (chat_id,),
    ).fetchall()
    print(f"\nchat_id: {chat_id}  ({len(msgs)} 条)")
    for role, content, ts in msgs:
        mark = "  <<< 含报价" if any(x in content for x in ("元", "块", "¥")) else ""
        print(f"  [{ts}] {role:9s}: {content[:60]}{mark}")

    bc = conn.execute(
        "SELECT bargain_count FROM chat_bargain_counts WHERE chat_id = ?", (chat_id,)
    ).fetchone()
    print(f"  议价次数: {bc[0] if bc else 0}")

conn.close()
print("\n" + "=" * 70)
print("提示：历史里若已有『最低8元』这类报价，模型会沿用它，")
print("      即使商品缓存已修正。测试前需一并清空 messages 表。")
print("=" * 70)
