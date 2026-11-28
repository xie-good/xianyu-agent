import json
import os
import tempfile
import unittest

import manage_items
from context_manager import ChatContextManager


class ManageItemsTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "chat_history.db")
        self.manager = ChatContextManager(db_path=self.db_path)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_set_creates_and_merges_existing_fields(self):
        rc = manage_items.main([
            "--db", self.db_path,
            "set",
            "--id", "1104908812516",
            "--price", "¥88.50",
            "--title", "测试资料",
            "--desc", "持续更新",
            "--quantity", "3",
        ])
        self.assertEqual(rc, 0)

        saved = self.manager.get_item_info("1104908812516")
        self.assertEqual(saved["soldPrice"], "88.5")
        self.assertEqual(saved["title"], "测试资料")
        self.assertEqual(saved["desc"], "持续更新")
        self.assertEqual(saved["quantity"], 3)

        # 只更新价格时，原有标题、描述和库存应保留
        rc = manage_items.main([
            "--db", self.db_path,
            "set",
            "--id", "1104908812516",
            "--price", "120",
        ])
        self.assertEqual(rc, 0)

        updated = self.manager.get_item_info("1104908812516")
        self.assertEqual(updated["soldPrice"], "120")
        self.assertEqual(updated["title"], "测试资料")
        self.assertEqual(updated["desc"], "持续更新")
        self.assertEqual(updated["quantity"], 3)

    def test_import_supports_list_and_dict_json(self):
        list_file = os.path.join(self.tmpdir.name, "list.json")
        with open(list_file, "w", encoding="utf-8") as f:
            json.dump([
                {"item_id": "1001", "price": "19.90", "title": "商品A", "desc": "描述A"},
                {"id": "1002", "soldPrice": 299, "title": "商品B"},
            ], f, ensure_ascii=False)

        rc = manage_items.main(["--db", self.db_path, "import", list_file])
        self.assertEqual(rc, 0)
        self.assertEqual(self.manager.get_item_info("1001")["soldPrice"], "19.9")
        self.assertEqual(self.manager.get_item_info("1002")["soldPrice"], "299")

        dict_file = os.path.join(self.tmpdir.name, "dict.json")
        with open(dict_file, "w", encoding="utf-8") as f:
            json.dump({
                "1001": {"price": "25"},
            }, f, ensure_ascii=False)

        rc = manage_items.main(["--db", self.db_path, "import", dict_file])
        self.assertEqual(rc, 0)
        merged = self.manager.get_item_info("1001")
        self.assertEqual(merged["soldPrice"], "25")
        self.assertEqual(merged["title"], "商品A")

    def test_list_and_delete(self):
        manage_items.upsert_item(self.manager, "2001", "50", title="商品C")
        items = manage_items.list_items(self.db_path)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["item_id"], "2001")

        self.assertEqual(manage_items.main(["--db", self.db_path, "delete", "--id", "2001"]), 0)
        self.assertEqual(manage_items.list_items(self.db_path), [])
        self.assertEqual(manage_items.main(["--db", self.db_path, "delete", "--id", "2001"]), 1)

    def test_invalid_price_raises(self):
        for bad in ("0", "-10", "abc", "NaN", ""):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    manage_items.normalize_price(bad)
