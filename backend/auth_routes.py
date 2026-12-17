"""
auth_routes.py  –  MediGuard AI  ·  Extended Authentication Routes
Adds: Phone OTP login  |  Google OAuth login
-------------------------------------------------------------------
HOW TO WIRE IN:
  1. pip install requests
  2. In app.py, add near the top:
       from auth_routes import register_auth_routes
  3. After  app = Flask(__name__)  add:
       register_auth_routes(app)
  4. Add to your .env:
       GOOGLE_CLIENT_ID=<your-google-client-id>
       OTP_EXPIRE_MINUTES=10
"""

import random, string, datetime, hashlib, os, json, secrets, smtplib, requests
from email.message import EmailMessage
from flask import request, jsonify
from config import get_db
from auth_utils import (
    create_jwt_token, rate_limit, _get_redis,
    hash_password, validate_password_strength, get_current_user
)

# Fallback in-memory OTP store if both Redis and MySQL are unavailable
_otp_store: dict = {}

GOOGLE_CLIENT_ID  = os.getenv("GOOGLE_CLIENT_ID", "")
OTP_EXPIRE_MINS   = int(os.getenv("OTP_EXPIRE_MINUTES", "10"))
MAX_OTP_ATTEMPTS  = 5

# ─────────────────────────────────────────────────────────────────
#  HELPERS
# ─────────────────────────────────────────────────────────────────

def _hash(p: str) -> str:
    return hashlib.sha256(p.encode()).hexdigest()

def _gen_otp(length: int = 6) -> str:
    return "".join(random.choices(string.digits, k=length))

def _e164(phone: str, country_code: str) -> str:
    """Normalise to E.164-ish key for storage, e.g. +919876543210"""
    phone = phone.strip().lstrip("0")
    cc    = country_code.strip().lstrip("+")
    return f"+{cc}{phone}"

def _send_otp_sms(e164: str, otp: str) -> bool:
    import requests
    url = "https://api.msg91.com/api/v5/otp"
    params = {
        "template_id": os.getenv("MSG91_TEMPLATE_ID"),
        "mobile": e164.lstrip("+"),
        "authkey": os.getenv("MSG91_AUTHKEY"),
        "otp": otp,
    }
    r = requests.post(url, json=params, timeout=5)
    return r.status_code == 200

def _ensure_auth_tables():
    """Ensure the auth-related columns exist even on a fresh database."""
    db = get_db()
    try:
        c = db.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id         INT AUTO_INCREMENT PRIMARY KEY,
                name       VARCHAR(200) NOT NULL,
                email      VARCHAR(200) DEFAULT NULL UNIQUE,
                password   VARCHAR(255) NOT NULL,
                role       VARCHAR(50) DEFAULT 'patient',
                specialty  VARCHAR(100) DEFAULT NULL,
                phone      VARCHAR(20) DEFAULT NULL,
                google_id  VARCHAR(200) DEFAULT NULL,
                avatar     VARCHAR(500) DEFAULT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Use independent ALTERs for broader MySQL compatibility.
        try:
            c.execute("ALTER TABLE users ADD COLUMN phone VARCHAR(20) DEFAULT NULL")
        except Exception:
            pass
        try:
            c.execute("ALTER TABLE users ADD COLUMN google_id VARCHAR(200) DEFAULT NULL")
        except Exception:
            pass
        try:
            c.execute("ALTER TABLE users ADD COLUMN avatar VARCHAR(500) DEFAULT NULL")
        except Exception:
            pass
        c.execute("""
            CREATE TABLE IF NOT EXISTS otp_codes (
                phone_e164 VARCHAR(32) PRIMARY KEY,
                otp_hash   VARCHAR(64) NOT NULL,
                expires_at DATETIME NOT NULL,
                attempts   INT DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        try:
            c.execute("ALTER TABLE users ADD COLUMN email_verified TINYINT(1) DEFAULT 0")
        except Exception:
            pass
        db.commit()
    finally:
        db.close()

def _get_or_create_user_by_phone(db, phone_e164: str) -> dict:
    """Find user by phone, or auto-create a guest account."""
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT id,name,email,role,phone FROM users WHERE phone=%s", (phone_e164,))
    user = cursor.fetchone()
    if user:
        return user
    # Create new minimal user
    name = "User " + phone_e164[-4:]
    cursor.execute(
        "INSERT INTO users (name, phone, role, password) VALUES (%s, %s, %s, %s)",
        (name, phone_e164, "patient", _hash("phone_auth"))
    )
    db.commit()
    uid = cursor.lastrowid
    return {"id": uid, "name": name, "email": None, "role": "patient", "phone": phone_e164}

def _get_or_create_user_by_google(db, gid: str, email: str, name: str, picture: str = "") -> dict:
    """Find or auto-create a user from Google credentials."""
    cursor = db.cursor(dictionary=True)
    # Try by google_id column first, fall back to email
    cursor.execute("SELECT id,name,email,role FROM users WHERE google_id=%s", (gid,))
    user = cursor.fetchone()
    if not user and email:
        cursor.execute("SELECT id,name,email,role FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()
        if user:
            # Link google_id
            cursor.execute("UPDATE users SET google_id=%s WHERE id=%s", (gid, user["id"]))
            db.commit()
    if not user:
        cursor.execute(
            "INSERT INTO users (name, email, google_id, role, password) VALUES (%s,%s,%s,%s,%s)",
            (name, email, gid, "patient", _hash("google_oauth"))
        )
        db.commit()
        uid = cursor.lastrowid
        user = {"id": uid, "name": name, "email": email, "role": "patient"}
    return user

# from auth_utils import create_jwt_token, rate_limit

def _save_otp(e164: str, otp: str, expires: datetime.datetime) -> None:
    otp_hash = _hash(otp)
    r = _get_redis()
    if r is not None:
        try:
            payload = json.dumps({"otp_hash": otp_hash, "attempts": 0})
            r.setex(f"otp:{e164}", OTP_EXPIRE_MINS * 60, payload)
            return
        except Exception:
            pass
    db = None
    try:
        db = get_db()
        c = db.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS otp_codes (
                phone_e164 VARCHAR(32) PRIMARY KEY,
                otp_hash   VARCHAR(64) NOT NULL,
                expires_at DATETIME NOT NULL,
                attempts   INT DEFAULT 0,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute(
            "REPLACE INTO otp_codes (phone_e164, otp_hash, expires_at, attempts) VALUES (%s, %s, %s, 0)",
            (e164, otp_hash, expires),
        )
        db.commit()
        return
    except Exception:
        pass
    finally:
        if db:
            try:
                db.close()
            except Exception:
                pass
    _otp_store[e164] = {"otp_hash": otp_hash, "expires_at": expires, "attempts": 0}


def _verify_and_consume_otp(e164: str, otp_input: str) -> tuple[bool, str, int]:
    """Verify OTP against Redis, MySQL, or fallback store. Returns (ok, error_msg, status_code)."""
    input_hash = _hash(otp_input)
    r = _get_redis()
    if r is not None:
        try:
            raw = r.get(f"otp:{e164}")
            if not raw:
                return False, "No OTP requested for this number", 400
            rec = json.loads(raw)
            if rec.get("attempts", 0) >= MAX_OTP_ATTEMPTS:
                r.delete(f"otp:{e164}")
                return False, "Too many wrong attempts. Request a new OTP.", 429
            if not secrets.compare_digest(input_hash, rec.get("otp_hash", "")):
                rec["attempts"] = rec.get("attempts", 0) + 1
                ttl = max(1, r.ttl(f"otp:{e164}"))
                r.setex(f"otp:{e164}", ttl, json.dumps(rec))
                left = MAX_OTP_ATTEMPTS - rec["attempts"]
                return False, f"Incorrect OTP. {left} attempt(s) left.", 401
            r.delete(f"otp:{e164}")
            return True, "", 200
        except Exception:
            pass

    db = None
    try:
        db = get_db()
        c = db.cursor(dictionary=True)
        c.execute("SELECT otp_hash, expires_at, attempts FROM otp_codes WHERE phone_e164=%s", (e164,))
        rec = c.fetchone()
        if not rec:
            return False, "No OTP requested for this number", 400
        if rec["attempts"] >= MAX_OTP_ATTEMPTS:
            c.execute("DELETE FROM otp_codes WHERE phone_e164=%s", (e164,))
            db.commit()
            return False, "Too many wrong attempts. Request a new OTP.", 429
        if datetime.datetime.utcnow() > rec["expires_at"]:
            c.execute("DELETE FROM otp_codes WHERE phone_e164=%s", (e164,))
            db.commit()
            return False, "OTP has expired. Request a new one.", 400
        if not secrets.compare_digest(input_hash, rec["otp_hash"]):
            new_attempts = rec["attempts"] + 1
            c.execute("UPDATE otp_codes SET attempts=%s WHERE phone_e164=%s", (new_attempts, e164))
            db.commit()
            left = MAX_OTP_ATTEMPTS - new_attempts
            return False, f"Incorrect OTP. {left} attempt(s) left.", 401
        c.execute("DELETE FROM otp_codes WHERE phone_e164=%s", (e164,))
        db.commit()
        return True, "", 200
    except Exception:
        pass
    finally:
        if db:
            try:
                db.close()
            except Exception:
                pass

    rec = _otp_store.get(e164)
    if not rec:
        return False, "No OTP requested for this number", 400
    if rec["attempts"] >= MAX_OTP_ATTEMPTS:
        _otp_store.pop(e164, None)
        return False, "Too many wrong attempts. Request a new OTP.", 429
    if datetime.datetime.utcnow() > rec["expires_at"]:
        _otp_store.pop(e164, None)
        return False, "OTP has expired. Request a new one.", 400
    if not secrets.compare_digest(input_hash, rec["otp_hash"]):
        rec["attempts"] += 1
        left = MAX_OTP_ATTEMPTS - rec["attempts"]
        return False, f"Incorrect OTP. {left} attempt(s) left.", 401
    _otp_store.pop(e164, None)
    return True, "", 200


def register_auth_routes(app):
    try:
        _ensure_auth_tables()
    except Exception as e:
        print(f"[auth_routes] Column migration note: {e}")

    # ── 1. Send OTP ───────────────────────────────────────────────
    @app.route("/api/auth/send-otp", methods=["POST"])
    @rate_limit(max_requests=3, window_seconds=60)
    def send_otp():
        body         = request.json or {}
        phone        = body.get("phone", "").strip()
        country_code = body.get("country_code", "91").strip().lstrip("+")

        if not phone or len(phone) < 6:
            return jsonify({"error": "Enter a valid phone number"}), 400

        e164 = _e164(phone, country_code)
        otp  = _gen_otp(6)
        expires = datetime.datetime.utcnow() + datetime.timedelta(minutes=OTP_EXPIRE_MINS)

        _save_otp(e164, otp, expires)

        # Send SMS via MSG91 if configured
        _send_otp_sms(e164, otp)

        return jsonify({
            "message": f"OTP sent to {e164}. Valid for {OTP_EXPIRE_MINS} minutes."
        })

    # ── 2. Verify OTP & log in ────────────────────────────────────
    @app.route("/api/auth/verify-otp", methods=["POST"])
    @rate_limit(max_requests=5, window_seconds=60)
    def verify_otp():
        body         = request.json or {}
        phone        = body.get("phone", "").strip()
        country_code = body.get("country_code", "91").strip().lstrip("+")
        otp_input    = body.get("otp", "").strip()

        if not phone or not otp_input:
            return jsonify({"error": "Phone and OTP are required"}), 400

        e164 = _e164(phone, country_code)
        ok, err_msg, code = _verify_and_consume_otp(e164, otp_input)
        if not ok:
            return jsonify({"error": err_msg}), code

        try:
            _ensure_auth_tables()
            db   = get_db()
            user = _get_or_create_user_by_phone(db, e164)
            db.close()
            token = create_jwt_token(user["id"], user.get("role", "patient"), user.get("email", ""))
            return jsonify({
                "message": "Login successful",
                "token":   token,
                "user":    user
            })
        except Exception as e:
            return jsonify({"error": "Authentication processing failed"}), 500

    # ── 3. Google OAuth (verify ID-token on server) ───────────────
    @app.route("/api/auth/google-login", methods=["POST"])
    @rate_limit(max_requests=10, window_seconds=60)
    def google_login():
        body       = request.json or {}
        credential = body.get("credential", "")   # Google JWT id_token

        if not credential:
            return jsonify({"error": "Missing Google credential"}), 400

        info = None

        # Always verify with Google tokeninfo endpoint
        try:
            resp = requests.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": credential},
                timeout=8
            )
            verified = resp.json()
            if "error_description" not in verified and "error" not in verified:
                info = verified
            else:
                return jsonify({"error": "Invalid or expired Google token"}), 401
        except requests.exceptions.Timeout:
            return jsonify({"error": "Could not reach Google authentication servers (timeout). Please retry."}), 502
        except Exception:
            return jsonify({"error": "Google token verification service unavailable"}), 502

        # Audience check
        if GOOGLE_CLIENT_ID:
            aud = info.get("aud", "")
            aud_list = [a.strip() for a in aud.split(",")] if isinstance(aud, str) else [aud]
            if GOOGLE_CLIENT_ID not in aud_list:
                return jsonify({"error": "Token audience mismatch"}), 401

        gid     = info.get("sub", "")
        email   = info.get("email", "")
        name    = info.get("name") or (email.split("@")[0] if email else "Google User")
        picture = info.get("picture", "")

        if not gid:
            return jsonify({"error": "Could not extract user ID from Google token"}), 400

        if not info.get("email_verified") and info.get("email_verified") is not None:
            return jsonify({"error": "Google account email is not verified"}), 401

        try:
            _ensure_auth_tables()
            db   = get_db()
            user = _get_or_create_user_by_google(db, gid, email, name, picture)
            c = db.cursor()
            c.execute("UPDATE users SET avatar=%s WHERE id=%s", (picture, user["id"]))
            db.commit()
            db.close()
            user["avatar"] = picture
            token = create_jwt_token(user["id"], user.get("role", "patient"), user.get("email", ""))
            return jsonify({
                "message": "Google login successful",
                "token":   token,
                "user":    user
            })
        except Exception:
            return jsonify({"error": "Failed to log in with Google"}), 500

    def _send_email(to_email: str, subject: str, body_text: str) -> bool:
        smtp_host = os.getenv("SMTP_HOST", "").strip()
        if not smtp_host:
            return False
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        smtp_user = os.getenv("SMTP_USER", "").strip()
        smtp_pass = os.getenv("SMTP_PASSWORD", "").strip()
        smtp_from = os.getenv("SMTP_FROM", smtp_user or "no-reply@mediguard.local")
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = smtp_from
            msg["To"] = to_email
            msg.set_content(body_text)
            with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                server.starttls()
                if smtp_user and smtp_pass:
                    server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            return True
        except Exception:
            return False

    # ── 4. Forgot Password / Reset Password ───────────────────────
    @app.route("/api/auth/forgot-password", methods=["POST"])
    @rate_limit(max_requests=3, window_seconds=60)
    def forgot_password():
        body = request.json or {}
        email = (body.get("email") or "").strip().lower()
        if not email or "@" not in email:
            return jsonify({"error": "Enter a valid email address"}), 400

        code = _gen_otp(6)
        expires = datetime.datetime.utcnow() + datetime.timedelta(minutes=15)
        user_exists = False
        db = None
        try:
            db = get_db()
            c = db.cursor(dictionary=True)
            c.execute("SELECT id FROM users WHERE LOWER(email)=%s LIMIT 1", (email,))
            user_exists = c.fetchone() is not None
        except Exception:
            pass
        finally:
            if db:
                try:
                    db.close()
                except Exception:
                    pass

        if user_exists:
            _save_otp(f"reset:{email}", code, expires)
            sent = _send_email(
                email,
                "MediGuard Password Reset Code",
                f"Your MediGuard password reset code is: {code}\n\nThis code expires in 15 minutes.",
            )
            if not sent and os.getenv("FLASK_ENV", "").lower() != "production":
                print(f"[auth_routes] DEV password reset code for {email}: {code}")

        return jsonify({
            "message": "If an account exists for that email, a 6-digit password reset code has been sent."
        }), 200

    @app.route("/api/auth/reset-password", methods=["POST"])
    @rate_limit(max_requests=5, window_seconds=60)
    def reset_password():
        body = request.json or {}
        email = (body.get("email") or "").strip().lower()
        code = (body.get("code") or "").strip()
        new_password = body.get("new_password") or ""

        if not email or not code or not new_password:
            return jsonify({"error": "Email, reset code, and new password are required"}), 400

        strong, err_msg = validate_password_strength(new_password)
        if not strong:
            return jsonify({"error": err_msg}), 400

        ok, otp_err, status_code = _verify_and_consume_otp(f"reset:{email}", code)
        if not ok:
            return jsonify({"error": otp_err}), status_code

        db = None
        try:
            db = get_db()
            c = db.cursor()
            c.execute(
                "UPDATE users SET password=%s WHERE LOWER(email)=%s",
                (hash_password(new_password), email),
            )
            db.commit()
            if c.rowcount == 0:
                return jsonify({"error": "Account not found"}), 404
            return jsonify({"message": "Password reset successfully. You can now log in."}), 200
        except Exception:
            return jsonify({"error": "Failed to reset password"}), 500
        finally:
            if db:
                try:
                    db.close()
                except Exception:
                    pass

    # ── 5. Email Verification ─────────────────────────────────────
    @app.route("/api/auth/send-verification", methods=["POST"])
    @rate_limit(max_requests=3, window_seconds=60)
    def send_email_verification():
        body = request.json or {}
        current = get_current_user(request)
        email = (body.get("email") or (current.get("email") if current else "") or "").strip().lower()
        if not email or "@" not in email:
            return jsonify({"error": "Valid email address is required"}), 400

        code = _gen_otp(6)
        expires = datetime.datetime.utcnow() + datetime.timedelta(minutes=30)
        _save_otp(f"verify:{email}", code, expires)
        sent = _send_email(
            email,
            "Verify your MediGuard Email",
            f"Your MediGuard email verification code is: {code}\n\nThis code expires in 30 minutes.",
        )
        if not sent and os.getenv("FLASK_ENV", "").lower() != "production":
            print(f"[auth_routes] DEV email verification code for {email}: {code}")

        return jsonify({"message": f"Verification code sent to {email}."}), 200

    @app.route("/api/auth/verify-email", methods=["POST"])
    @rate_limit(max_requests=5, window_seconds=60)
    def verify_email():
        body = request.json or {}
        current = get_current_user(request)
        email = (body.get("email") or (current.get("email") if current else "") or "").strip().lower()
        code = (body.get("code") or "").strip()

        if not email or not code:
            return jsonify({"error": "Email and verification code are required"}), 400

        ok, otp_err, status_code = _verify_and_consume_otp(f"verify:{email}", code)
        if not ok:
            return jsonify({"error": otp_err}), status_code

        db = None
        try:
            db = get_db()
            c = db.cursor()
            c.execute("UPDATE users SET email_verified=1 WHERE LOWER(email)=%s", (email,))
            db.commit()
            return jsonify({"message": "Email verified successfully", "email_verified": True}), 200
        except Exception:
            return jsonify({"error": "Failed to verify email"}), 500
        finally:
            if db:
                try:
                    db.close()
                except Exception:
                    pass
