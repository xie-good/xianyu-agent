import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class AppClient:
    def get(self, url, headers=None):
        parts = urlsplit(url)
        scope = {
            'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1',
            'method': 'GET', 'scheme': 'http', 'path': parts.path,
            'query_string': parts.query.encode(),
            'headers': [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()],
            'server': ('testserver', 80), 'client': ('127.0.0.1', 1234),
        }
        messages = []

        async def receive():
            return {'type': 'http.request', 'body': b''}

        async def send(message):
            messages.append(message)

        asyncio.run(server.app(scope, receive, send))
        body = b''.join(message.get('body', b'') for message in messages)
        return SimpleNamespace(status_code=messages[0]['status'], text=body.decode(), json=lambda: json.loads(body))


class LoginTests(unittest.TestCase):
    def setUp(self):
        self.token = patch.object(server, 'ACCESS_TOKEN', 'test-dashboard-token')
        self.token.start()
        self.addCleanup(self.token.stop)
        self.client = AppClient()

    def test_login_requires_token(self):
        self.assertEqual(self.client.get('/api/session').status_code, 401)

    def test_wrong_token_is_rejected(self):
        response = self.client.get('/api/session', headers={'X-Dashboard-Token': 'wrong'})
        self.assertEqual(response.status_code, 401)

    def test_valid_token_logs_in_without_database(self):
        response = self.client.get('/api/session', headers={'X-Dashboard-Token': 'test-dashboard-token'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'authenticated': True, 'requires_token': True})
        self.assertNotIn('test-dashboard-token', response.text)

    def test_local_mode_does_not_require_login(self):
        with patch.object(server, 'ACCESS_TOKEN', ''):
            response = self.client.get('/api/session')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'authenticated': True, 'requires_token': False})

    def test_legacy_url_token_still_works(self):
        self.assertEqual(self.client.get('/api/session?token=test-dashboard-token').status_code, 200)

    def test_unicode_input_is_rejected_without_server_error(self):
        response = self.client.get('/api/session?token=%E9%94%99%E8%AF%AF')
        self.assertEqual(response.status_code, 401)

    def test_data_apis_remain_protected(self):
        for path in ('/api/chats', '/api/chats/example', '/api/items', '/api/stats'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)


if __name__ == '__main__':
    unittest.main()
