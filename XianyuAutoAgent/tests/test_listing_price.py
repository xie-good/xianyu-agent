import asyncio
import time
import unittest
from unittest.mock import ANY, AsyncMock, Mock, patch

import main


class ListingPriceTest(unittest.TestCase):
    def setUp(self):
        self.live = main.XianyuLive.__new__(main.XianyuLive)
        self.live.xianyu = Mock()
        self.live.context_manager = Mock()
        self.live.context_manager.get_item_info.return_value = {'soldPrice': '100'}
        self.live.context_manager.get_context_by_chat.return_value = '上一条：标价100元'
        self.live.myid = 'seller'
        self.live.message_expire_time = 300000
        self.live.simulate_human_typing = False
        self.live.is_manual_mode = Mock(return_value=False)
        self.live.is_sync_package = Mock(return_value=True)
        self.live.is_typing_status = Mock(return_value=False)
        self.live.is_chat_message = Mock(return_value=True)
        self.live.is_system_message = Mock(return_value=False)
        self.live.send_msg = AsyncMock()
        self.socket = AsyncMock()
        self.model = Mock(last_intent='default')
        self.model.generate_reply.return_value = '标价100元'

    def send(self, question):
        decoded = {'1': {
            '2': 'chat@service',
            '5': int(time.time() * 1000),
            '10': {
                'reminderTitle': '买家', 'senderUserId': 'buyer',
                'reminderContent': question, 'reminderUrl': 'https://example.test/?itemId=123',
            },
        }}
        package = {'headers': {'mid': 'test'}, 'body': {'syncPushPackage': {'data': [{'data': 'eA=='}]}}}
        with patch.object(main, 'decrypt_to_obj', return_value=decoded), \
             patch.object(main, 'bot', self.model, create=True):
            asyncio.run(self.live.handle_message(package, self.socket))

    def test_quotes_fresh_listing_price_not_cache_sku_or_history(self):
        current = {'soldPrice': '1000', 'skuList': [{'price': 10000}]}
        self.live.xianyu.get_item_info.return_value = {'data': {'itemDO': current}}
        questions = ('这个多少钱', '现在不是1000吗', '现在还是这个价吗？', '目前挂牌价是多少？', '现在还是 1000？')
        for question in questions:
            with self.subTest(question=question):
                self.live.send_msg.reset_mock()
                self.send(question)
                self.live.send_msg.assert_awaited_once_with(
                    self.socket, 'chat', 'buyer', '目前挂牌价是 ¥1000.00。'
                )
        self.assertEqual(self.live.xianyu.get_item_info.call_count, len(questions))
        self.live.xianyu.get_item_info.assert_called_with('123')
        self.live.context_manager.get_item_info.assert_not_called()
        self.live.context_manager.save_item_info.assert_called_with('123', current)
        self.live.context_manager.increment_bargain_count_by_chat.assert_not_called()
        self.model.generate_reply.assert_not_called()

    def test_api_failure_does_not_quote_a_cached_price(self):
        self.live.xianyu.get_item_info.return_value = {'error': 'unavailable'}
        self.send('请问，标价多少？')
        self.live.send_msg.assert_awaited_once_with(
            self.socket, 'chat', 'buyer', '暂时没查到最新价格，请以商品页显示为准。'
        )
        self.live.context_manager.save_item_info.assert_not_called()
        self.model.generate_reply.assert_not_called()

    def test_invalid_live_price_does_not_change_cache(self):
        for invalid_price in (None, '', 'NaN', 'Infinity', '-1', '0', 'unknown'):
            with self.subTest(invalid_price=invalid_price):
                self.live.send_msg.reset_mock()
                self.live.xianyu.get_item_info.return_value = {
                    'data': {'itemDO': {'soldPrice': invalid_price, 'skuList': [{'price': 10000}]}},
                }
                self.send('现在多少钱？')
                self.live.send_msg.assert_awaited_once_with(
                    self.socket, 'chat', 'buyer', '暂时没查到最新价格，请以商品页显示为准。'
                )
        self.live.context_manager.save_item_info.assert_not_called()

    def test_bargaining_and_other_questions_keep_existing_flow(self):
        for question in ('1000能卖吗？', '可以便宜点吗？', '这个是什么格式？', '多少钱可以包邮？'):
            with self.subTest(question=question):
                self.send(question)
                self.model.generate_reply.assert_called_with(
                    question, ANY, context='上一条：标价100元'
                )
        self.live.xianyu.get_item_info.assert_not_called()
