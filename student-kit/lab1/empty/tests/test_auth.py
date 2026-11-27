import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from server import AuthServer


class AuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.server = AuthServer(('127.0.0.1', 0), Path(cls.directory.name) / 'test.sqlite3')
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.directory.cleanup()

    def setUp(self):
        self.server.attempts.clear()
        with self.server.connect() as db:
            db.execute('DELETE FROM sessions')
            db.execute('DELETE FROM users')

    def request(self, path, body=None, cookie=None, headers=None):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port)
        request_headers = {'Content-Type': 'application/json', 'X-Requested-With': 'login-app'}
        if cookie:
            request_headers['Cookie'] = cookie
        request_headers.update(headers or {})
        conn.request('POST' if body is not None else 'GET', path,
                     json.dumps(body) if body is not None else None, request_headers)
        response = conn.getresponse()
        raw = response.read()
        result = (response.status, dict(response.getheaders()),
                  json.loads(raw) if response.getheader('Content-Type').startswith('application/json') else raw)
        conn.close()
        return result

    def register(self):
        status, headers, body = self.request('/api/register', {
            'email': ' User@Example.com ', 'password': 'long-password-123'})
        self.assertEqual(status, 201)
        self.assertEqual(body['user']['email'], 'user@example.com')
        return headers['Set-Cookie'].split(';', 1)[0]

    def test_complete_authentication_and_session_rotation(self):
        cookie = self.register()
        status, headers, body = self.request('/api/session', cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(body['user']['email'], 'user@example.com')
        status, headers, _ = self.request('/api/login', {
            'email': 'USER@example.com', 'password': 'long-password-123'}, cookie=cookie)
        self.assertEqual(status, 200)
        new_cookie = headers['Set-Cookie'].split(';', 1)[0]
        self.assertNotEqual(cookie, new_cookie)
        self.assertIn('HttpOnly', headers['Set-Cookie'])
        self.assertIn('SameSite=Lax', headers['Set-Cookie'])
        self.assertIsNone(self.request('/api/session', cookie=cookie)[2]['user'])
        self.assertEqual(self.request('/api/logout', {}, cookie=new_cookie)[0], 200)
        self.assertIsNone(self.request('/api/session', cookie=new_cookie)[2]['user'])

    def test_password_and_session_are_not_stored_in_plaintext(self):
        cookie = self.register()
        with self.server.connect() as db:
            user = db.execute('SELECT * FROM users').fetchone()
            session = db.execute('SELECT * FROM sessions').fetchone()
        self.assertNotEqual(user['password_hash'], 'long-password-123')
        self.assertEqual(len(user['salt']), 32)
        self.assertEqual(session['token_hash'], hashlib.sha256(cookie.split('=', 1)[1].encode()).hexdigest())

    def test_failed_login_and_unknown_user_have_same_error(self):
        self.register()
        responses = [self.request('/api/login', {'email': email, 'password': 'wrong-password-123'})
                     for email in ['user@example.com', 'unknown@example.com']]
        self.assertEqual(responses[0][0], 401)
        self.assertEqual(responses[0][2], responses[1][2])

    def test_duplicate_email_and_validation(self):
        self.register()
        self.assertEqual(self.request('/api/register', {
            'email': 'USER@EXAMPLE.COM', 'password': 'another-password'})[0], 409)
        for body in [[], {}, {'email': 'bad', 'password': 'long-password-123'},
                     {'email': 'test@example.com', 'password': 'short'},
                     {'email': 'test@example.com', 'password': 'x' * 129}]:
            with self.subTest(body=body):
                self.assertEqual(self.request('/api/register', body)[0], 400)

    def test_expired_session_and_invalid_cookie(self):
        cookie = self.register()
        with self.server.connect() as db:
            db.execute('UPDATE sessions SET expires = ?', (time.time() - 1,))
        self.assertIsNone(self.request('/api/session', cookie=cookie)[2]['user'])
        self.assertIsNone(self.request('/api/session', cookie='session=forged')[2]['user'])

    def test_csrf_and_host_protection(self):
        for headers in [{'Origin': 'https://evil.example'}, {'Origin': 'null'},
                        {'X-Requested-With': ''}, {'Sec-Fetch-Site': 'cross-site'},
                        {'Host': 'evil.example'}]:
            with self.subTest(headers=headers):
                self.assertEqual(self.request('/api/logout', {}, headers=headers)[0], 403)
        self.assertEqual(self.request('/api/logout', {}, headers={
            'Origin': f'http://127.0.0.1:{self.server.server_port}'})[0], 200)

    def test_rate_limit(self):
        for _ in range(15):
            self.assertEqual(self.request('/api/login', {})[0], 400)
        self.assertEqual(self.request('/api/login', {})[0], 429)

    def test_static_allowlist_and_security_headers(self):
        for path in ['/', '/app.js', '/style.css']:
            status, headers, _ = self.request(path)
            self.assertEqual(status, 200)
            self.assertEqual(headers['Cache-Control'], 'no-store')
            self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])
        for path in ['/server.py', '/data/auth.sqlite3', '/../server.py']:
            self.assertEqual(self.request(path)[0], 404)


if __name__ == '__main__':
    unittest.main()
