"""查看数据库里缓存的商品价格字段，确认单位是元还是分

用法：
    python tests/check_item_price.py
"""
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "chat_history.db")

if not os.path.exists(DB):
    print(f"数据库不存在: {DB}")
    print("先跑一次 main.py 并收到一条买家消息，商品信息才会入库")
    sys.exit(1)

conn = sqlite3.connect(DB)
rows = conn.execute("SELECT item_id, price, data FROM items").fetchall()
print(f"缓存商品数: {len(rows)}\n")

for item_id, db_price, data in rows:
    d = json.loads(data)
    print("=" * 60)
    print(f"item_id : {item_id}")
    print(f"title   : {d.get('title', '')[:50]}")
    print(f"items表price列 : {db_price!r}   <- context_manager 直接存的 soldPrice，未换算")
    print(f"soldPrice      : {d.get('soldPrice')!r}")
    print(f"quantity       : {d.get('quantity')!r}")

    sku_list = d.get("skuList", [])
    print(f"skuList ({len(sku_list)} 条):")
    for s in sku_list[:5]:
        specs = [p.get("valueText") for p in s.get("propertyList", []) if p.get("valueText")]
        print(f"  price={s.get('price')!r}  qty={s.get('quantity')!r}  spec={' '.join(specs) or '默认规格'}")

    # 把 main.py 的两条路径都算一遍，看哪条对得上真实标价
    def fmt(p):
        try:
            return round(float(p) / 100, 2)
        except (ValueError, TypeError):
            return 0.0

    valid = [fmt(s.get("price", 0)) for s in sku_list]
    valid = [p for p in valid if p > 0]
    print("\n  build_item_description 会算出：")
    if valid:
        lo, hi = min(valid), max(valid)
        print(f"    走 SKU 路径 (已 /100): ¥{lo}" + ("" if lo == hi else f" - ¥{hi}"))
    else:
        main_price = round(float(d.get("soldPrice", 0)), 2)
        print(f"    走兜底路径 (未 /100): ¥{main_price}")
        print(f"    如果 soldPrice 单位是分，正确值应为: ¥{fmt(d.get('soldPrice', 0))}")
    print()
