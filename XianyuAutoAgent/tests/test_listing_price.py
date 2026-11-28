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
        self.history = [{'role': 'assistant', 'content': '上一条：标价100元'}]
        self.live.context_manager.get_context_by_chat.return_value = self.history
        self.live.context_manager.get_bargain_count_by_chat.return_value = 1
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
        self.model = main.XianyuReplyBot.__new__(main.XianyuReplyBot)
        self.model.agents = {'default': Mock(), 'price': Mock()}
        self.model.router = Mock()
        self.model.router.detect.return_value = 'default'
        self.model.agents['default'].generate.return_value = '标价100元'
        self.model.agents['price'].generate.return_value = '标价100元'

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
        questions = ('这个多少钱', '现在不是1000吗', '现在还是这个价吗？', '你不是标价1000吗')
        for question in questions:
            with self.subTest(question=question):
                self.live.send_msg.reset_mock()
                self.send(question)
                self.live.send_msg.assert_awaited_once_with(
                    self.socket, 'chat', 'buyer', '目前挂牌价是 ¥1000.00。'
                )
        self.assertEqual(self.live.xianyu.get_item_info.call_count, len(questions))
        self.live.xianyu.get_item_info.assert_called_with('123')
        self.live.context_manager.save_item_info.assert_called_with('123', current)
        self.live.context_manager.increment_bargain_count_by_chat.assert_not_called()
        self.model.router.detect.assert_not_called()

    def test_api_failure_falls_back_to_cached_price(self):
        self.live.xianyu.get_item_info.return_value = {'error': 'RGV587', 'risk_control': True}
        self.send('请问，标价多少？')
        self.live.send_msg.assert_awaited_once_with(
            self.socket, 'chat', 'buyer', '目前挂牌价是 ¥100.00。'
        )
        self.live.context_manager.save_item_info.assert_not_called()
        self.model.router.detect.assert_not_called()

    def test_api_failure_without_cache_returns_unavailable(self):
        self.live.context_manager.get_item_info.return_value = None
        self.live.xianyu.get_item_info.return_value = {'error': 'unavailable'}
        self.send('请问，标价多少？')
        self.live.send_msg.assert_awaited_once_with(
            self.socket, 'chat', 'buyer', '暂时没查到最新价格，请以商品页显示为准。'
        )
        self.live.context_manager.save_item_info.assert_not_called()
        self.model.router.detect.assert_not_called()

    def test_invalid_live_price_without_cache_does_not_change_cache(self):
        self.live.context_manager.get_item_info.return_value = None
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

    def test_blocked_bargaining_falls_back_to_cached_price(self):
        from XianyuAgent import IntentRouter

        classifier = Mock()
        classifier.generate.return_value = 'default'
        self.model.router = IntentRouter(classifier)
        self.live.xianyu.get_item_info.return_value = {'error': 'FAIL_SYS_USER_VALIDATE::RGV587', 'risk_control': True}
        self.send('1000卖不卖')
        self.live.xianyu.get_item_info.assert_called_once_with('123')
        classifier.generate.assert_not_called()
        self.model.agents['price'].generate.assert_called_once()
        description = self.model.agents['price'].generate.call_args.kwargs['item_desc']
        self.assertIn('当前挂牌价（缓存回退）：¥100.00', description)
        self.live.context_manager.increment_bargain_count_by_chat.assert_called_once_with('chat')

    def test_blocked_bargaining_without_cache_returns_unavailable(self):
        from XianyuAgent import IntentRouter

        self.live.context_manager.get_item_info.return_value = None
        classifier = Mock()
        classifier.generate.return_value = 'default'
        self.model.router = IntentRouter(classifier)
        self.live.xianyu.get_item_info.return_value = {'error': 'FAIL_SYS_USER_VALIDATE::RGV587', 'risk_control': True}
        self.send('1000卖不卖')
        self.live.send_msg.assert_awaited_once_with(
            self.socket, 'chat', 'buyer', '暂时没查到最新价格，请以商品页显示为准。'
        )
        self.live.xianyu.get_item_info.assert_called_once_with('123')
        classifier.generate.assert_not_called()
        self.model.agents['price'].generate.assert_not_called()
        self.live.context_manager.increment_bargain_count_by_chat.assert_not_called()

    def test_get_item_info_stops_immediately_on_risk_control(self):
        from XianyuApis import XianyuApis

        api = XianyuApis.__new__(XianyuApis)
        api.session = Mock()
        api.session.cookies = Mock()
        api.session.cookies.get.return_value = 'token_123'
        response = Mock()
        response.json.return_value = {
            'ret': ['FAIL_SYS_USER_VALIDATE', 'RGV587_ERROR::SM::哎哟喂,被挤爆啦,请稍后重试']
        }
        response.headers = {}
        api.session.post.return_value = response

        result = api.get_item_info('1188806455523')
        self.assertTrue(result.get('risk_control'))
        api.session.post.assert_called_once()

    def test_bargaining_uses_fresh_price_context(self):
        self.model.router.detect.return_value = 'price'
        self.live.xianyu.get_item_info.return_value = {'data': {'itemDO': {'soldPrice': '1000'}}}
        self.send('可以便宜点吗？')
        self.live.xianyu.get_item_info.assert_called_once_with('123')
        self.model.router.detect.assert_called_once()
        self.model.agents['price'].generate.assert_called_once()
        description = self.model.agents['price'].generate.call_args.kwargs['item_desc']
        self.assertIn('当前挂牌价（实时查询）：¥1000.00', description)
        self.assertNotIn('¥100.0', description)
        self.live.context_manager.increment_bargain_count_by_chat.assert_called_once_with('chat')

    def test_non_price_questions_keep_existing_flow(self):
        self.send('这个是什么格式？')
        self.model.agents['default'].generate.assert_called_once_with(
            user_msg='这个是什么格式？', item_desc=ANY, context='assistant: 上一条：标价100元', bargain_count=0,
        )
        self.live.xianyu.get_item_info.assert_not_called()
