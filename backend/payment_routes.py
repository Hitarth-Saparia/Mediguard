"""
payment_routes.py - Razorpay Payment Integration with Signature & Webhook Verification (Day 8)
Falls back to a clearly labelled Demo Mode when RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET are not set.
"""

import datetime
import hashlib
import hmac
import os
import secrets
import requests
from flask import request, jsonify
from config import get_db
from auth_utils import require_roles


RAZORPAY_API_BASE = "https://api.razorpay.com/v1"


def _razorpay_keys() -> tuple[str, str]:
    key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    return key_id, key_secret


def _is_live_configured() -> bool:
    key_id, key_secret = _razorpay_keys()
    return bool(key_id and key_secret and not key_id.startswith("your_"))


def _ensure_payments_table(db):
    c = db.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id                INT AUTO_INCREMENT PRIMARY KEY,
            user_id           INT NOT NULL,
            appointment_id    INT DEFAULT NULL,
            emergency_case_id VARCHAR(64) DEFAULT NULL,
            purpose           VARCHAR(100) NOT NULL DEFAULT 'teleconsultation',
            amount_paise      INT NOT NULL,
            currency          VARCHAR(10) NOT NULL DEFAULT 'INR',
            provider          VARCHAR(30) NOT NULL DEFAULT 'razorpay',
            order_id          VARCHAR(120) NOT NULL,
            payment_id        VARCHAR(120) DEFAULT NULL,
            signature         VARCHAR(255) DEFAULT NULL,
            status            VARCHAR(30) NOT NULL DEFAULT 'created',
            demo_mode         TINYINT(1) NOT NULL DEFAULT 0,
            created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at        DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY uq_payments_order (order_id),
            INDEX idx_payments_user (user_id),
            INDEX idx_payments_status (status)
        )
    """)
    db.commit()


def verify_razorpay_signature(order_id: str, payment_id: str, signature: str, secret: str) -> bool:
    if not (order_id and payment_id and signature and secret):
        return False
    payload = f"{order_id}|{payment_id}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_webhook_signature(raw_body: bytes, signature: str, webhook_secret: str) -> bool:
    if not (raw_body and signature and webhook_secret):
        return False
    expected = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def _serialize(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        if isinstance(v, (datetime.datetime, datetime.date)):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


def register_payment_routes(app):
    @app.route("/api/payments/config", methods=["GET"])
    def payment_config():
        key_id, _ = _razorpay_keys()
        live = _is_live_configured()
        return jsonify({
            "provider": "razorpay",
            "currency": "INR",
            "demo_mode": not live,
            "key_id": key_id if live else "rzp_demo_placeholder",
        }), 200

    @app.route("/api/payments/create-order", methods=["POST"])
    @require_roles("patient", "doctor", "pharmacist", "admin")
    def create_payment_order():
        body = request.json or {}
        try:
            amount = float(body.get("amount", 0))
        except (TypeError, ValueError):
            return jsonify({"error": "Amount must be a valid number"}), 400

        if amount <= 0 or amount > 1000000:
            return jsonify({"error": "Amount must be between 1 and 1,000,000"}), 400

        currency = (body.get("currency") or "INR").strip().upper()
        purpose = (body.get("purpose") or "teleconsultation").strip()[:100]
        appointment_id = body.get("appointment_id")
        emergency_case_id = body.get("emergency_case_id")
        amount_paise = int(round(amount * 100))

        live = _is_live_configured()
        demo_mode = not live
        order_id = f"order_demo_{secrets.token_hex(8)}"

        if live:
            key_id, key_secret = _razorpay_keys()
            try:
                resp = requests.post(
                    f"{RAZORPAY_API_BASE}/orders",
                    auth=(key_id, key_secret),
                    json={
                        "amount": amount_paise,
                        "currency": currency,
                        "receipt": f"mg_{secrets.token_hex(6)}",
                        "notes": {"purpose": purpose, "user_id": str(request.current_user["id"])},
                    },
                    timeout=15,
                )
                data = resp.json()
                if not resp.ok or not data.get("id"):
                    return jsonify({"error": data.get("error", {}).get("description", "Failed to create Razorpay order")}), 502
                order_id = data["id"]
            except Exception:
                return jsonify({"error": "Payment gateway unreachable. Please try again."}), 502

        db = None
        try:
            db = get_db()
            _ensure_payments_table(db)
            c = db.cursor()
            c.execute(
                """INSERT INTO payments
                   (user_id, appointment_id, emergency_case_id, purpose, amount_paise, currency,
                    provider, order_id, status, demo_mode)
                   VALUES (%s, %s, %s, %s, %s, %s, 'razorpay', %s, 'created', %s)""",
                (
                    request.current_user["id"],
                    appointment_id,
                    emergency_case_id,
                    purpose,
                    amount_paise,
                    currency,
                    order_id,
                    1 if demo_mode else 0,
                ),
            )
            db.commit()
        except Exception:
            if not demo_mode:
                return jsonify({"error": "Failed to record payment order"}), 500
        finally:
            if db:
                db.close()

        key_id, _ = _razorpay_keys()
        return jsonify({
            "order_id": order_id,
            "amount_paise": amount_paise,
            "currency": currency,
            "purpose": purpose,
            "key_id": key_id if live else "rzp_demo_placeholder",
            "demo_mode": demo_mode,
            "message": "Demo payment order created" if demo_mode else "Razorpay order created",
        }), 201

    @app.route("/api/payments/verify", methods=["POST"])
    @require_roles("patient", "doctor", "pharmacist", "admin")
    def verify_payment():
        body = request.json or {}
        order_id = (body.get("order_id") or "").strip()
        payment_id = (body.get("payment_id") or "").strip()
        signature = (body.get("signature") or "").strip()

        if not order_id or not payment_id:
            return jsonify({"error": "order_id and payment_id are required"}), 400

        is_demo = order_id.startswith("order_demo_")
        if not is_demo:
            _, key_secret = _razorpay_keys()
            if not key_secret or not verify_razorpay_signature(order_id, payment_id, signature, key_secret):
                return jsonify({"error": "Invalid payment signature"}), 400

        db = None
        try:
            db = get_db()
            _ensure_payments_table(db)
            c = db.cursor(dictionary=True)
            c.execute("SELECT * FROM payments WHERE order_id=%s AND user_id=%s LIMIT 1", (order_id, request.current_user["id"]))
            payment = c.fetchone()
            if not payment:
                return jsonify({"error": "Payment order not found"}), 404

            c.execute(
                "UPDATE payments SET payment_id=%s, signature=%s, status='paid' WHERE id=%s",
                (payment_id, signature or "demo_signature", payment["id"]),
            )
            if payment.get("appointment_id"):
                try:
                    c.execute("UPDATE appointments SET fee_status='paid' WHERE id=%s", (payment["appointment_id"],))
                except Exception:
                    pass
            db.commit()
            return jsonify({
                "verified": True,
                "status": "paid",
                "order_id": order_id,
                "payment_id": payment_id,
                "demo_mode": bool(is_demo),
                "message": "Demo payment verified" if is_demo else "Payment verified successfully",
            }), 200
        except Exception:
            return jsonify({"error": "Failed to verify payment"}), 500
        finally:
            if db:
                db.close()

    @app.route("/api/payments/webhook", methods=["POST"])
    def razorpay_webhook():
        webhook_secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
        signature = request.headers.get("X-Razorpay-Signature", "").strip()
        raw_body = request.get_data()

        if not webhook_secret:
            return jsonify({"error": "Webhook secret is not configured"}), 503
        if not verify_webhook_signature(raw_body, signature, webhook_secret):
            return jsonify({"error": "Invalid webhook signature"}), 400

        payload = request.get_json(silent=True) or {}
        event = payload.get("event", "")
        entity = ((payload.get("payload") or {}).get("payment") or {}).get("entity") or {}
        order_id = entity.get("order_id")
        payment_id = entity.get("id")

        if event not in {"payment.captured", "payment.failed"} or not order_id:
            return jsonify({"status": "ignored", "event": event}), 200

        new_status = "paid" if event == "payment.captured" else "failed"
        db = None
        try:
            db = get_db()
            _ensure_payments_table(db)
            c = db.cursor(dictionary=True)
            c.execute("SELECT id, appointment_id FROM payments WHERE order_id=%s LIMIT 1", (order_id,))
            payment = c.fetchone()
            if payment:
                c.execute(
                    "UPDATE payments SET payment_id=COALESCE(%s, payment_id), status=%s WHERE id=%s",
                    (payment_id, new_status, payment["id"]),
                )
                if new_status == "paid" and payment.get("appointment_id"):
                    try:
                        c.execute("UPDATE appointments SET fee_status='paid' WHERE id=%s", (payment["appointment_id"],))
                    except Exception:
                        pass
                db.commit()
            return jsonify({"status": "processed", "event": event}), 200
        except Exception:
            return jsonify({"error": "Webhook processing failed"}), 500
        finally:
            if db:
                db.close()

    @app.route("/api/payments/my", methods=["GET"])
    @require_roles("patient", "doctor", "pharmacist", "admin")
    def my_payments():
        db = None
        try:
            db = get_db()
            _ensure_payments_table(db)
            c = db.cursor(dictionary=True)
            c.execute(
                "SELECT * FROM payments WHERE user_id=%s ORDER BY created_at DESC LIMIT 50",
                (request.current_user["id"],),
            )
            return jsonify({"payments": [_serialize(r) for r in c.fetchall()]}), 200
        except Exception:
            return jsonify({"error": "Failed to fetch payments"}), 500
        finally:
            if db:
                db.close()
