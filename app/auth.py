import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import Cookie, Depends, Header, HTTPException

from app.config import DATA_DIR

_INSECURE_DEFAULTS = {"", "local-it-dev-secret-change-me", "changeme", "secret"}
_SECRET_FILE = DATA_DIR / ".session_secret"


def _load_or_create_session_secret() -> str:
    env_secret = (os.getenv("SESSION_SECRET") or "").strip()
    if env_secret and env_secret not in _INSECURE_DEFAULTS and len(env_secret) >= 16:
        return env_secret
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if _SECRET_FILE.exists():
            stored = _SECRET_FILE.read_text(encoding="utf-8").strip()
            if len(stored) >= 32:
                return stored
        generated = secrets.token_hex(32)
        _SECRET_FILE.write_text(generated, encoding="utf-8")
        try:
            os.chmod(_SECRET_FILE, 0o600)
        except Exception:
            pass
        return generated
    except Exception:
        return secrets.token_hex(32)


SESSION_SECRET = _load_or_create_session_secret()
COOKIE_NAME = "local_it_session"
SESSION_TTL = int(os.getenv("SESSION_TTL_SECONDS", str(60 * 60 * 8)))


class LoginRateLimiter:
    """In-memory thread-safe login rate limiter to prevent brute-force & AD lockout."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 600, lock_seconds: int = 600, max_keys: int = 4096):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.lock_seconds = lock_seconds
        self.max_keys = max_keys
        self._lock = threading.Lock()
        self._failures: Dict[str, List[float]] = {}
        self._locked_until: Dict[str, float] = {}
        self._last_prune: float = 0.0

    def _keys(self, client_ip: str, username: str) -> Tuple[str, str]:
        ip = (client_ip or "unknown").strip()
        user = (username or "").strip().lower()
        return f"ip_user:{ip}:{user}", f"ip:{ip}"

    def prune_expired(self, now: Optional[float] = None) -> None:
        ts = time.time() if now is None else now
        cutoff = ts - self.window_seconds
        with self._lock:
            self._prune_locked(ts, cutoff)

    def _prune_locked(self, now: float, cutoff: float) -> None:
        expired_locks = [k for k, until in self._locked_until.items() if until <= now]
        for k in expired_locks:
            self._locked_until.pop(k, None)
        empty_failures = []
        for k, arr in self._failures.items():
            kept = [t for t in arr if t >= cutoff]
            if kept:
                self._failures[k] = kept
            else:
                empty_failures.append(k)
        for k in empty_failures:
            self._failures.pop(k, None)
        if len(self._failures) > self.max_keys:
            # Drop oldest entries if flooded by spoofed keys
            ordered = sorted(self._failures.items(), key=lambda kv: kv[1][-1] if kv[1] else 0.0)
            for k, _ in ordered[: len(self._failures) - self.max_keys]:
                self._failures.pop(k, None)
        self._last_prune = now

    def _maybe_prune_locked(self, now: float) -> None:
        if now - self._last_prune >= 60.0 or len(self._failures) > self.max_keys or len(self._locked_until) > self.max_keys:
            self._prune_locked(now, now - self.window_seconds)

    def check_locked(self, client_ip: str, username: str) -> Optional[int]:
        now = time.time()
        pair_key, ip_key = self._keys(client_ip, username)
        with self._lock:
            self._maybe_prune_locked(now)
            for k in (pair_key, ip_key):
                until = self._locked_until.get(k, 0.0)
                if until > now:
                    return int(until - now) + 1
                if until:
                    self._locked_until.pop(k, None)
        return None

    def record_failure(self, client_ip: str, username: str) -> Optional[int]:
        now = time.time()
        cutoff = now - self.window_seconds
        pair_key, ip_key = self._keys(client_ip, username)
        with self._lock:
            self._maybe_prune_locked(now)
            arr = [t for t in self._failures.get(pair_key, []) if t >= cutoff]
            arr.append(now)
            self._failures[pair_key] = arr
            if len(arr) >= self.max_attempts:
                self._locked_until[pair_key] = now + self.lock_seconds
                self._failures.pop(pair_key, None)
                return self.lock_seconds

            ip_arr = [t for t in self._failures.get(ip_key, []) if t >= cutoff]
            ip_arr.append(now)
            self._failures[ip_key] = ip_arr
            if len(ip_arr) >= self.max_attempts * 3:
                self._locked_until[ip_key] = now + self.lock_seconds
                self._failures.pop(ip_key, None)
                return self.lock_seconds
        return None

    def record_success(self, client_ip: str, username: str) -> None:
        pair_key, _ = self._keys(client_ip, username)
        with self._lock:
            self._failures.pop(pair_key, None)
            self._locked_until.pop(pair_key, None)


login_limiter = LoginRateLimiter(max_attempts=5, window_seconds=600, lock_seconds=600)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, hex_hash = stored.split("$", 1)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000)
    return hmac.compare_digest(dk.hex(), hex_hash)


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def create_session_token(user: Dict[str, Any]) -> str:
    payload = {
        "uid": int(user["id"]),
        "username": user["username"],
        "display_name": user.get("display_name") or user["username"],
        "role": user["role"],
        "tv": int(user.get("token_version") or 1),
        "exp": int(time.time()) + SESSION_TTL,
    }
    raw = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).digest()
    return f"{raw}.{_b64encode(sig)}"


def decode_session_token(token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token or "." not in token:
        return None
    try:
        raw, sig_b64 = token.split(".", 1)
        expected = hmac.new(SESSION_SECRET.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(_b64encode(expected), sig_b64):
            return None
        payload = json.loads(_b64decode(raw).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


def get_current_user(
    local_it_session: Optional[str] = Cookie(default=None),
    authorization: Optional[str] = Header(default=None),
) -> Dict[str, Any]:
    token = local_it_session or extract_bearer_token(authorization)
    payload = decode_session_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="请先登录")

    from app.db import query_one

    row = query_one(
        "SELECT id, username, display_name, role, token_version, is_active FROM admin_users WHERE id=%s",
        (payload["uid"],),
    )
    if not row or not int(row.get("is_active", 1)):
        raise HTTPException(status_code=401, detail="账号已禁用或不存在，请重新登录")
    if int(row.get("token_version") or 1) != int(payload.get("tv") or 1):
        raise HTTPException(status_code=401, detail="登录凭证已失效（密码或权限已变更），请重新登录")

    return {
        "uid": row["id"],
        "username": row["username"],
        "display_name": row["display_name"] or row["username"],
        "role": row["role"],
        "tv": int(row.get("token_version") or 1),
    }


ROLE_LABELS = {
    "admin": "超级管理员",
    "operator": "IT 操作员",
    "auditor": "只读合规审计员",
}


def require_roles(*allowed_roles: str):
    def _dep(user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        role = user.get("role", "auditor")
        if role not in allowed_roles:
            allowed_names = " / ".join(ROLE_LABELS.get(r, r) for r in allowed_roles)
            raise HTTPException(status_code=403, detail=f"权限不足：此操作仅限 {allowed_names}")
        return user
    return _dep
