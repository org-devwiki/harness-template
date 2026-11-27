"""파일에 계정을 저장하고 비밀번호를 검증한다."""

import hashlib
import hmac
import json
from pathlib import Path
import secrets
import tempfile


USERS_PATH = Path(__file__).resolve().parent.parent / "data" / "users.json"
ITERATIONS = 600_000


def _valid_input(email, password):
    return (
        isinstance(email, str)
        and isinstance(password, str)
        and bool(email.strip())
        and bool(password.strip())
    )


def _load_users():
    if not USERS_PATH.exists():
        return {}
    users = json.loads(USERS_PATH.read_text(encoding="utf-8"))
    if not isinstance(users, dict):
        raise ValueError("계정 파일 형식 오류")
    return users


def _save_users(users):
    USERS_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=USERS_PATH.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            json.dump(users, temporary, ensure_ascii=False, indent=2)
            temporary.write("\n")
        temporary_path.replace(USERS_PATH)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def _password_hash(password, salt, iterations):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations
    ).hex()


def signup(email, password):
    """빈 입력과 중복 이메일을 거부하고 저장에 성공하면 True를 반환한다."""
    if not _valid_input(email, password):
        return False
    email = email.strip().casefold()
    try:
        users = _load_users()
        if email in users:
            return False
        salt = secrets.token_bytes(16)
        users[email] = {
            "salt": salt.hex(),
            "iterations": ITERATIONS,
            "password_hash": _password_hash(password, salt, ITERATIONS),
        }
        _save_users(users)
    except (OSError, ValueError, UnicodeError):
        return False
    return True


def login(email, password):
    """저장된 계정의 비밀번호가 일치하면 True를 반환한다."""
    if not _valid_input(email, password):
        return False
    email = email.strip().casefold()
    try:
        account = _load_users().get(email)
        if not isinstance(account, dict):
            return False
        salt = bytes.fromhex(account["salt"])
        iterations = account["iterations"]
        stored_hash = account["password_hash"]
        if (
            len(salt) != 16
            or type(iterations) is not int
            or iterations != ITERATIONS
            or not isinstance(stored_hash, str)
            or len(stored_hash) != 64
        ):
            return False
        return hmac.compare_digest(
            _password_hash(password, salt, iterations), stored_hash
        )
    except (OSError, ValueError, KeyError, TypeError, UnicodeError):
        return False
