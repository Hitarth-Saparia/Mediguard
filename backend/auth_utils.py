# auth_utils.py — MediGuard AI Security & Authentication Utilities

import os
import re
import time
import uuid
import hashlib
import secrets
import threading
from functools import wraps
from collections import defaultdict
import bcrypt
import jwt
from flask import jsonify, request

# ─────────────────────────────────────────────────────────────────────────────
# JWT CONFIGURATION
# ─────────────────────────────────────────────────────────────────────────────
_DEFAULT_DEV_SECRET = None

def _is_production() -> bool:
    env = (os.getenv("FLASK_ENV") or os.getenv("ENV") or os.getenv("APP_ENV") or "").strip().lower()
    return env == "production"


def _get_jwt_secret() -> str:
    global _DEFAULT_DEV_SECRET
    secret = os.getenv("JWT_SECRET", "").strip()
    if _is_production():
        if not secret or len(secret) < 32 or secret.startswith("replace_with_"):
            raise RuntimeError(
                "JWT_SECRET must be set to a strong (>=32 char) random secret in production."
            )
        return secret
    if not secret:
        # Generate a runtime process secret in local dev so it's never a predictable hardcoded string
        if _DEFAULT_DEV_SECRET is None:
            _DEFAULT_DEV_SECRET = secrets.token_hex(32)
            print("[auth_utils] WARNING: JWT_SECRET not set; using ephemeral dev secret (tokens will invalidate on restart).")
        return _DEFAULT_DEV_SECRET
    return secret

def get_jwt_secret() -> str:
    return _get_jwt_secret()

JWT_SECRET = _get_jwt_secret()
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_SECONDS = int(os.getenv("JWT_EXPIRY_SECONDS", str(24 * 3600)))  # 24 hours

# In-memory token revocation fallback: { token_hash: revoked_at_timestamp }
_REVOKED_TOKENS = {}
_REVOCATION_LOCK = threading.Lock()
_REDIS_CLIENT = None
_REDIS_CHECKED = False


def _get_redis():
    global _REDIS_CLIENT, _REDIS_CHECKED
    if _REDIS_CHECKED:
        return _REDIS_CLIENT
    _REDIS_CHECKED = True
    url = os.getenv("REDIS_URL", "").strip()
    if not url:
        return None
    try:
        import redis
        client = redis.from_url(url, decode_responses=True, socket_connect_timeout=2)
        client.ping()
        _REDIS_CLIENT = client
    except Exception:
        _REDIS_CLIENT = None
    return _REDIS_CLIENT


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def revoke_token(token: str) -> None:
    """Blacklist a JWT token upon logout (Redis -> MySQL -> in-memory fallback)."""
    if not token:
        return
    token = token.replace("Bearer ", "").strip()
    digest = _token_digest(token)

    with _REVOCATION_LOCK:
        _REVOKED_TOKENS[digest] = time.time()
        now = time.time()
        expired = [t for t, ts in _REVOKED_TOKENS.items() if now - ts > 48 * 3600]
        for t in expired:
            _REVOKED_TOKENS.pop(t, None)

    r = _get_redis()
    if r is not None:
        try:
            r.setex(f"revoked_jwt:{digest}", JWT_EXPIRY_SECONDS, "1")
            return
        except Exception:
            pass

    db = None
    try:
        from config import get_db
        db = get_db()
        c = db.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS revoked_tokens (
                token_hash VARCHAR(64) PRIMARY KEY,
                expires_at DATETIME NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute("DELETE FROM revoked_tokens WHERE expires_at < UTC_TIMESTAMP()")
        c.execute(
            "REPLACE INTO revoked_tokens (token_hash, expires_at) VALUES (%s, DATE_ADD(UTC_TIMESTAMP(), INTERVAL %s SECOND))",
            (digest, JWT_EXPIRY_SECONDS),
        )
        db.commit()
    except Exception:
        pass
    finally:
        if db:
            try:
                db.close()
            except Exception:
                pass


def is_token_revoked(token: str) -> bool:
    """Check if token is blacklisted across Redis, MySQL, or local fallback."""
    if not token:
        return False
    token = token.replace("Bearer ", "").strip()
    digest = _token_digest(token)

    with _REVOCATION_LOCK:
        if digest in _REVOKED_TOKENS:
            return True

    r = _get_redis()
    if r is not None:
        try:
            if r.exists(f"revoked_jwt:{digest}"):
                return True
        except Exception:
            pass

    db = None
    try:
        from config import get_db
        db = get_db()
        c = db.cursor()
        c.execute(
            "SELECT 1 FROM revoked_tokens WHERE token_hash=%s AND expires_at >= UTC_TIMESTAMP() LIMIT 1",
            (digest,),
        )
        return c.fetchone() is not None
    except Exception:
        return False
    finally:
        if db:
            try:
                db.close()
            except Exception:
                pass

def create_jwt_token(user_id: int, role: str, email: str = "") -> str:
    """Create a signed, cryptographically secure JWT."""
    now = int(time.time())
    payload = {
        "sub": str(user_id),
        "role": str(role).lower().strip(),
        "email": str(email).strip().lower(),
        "iat": now,
        "exp": now + JWT_EXPIRY_SECONDS,
        "jti": str(uuid.uuid4())
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm=JWT_ALGORITHM)

def verify_jwt_token(token: str) -> dict | None:
    """Validate signature, expiration, structure, and blacklist status."""
    if not token:
        return None
    token = token.replace("Bearer ", "").strip()
    if is_token_revoked(token):
        return None
    try:
        payload = jwt.decode(
            token,
            _get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "role", "exp", "iat"]}
        )
        return payload
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError, Exception):
        return None

# ─────────────────────────────────────────────────────────────────────────────
# PASSWORD SECURITY & TRANSPARENT MIGRATION
# ─────────────────────────────────────────────────────────────────────────────

def validate_password_strength(password: str) -> tuple[bool, str]:
    """Ensure password meets reasonable minimum security requirements."""
    if not password or not isinstance(password, str):
        return False, "Password is required"
    if len(password) < 8:
        return False, "Password must be at least 8 characters long"
    if len(password) > 128:
        return False, "Password exceeds maximum allowable length"
    if not re.search(r"[A-Z]", password):
        return False, "Password must contain at least one uppercase letter"
    if not re.search(r"[a-z]", password):
        return False, "Password must contain at least one lowercase letter"
    if not re.search(r"\d", password):
        return False, "Password must contain at least one number"
    if not re.search(r"[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>\/?]", password):
        return False, "Password must contain at least one special character"
    return True, ""

def hash_password(password: str) -> str:
    """Hash password using salted bcrypt with work factor 12."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

def verify_password(plain_password: str, hashed: str) -> bool:
    """Verify password against a bcrypt hash."""
    if not plain_password or not hashed:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False

def verify_and_upgrade_password(plain_password: str, stored_hash: str, user_id: int = None, db = None) -> bool:
    """
    Verify password against stored hash.
    Supports bcrypt and transparently upgrades legacy SHA-256 hashes to bcrypt on successful login.
    """
    if not plain_password or not stored_hash:
        return False

    # Check 1: Modern bcrypt hash
    if stored_hash.startswith("$2b$") or stored_hash.startswith("$2a$"):
        try:
            return bcrypt.checkpw(plain_password.encode("utf-8"), stored_hash.encode("utf-8"))
        except Exception:
            return False

    # Check 2: Legacy SHA-256 hash (64 hex characters)
    legacy_sha = hashlib.sha256(plain_password.encode("utf-8")).hexdigest()
    if hmac_equal := secrets.compare_digest(legacy_sha, stored_hash):
        # Auto-upgrade stored hash to bcrypt in database if user_id and db are provided
        if user_id and db:
            try:
                new_bcrypt_hash = hash_password(plain_password)
                cursor = db.cursor()
                cursor.execute("UPDATE users SET password=%s WHERE id=%s", (new_bcrypt_hash, user_id))
                db.commit()
            except Exception:
                pass
        return True

    return False

# ─────────────────────────────────────────────────────────────────────────────
# IDENTITY & RBAC RESOLUTION
# ─────────────────────────────────────────────────────────────────────────────

def get_token_user(req) -> int | None:
    """Extract and verify user_id from Bearer token."""
    raw_header = req.headers.get("Authorization", "").strip()
    if not raw_header:
        return None
    token = raw_header.replace("Bearer ", "").strip()
    payload = verify_jwt_token(token)
    if payload and "sub" in payload:
        try:
            return int(payload["sub"])
        except (ValueError, TypeError):
            return None
    return None

def get_current_user(req) -> dict | None:
    """Resolve and return user record from the verified JWT."""
    raw_header = req.headers.get("Authorization", "").strip()
    if not raw_header:
        return None
    token = raw_header.replace("Bearer ", "").strip()
    payload = verify_jwt_token(token)
    if not payload or "sub" not in payload:
        return None

    try:
        user_id = int(payload["sub"])
    except (ValueError, TypeError):
        return None

    from config import get_db
    db = None
    try:
        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT id, name, email, role, phone FROM users WHERE id=%s", (user_id,))
        user = cursor.fetchone()
        if user:
            return user
    except Exception:
        pass
    finally:
        if db:
            try:
                db.close()
            except Exception:
                pass

    # Fallback to cryptographically verified claims from the signed JWT
    return {
        "id": user_id,
        "name": payload.get("name", "User"),
        "email": payload.get("email", ""),
        "role": payload.get("role", "patient"),
        "phone": payload.get("phone", "")
    }

def require_roles(*roles):
    """Decorator for strict role-based access control based on verified JWT."""
    allowed_roles = {r.lower().strip() for r in roles}

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = get_current_user(request)
            if not user:
                return jsonify({"error": "Unauthorized: valid authentication token required"}), 401
            user_role = (user.get("role") or "").lower().strip()
            if allowed_roles and user_role not in allowed_roles:
                return jsonify({"error": "Forbidden: insufficient permissions for this resource"}), 403

            request.current_user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator

# ─────────────────────────────────────────────────────────────────────────────
# RATE LIMITING (SLIDING WINDOW)
# ─────────────────────────────────────────────────────────────────────────────

_RATE_LIMIT_STORE = defaultdict(list)
_RATE_LIMIT_LOCK = threading.Lock()

def _check_rate_limit_redis(r, key: str, max_requests: int, window_seconds: int, now: float) -> int | None:
    """Return retry_after seconds if limited, 0 if allowed, or None on Redis error."""
    try:
        rkey = f"rl:{key}"
        pipe = r.pipeline()
        pipe.zremrangebyscore(rkey, 0, now - window_seconds)
        pipe.zcard(rkey)
        _, count = pipe.execute()
        if count >= max_requests:
            oldest = r.zrange(rkey, 0, 0, withscores=True)
            oldest_ts = oldest[0][1] if oldest else now
            return max(1, int(window_seconds - (now - oldest_ts)) + 1)
        pipe2 = r.pipeline()
        pipe2.zadd(rkey, {f"{now}:{uuid.uuid4().hex[:6]}": now})
        pipe2.expire(rkey, window_seconds)
        pipe2.execute()
        return 0
    except Exception:
        return None


def _check_rate_limit_db(key: str, max_requests: int, window_seconds: int, now: float) -> int | None:
    """Return retry_after seconds if limited, 0 if allowed, or None if DB unavailable."""
    db = None
    try:
        from config import get_db
        db = get_db()
        c = db.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS rate_limits (
                id INT AUTO_INCREMENT PRIMARY KEY,
                limit_key VARCHAR(255) NOT NULL,
                hit_at DOUBLE NOT NULL,
                INDEX idx_rl_key_time (limit_key, hit_at)
            )
        """)
        window_start = now - window_seconds
        c.execute("DELETE FROM rate_limits WHERE limit_key=%s AND hit_at <= %s", (key, window_start))
        c.execute("SELECT hit_at FROM rate_limits WHERE limit_key=%s ORDER BY hit_at ASC", (key,))
        rows = c.fetchall()
        if len(rows) >= max_requests:
            db.commit()
            oldest_ts = float(rows[0][0])
            return max(1, int(window_seconds - (now - oldest_ts)) + 1)
        c.execute("INSERT INTO rate_limits (limit_key, hit_at) VALUES (%s, %s)", (key, now))
        db.commit()
        return 0
    except Exception:
        return None
    finally:
        if db:
            try:
                db.close()
            except Exception:
                pass


def rate_limit(max_requests: int = 5, window_seconds: int = 60, key_func=None):
    """
    Sliding window rate limiter per client IP or custom key.
    Uses Redis -> MySQL -> in-memory fallback. Returns HTTP 429 with Retry-After when exceeded.
    """
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if key_func:
                client_key = key_func(request)
            else:
                client_key = request.headers.get("X-Forwarded-For", request.remote_addr or "127.0.0.1").split(",")[0].strip()

            endpoint_key = f"{request.path}:{client_key}"
            now = time.time()

            retry_after = None
            r = _get_redis()
            if r is not None:
                retry_after = _check_rate_limit_redis(r, endpoint_key, max_requests, window_seconds, now)
            if retry_after is None:
                retry_after = _check_rate_limit_db(endpoint_key, max_requests, window_seconds, now)

            if retry_after is None:
                window_start = now - window_seconds
                with _RATE_LIMIT_LOCK:
                    timestamps = [t for t in _RATE_LIMIT_STORE[endpoint_key] if t > window_start]
                    if len(timestamps) >= max_requests:
                        retry_after = max(1, int(window_seconds - (now - timestamps[0])) + 1)
                        _RATE_LIMIT_STORE[endpoint_key] = timestamps
                    else:
                        timestamps.append(now)
                        _RATE_LIMIT_STORE[endpoint_key] = timestamps
                        retry_after = 0

            if retry_after > 0:
                resp = jsonify({
                    "error": "Too many requests. Please slow down and try again later.",
                    "retry_after_seconds": retry_after,
                })
                resp.status_code = 429
                resp.headers["Retry-After"] = str(retry_after)
                return resp

            return fn(*args, **kwargs)

        return wrapper

    return decorator
