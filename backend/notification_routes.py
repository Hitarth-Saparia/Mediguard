"""
notification_routes.py - Transactional Email & SMS Notification API Routes (Day 9)
"""

import datetime
from flask import request, jsonify
from config import get_db
from auth_utils import require_roles
from services.notification_service import (
    send_email_notification,
    send_sms_notification,
    send_appointment_confirmation,
)


def _serialize(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        if isinstance(v, (datetime.datetime, datetime.date)):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


def register_notification_routes(app):
    @app.route("/api/notifications/send-appointment-confirmation", methods=["POST"])
    @require_roles("patient", "doctor", "admin")
    def api_send_appointment_confirmation():
        body = request.json or {}
        email = (body.get("email") or request.current_user.get("email") or "").strip()
        phone = (body.get("phone") or request.current_user.get("phone") or "").strip()
        if not email and not phone:
            return jsonify({"error": "Provide at least an email or phone number"}), 400

        results = send_appointment_confirmation(
            patient_name=(body.get("patient_name") or request.current_user.get("name") or "Patient"),
            email=email,
            phone=phone,
            doctor_name=(body.get("doctor_name") or "Doctor"),
            scheduled_at=(body.get("scheduled_at") or ""),
            join_url=(body.get("join_url") or ""),
            user_id=request.current_user["id"],
        )
        return jsonify({"message": "Confirmation processed", "results": results}), 200

    @app.route("/api/notifications/test", methods=["POST"])
    @require_roles("admin")
    def api_test_notification():
        body = request.json or {}
        channel = (body.get("channel") or "email").strip().lower()
        recipient = (body.get("recipient") or "").strip()
        message = (body.get("message") or "This is a test notification from MediGuard AI.").strip()

        if channel == "email":
            result = send_email_notification(
                recipient,
                "MediGuard AI — Test Notification",
                message,
                template="admin_test",
                user_id=request.current_user["id"],
            )
        elif channel == "sms":
            result = send_sms_notification(
                recipient,
                message,
                template="admin_test",
                user_id=request.current_user["id"],
            )
        else:
            return jsonify({"error": "Channel must be 'email' or 'sms'"}), 400

        status_code = 200 if result.get("status") in {"sent", "logged"} else 400
        return jsonify({"result": result}), status_code

    @app.route("/api/notifications/logs", methods=["GET"])
    @require_roles("admin")
    def api_notification_logs():
        channel = (request.args.get("channel") or "").strip().lower()
        db = None
        try:
            db = get_db()
            c = db.cursor(dictionary=True)
            if channel in {"email", "sms"}:
                c.execute(
                    "SELECT * FROM notification_logs WHERE channel=%s ORDER BY created_at DESC LIMIT 100",
                    (channel,),
                )
            else:
                c.execute("SELECT * FROM notification_logs ORDER BY created_at DESC LIMIT 100")
            return jsonify({"logs": [_serialize(r) for r in c.fetchall()]}), 200
        except Exception:
            return jsonify({"error": "Failed to fetch notification logs"}), 500
        finally:
            if db:
                db.close()
