"""Local login application. Run with python3 server.py."""

import hashlib
from contextlib import contextmanager
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
SESSION_TTL = 7 * 24 * 60 * 60
ITERATIONS = 600_000


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()


class AuthServer(ThreadingHTTPServer):
    def __init__(self, address, database):
        self.database = str(database)
        self.attempts = {}
        self.attempts_lock = threading.Lock()
        # The same password work is performed for unknown accounts.
        self.dummy_salt = secrets.token_hex(16)
        self.dummy_hash = password_hash(secrets.token_hex(32), self.dummy_salt)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL,
                    salt TEXT NOT NULL, password_hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL,
                    expires REAL NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id)
                );
            """)
        super().__init__(address, Handler)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.database)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def rate_limited(self, ip):
        now = time.monotonic()
        with self.attempts_lock:
            self.attempts = {key: [t for t in times if now - t < 600]
                             for key, times in self.attempts.items() if times[-1] > now - 600}
            times = self.attempts.setdefault(ip, [])
            if len(times) >= 15:
                return True
            times.append(now)
            return False


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def respond(self, status, payload, cookie=None):
        self.send_bytes(status, json.dumps(payload, ensure_ascii=False).encode(),
                        "application/json; charset=utf-8", cookie)

    def send_bytes(self, status, body, content_type, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def valid_host(self):
        return self.headers.get("Host") in {
            f"localhost:{self.server.server_port}", f"127.0.0.1:{self.server.server_port}"
        }

    def token_hash(self):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        token = cookies.get("session")
        return hashlib.sha256(token.value.encode()).hexdigest() if token else None

    def session_cookie(self, token, max_age=SESSION_TTL):
        return f"session={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age={max_age}"

    def do_GET(self):
        if not self.valid_host():
            return self.respond(403, {"error": "허용되지 않은 호스트입니다."})
        path = self.path.split("?", 1)[0]
        if path == "/api/session":
            with self.server.connect() as db:
                user = db.execute("""SELECT users.email FROM sessions JOIN users ON users.id = sessions.user_id
                                     WHERE token_hash = ? AND expires > ?""",
                                  (self.token_hash(), time.time())).fetchone()
            return self.respond(200, {"user": dict(user) if user else None})
        assets = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                  "/style.css": ("style.css", "text/css; charset=utf-8")}
        if path not in assets:
            return self.respond(404, {"error": "페이지를 찾을 수 없습니다."})
        name, kind = assets[path]
        self.send_bytes(200, (ROOT / "static" / name).read_bytes(), kind)

    def do_POST(self):
        if not self.valid_host():
            return self.respond(403, {"error": "허용되지 않은 호스트입니다."})
        origin = self.headers.get("Origin")
        if (self.headers.get("X-Requested-With") != "login-app"
                or self.headers.get("Sec-Fetch-Site") == "cross-site"
                or (origin and origin != f"http://{self.headers['Host']}")):
            return self.respond(403, {"error": "요청 출처를 확인할 수 없습니다."})
        if self.path not in ("/api/register", "/api/login", "/api/logout"):
            return self.respond(404, {"error": "요청을 찾을 수 없습니다."})
        if self.path == "/api/logout":
            with self.server.connect() as db:
                db.execute("DELETE FROM sessions WHERE token_hash = ?", (self.token_hash(),))
            return self.respond(200, {"ok": True}, self.session_cookie("", 0))
        if self.server.rate_limited(self.client_address[0]):
            return self.respond(429, {"error": "요청이 너무 많습니다. 10분 후 다시 시도해 주세요."})
        if self.headers.get("Content-Type", "").split(";", 1)[0] != "application/json":
            return self.respond(415, {"error": "JSON 요청이 필요합니다."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                return self.respond(413, {"error": "요청 크기가 올바르지 않습니다."})
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError()
            email, password = body.get("email"), body.get("password")
            if not isinstance(email, str) or not isinstance(password, str):
                raise ValueError()
            email = email.strip().lower()
            if len(email) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                return self.respond(400, {"error": "올바른 이메일 주소를 입력해 주세요."})
            if not 12 <= len(password) <= 128:
                return self.respond(400, {"error": "비밀번호는 12~128자로 입력해 주세요."})
        except (ValueError, UnicodeDecodeError):
            return self.respond(400, {"error": "입력 내용을 확인해 주세요."})
        with self.server.connect() as db:
            if self.path == "/api/register":
                salt = secrets.token_hex(16)
                hashed = password_hash(password, salt)
                try:
                    user_id = db.execute("INSERT INTO users(email, salt, password_hash) VALUES (?, ?, ?)",
                                         (email, salt, hashed)).lastrowid
                except sqlite3.IntegrityError:
                    return self.respond(409, {"error": "사용할 수 없는 이메일입니다. 로그인하거나 다른 이메일을 입력해 주세요."})
            else:
                user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
                candidate = password_hash(password, user["salt"] if user else self.server.dummy_salt)
                expected = user["password_hash"] if user else self.server.dummy_hash
                if not hmac.compare_digest(candidate, expected) or not user:
                    return self.respond(401, {"error": "이메일 또는 비밀번호가 올바르지 않습니다."})
                user_id = user["id"]
            token = secrets.token_urlsafe(32)
            db.execute("DELETE FROM sessions WHERE expires <= ? OR token_hash = ?", (time.time(), self.token_hash()))
            db.execute("INSERT INTO sessions VALUES (?, ?, ?)",
                       (hashlib.sha256(token.encode()).hexdigest(), user_id, time.time() + SESSION_TTL))
        self.respond(201 if self.path == "/api/register" else 200,
                     {"user": {"email": email}}, self.session_cookie(token))


if __name__ == "__main__":
    directory = ROOT / "data"
    directory.mkdir(mode=0o700, exist_ok=True)
    os.umask(0o077)
    port = int(os.environ.get("PORT", "8000"))
    with AuthServer(("127.0.0.1", port), directory / "auth.sqlite3") as server:
        print(f"로그인 앱 실행 중: http://localhost:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
