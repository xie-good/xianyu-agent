import asyncio
import io
import json
import os
import runpy
import shutil
import sqlite3
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
# ConfigTests exercises real dotenv loading against temporary fixtures below.
with patch('dotenv.load_dotenv'):
    import server


class AppClient:
    def __init__(self, app=None):
        self.app = server.app if app is None else app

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

        asyncio.run(self.app(scope, receive, send))
        body = b''.join(message.get('body', b'') for message in messages)
        return SimpleNamespace(status_code=messages[0]['status'], text=body.decode(), json=lambda: json.loads(body))


class ConfigTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.dashboard_dir = self.root / 'dashboard'
        self.dashboard_dir.mkdir()
        self.other_dir = self.root / 'unrelated-cwd'
        self.other_dir.mkdir()
        self.server_path = self.dashboard_dir / 'server.py'
        # Exercise the real module in isolation, never read or rewrite a user's .env.
        shutil.copyfile(server.__file__, self.server_path)
        (self.root / '.env').write_text('DASHBOARD_TOKEN=wrong-parent-token\n', encoding='utf-8')
        (self.other_dir / '.env').write_text('DASHBOARD_TOKEN=wrong-cwd-token\n', encoding='utf-8')

    def load_config(self, contents=None, environ=None, *, main=False):
        if contents is not None:
            (self.dashboard_dir / '.env').write_text(contents, encoding='utf-8')
        previous_cwd = Path.cwd()
        with patch.dict(os.environ, environ or {}, clear=True):
            try:
                os.chdir(self.other_dir)
                return runpy.run_path(
                    str(self.server_path),
                    run_name='__main__' if main else '__dashboard_config_test__',
                )
            finally:
                os.chdir(previous_cwd)

    def test_dashboard_env_is_loaded_independently_of_cwd(self):
        db_path = self.dashboard_dir / 'custom.sqlite'
        config = self.load_config(
            f'DASHBOARD_TOKEN=file-test-password\nDASHBOARD_DB_PATH={db_path.as_posix()}\n'
        )
        self.assertEqual(config['ACCESS_TOKEN'], 'file-test-password')
        self.assertEqual(config['DB_PATH'], db_path)
        self.assertEqual(config['WEB_DIST'], self.dashboard_dir / 'web' / 'dist')

    def test_process_environment_takes_precedence(self):
        db_path = self.root / 'process.sqlite'
        config = self.load_config(
            'DASHBOARD_TOKEN=file-test-password\nDASHBOARD_DB_PATH=file.sqlite\n',
            {'DASHBOARD_TOKEN': 'process-test-password', 'DASHBOARD_DB_PATH': str(db_path)},
        )
        self.assertEqual(config['ACCESS_TOKEN'], 'process-test-password')
        self.assertEqual(config['DB_PATH'], db_path)

    def test_explicit_empty_process_token_keeps_local_mode(self):
        config = self.load_config('DASHBOARD_TOKEN=file-test-password\n', {'DASHBOARD_TOKEN': ''})
        self.assertEqual(config['ACCESS_TOKEN'], '')
        response = AppClient(config['app']).get('/api/session')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'authenticated': True, 'requires_token': False})

    def test_missing_dashboard_env_does_not_load_parent_or_cwd_env(self):
        config = self.load_config()
        self.assertEqual(config['ACCESS_TOKEN'], '')
        self.assertEqual(config['DB_PATH'], self.root / 'XianyuAutoAgent' / 'data' / 'chat_history.db')
        response = AppClient(config['app']).get('/api/session')
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['requires_token'])

    def test_empty_file_token_keeps_local_mode(self):
        config = self.load_config('DASHBOARD_TOKEN=\n')
        self.assertEqual(config['ACCESS_TOKEN'], '')
        self.assertEqual(AppClient(config['app']).get('/api/session').status_code, 200)

    def test_process_token_works_without_dashboard_env(self):
        config = self.load_config(environ={'DASHBOARD_TOKEN': 'process-test-password'})
        self.assertEqual(config['ACCESS_TOKEN'], 'process-test-password')

    def test_quoted_file_password_is_loaded(self):
        config = self.load_config('# Comment\nDASHBOARD_TOKEN="file password # quoted"\n')
        self.assertEqual(config['ACCESS_TOKEN'], 'file password # quoted')

    def test_file_password_authenticates_session_and_protects_data(self):
        config = self.load_config('DASHBOARD_TOKEN=file-test-password\n')
        client = AppClient(config['app'])
        for path in ('/api/session', '/api/chats', '/api/chats/example', '/api/items', '/api/stats'):
            with self.subTest(path=path):
                self.assertEqual(client.get(path).status_code, 401)
                self.assertEqual(client.get(path, headers={'X-Dashboard-Token': 'wrong'}).status_code, 401)
        response = client.get('/api/session', headers={'X-Dashboard-Token': 'file-test-password'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'authenticated': True, 'requires_token': True})
        self.assertNotIn('file-test-password', response.text)
        self.assertEqual(client.get('/api/session?token=file-test-password').status_code, 200)

    def test_password_startup_still_defaults_to_loopback(self):
        with patch('uvicorn.run') as run, patch('sys.stdout', new_callable=io.StringIO):
            config = self.load_config('DASHBOARD_TOKEN=file-test-password\n', main=True)
        run.assert_called_once_with(config['app'], host='127.0.0.1', port=8080)

    def test_local_mode_startup_keeps_loopback_binding(self):
        with patch('uvicorn.run') as run:
            config = self.load_config(main=True)
        run.assert_called_once_with(config['app'], host='127.0.0.1', port=8080)

    def test_no_token_startup_rejects_public_binding(self):
        with patch('uvicorn.run') as run, patch('sys.stderr', new_callable=io.StringIO):
            with self.assertRaises(SystemExit) as caught:
                self.load_config('DASHBOARD_TOKEN=\nDASHBOARD_HOST=0.0.0.0\n', main=True)
        self.assertEqual(caught.exception.code, 1)
        run.assert_not_called()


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
        with patch.object(server, 'read_db', side_effect=AssertionError('Login must not open the database')):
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

    def test_header_token_takes_precedence_over_legacy_query(self):
        response = self.client.get('/api/session?token=wrong', headers={'X-Dashboard-Token': 'test-dashboard-token'})
        self.assertEqual(response.status_code, 200)
        response = self.client.get('/api/session?token=test-dashboard-token', headers={'X-Dashboard-Token': 'wrong'})
        self.assertEqual(response.status_code, 401)

    def test_unicode_input_is_rejected_without_server_error(self):
        response = self.client.get('/api/session?token=%E9%94%99%E8%AF%AF')
        self.assertEqual(response.status_code, 401)

    def test_data_apis_remain_protected(self):
        for path in ('/api/chats', '/api/chats/example', '/api/items', '/api/stats'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 401)
                self.assertEqual(self.client.get(path, headers={'X-Dashboard-Token': 'wrong'}).status_code, 401)

    def test_data_apis_accept_valid_header_before_database_access(self):
        unavailable = server.HTTPException(503, 'Test database unavailable')
        with patch.object(server, 'read_db', side_effect=unavailable):
            for path in ('/api/chats', '/api/chats/example', '/api/items', '/api/stats'):
                with self.subTest(path=path):
                    response = self.client.get(path, headers={'X-Dashboard-Token': 'test-dashboard-token'})
                    self.assertEqual(response.status_code, 503)

    def test_local_mode_data_apis_do_not_require_a_token(self):
        unavailable = server.HTTPException(503, 'Test database unavailable')
        with patch.object(server, 'ACCESS_TOKEN', ''), patch.object(server, 'read_db', side_effect=unavailable):
            for path in ('/api/chats', '/api/chats/example', '/api/items', '/api/stats'):
                with self.subTest(path=path):
                    self.assertEqual(self.client.get(path).status_code, 503)


class ChatMessageTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.db_path = Path(temporary.name) / 'messages.sqlite'
        for name, value in (('DB_PATH', self.db_path), ('ACCESS_TOKEN', 'test-dashboard-token')):
            patched = patch.object(server, name, value)
            patched.start()
            self.addCleanup(patched.stop)
        self.client = AppClient()
        self.headers = {'X-Dashboard-Token': 'test-dashboard-token'}

    def create_schema(self, *, has_id=True, has_user_name=True):
        columns = [
            'user_id TEXT NOT NULL', 'item_id TEXT NOT NULL', 'role TEXT NOT NULL',
            'content TEXT NOT NULL', 'timestamp DATETIME DEFAULT CURRENT_TIMESTAMP', 'chat_id TEXT',
        ]
        if has_id:
            columns.insert(0, 'id INTEGER PRIMARY KEY AUTOINCREMENT')
        if has_user_name:
            columns.append('user_name TEXT')
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute('CREATE TABLE messages (' + ', '.join(columns) + ')')
            conn.execute('CREATE TABLE chat_bargain_counts (chat_id TEXT PRIMARY KEY, count INTEGER DEFAULT 0)')

    def add_messages(self, count=1, *, chat_id='chat'):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.executemany(
                'INSERT INTO messages (user_id, item_id, role, content, timestamp, chat_id) VALUES (?, ?, ?, ?, ?, ?)',
                [('buyer', 'item', 'user', 'same message', '2026-01-01T00:00:00', chat_id)] * count,
            )

    def detail(self):
        response = self.client.get('/api/chats/chat', headers=self.headers)
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_current_schema_returns_stored_ids_and_existing_fields(self):
        self.create_schema()
        self.add_messages(2)
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("UPDATE messages SET id = id + 40, user_name = '买家'")
            conn.execute("INSERT INTO chat_bargain_counts (chat_id, count) VALUES ('chat', 2)")
        self.add_messages(chat_id='other-chat')
        payload = self.detail()
        self.assertEqual(payload['chat_id'], 'chat')
        self.assertEqual(payload['bargain_count'], 2)
        self.assertEqual(payload['messages'], [
            {
                'id': message_id, 'role': 'user', 'content': 'same message',
                'timestamp': '2026-01-01T00:00:00', 'user_name': '买家', 'user_id': 'buyer',
            }
            for message_id in (41, 42)
        ])
        self.assertEqual(self.detail(), payload)

    def test_ids_identify_new_message_when_retention_keeps_same_length(self):
        self.create_schema()
        self.add_messages(101)
        before = self.detail()['messages']
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute('DELETE FROM messages WHERE id = ?', (before[0]['id'],))
        self.add_messages()
        after = self.detail()['messages']
        self.assertEqual(len(before), 101)
        self.assertEqual(len(after), 101)
        self.assertEqual([message['id'] for message in before[1:]], [message['id'] for message in after[:-1]])
        self.assertGreater(after[-1]['id'], before[-1]['id'])
        # Even identical content and timestamps must not disguise a newly inserted row.
        self.assertEqual(
            [{key: value for key, value in message.items() if key != 'id'} for message in before],
            [{key: value for key, value in message.items() if key != 'id'} for message in after],
        )

    def test_legacy_schema_with_id_but_without_user_name(self):
        self.create_schema(has_user_name=False)
        self.add_messages()
        message = self.detail()['messages'][0]
        self.assertEqual(message['id'], 1)
        self.assertIsNone(message['user_name'])
        self.assertEqual(message['content'], 'same message')

    def test_legacy_schema_without_id_keeps_previous_shape(self):
        self.create_schema(has_id=False)
        self.add_messages()
        self.assertEqual(self.detail()['messages'], [{
            'role': 'user', 'content': 'same message', 'timestamp': '2026-01-01T00:00:00',
            'user_name': None, 'user_id': 'buyer',
        }])

    def test_legacy_schema_without_id_or_user_name(self):
        self.create_schema(has_id=False, has_user_name=False)
        self.add_messages()
        message = self.detail()['messages'][0]
        self.assertNotIn('id', message)
        self.assertIsNone(message['user_name'])
        self.assertEqual(message['user_id'], 'buyer')

    def test_detail_remains_read_only_and_does_not_migrate_legacy_schema(self):
        self.create_schema(has_id=False, has_user_name=False)
        self.add_messages()
        before = self.db_path.read_bytes()
        self.detail()
        self.assertEqual(self.db_path.read_bytes(), before)
        with server.read_db() as conn:
            columns = {row['name'] for row in conn.execute('PRAGMA table_info(messages)')}
            self.assertNotIn('id', columns)
            self.assertNotIn('user_name', columns)
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute('DELETE FROM messages')

    def test_missing_chat_still_returns_404(self):
        self.create_schema()
        self.add_messages()
        response = self.client.get('/api/chats/missing', headers=self.headers)
        self.assertEqual(response.status_code, 404)


if __name__ == '__main__':
    unittest.main()
