"""
notification_service.py - Transactional Email (SMTP) & SMS (MSG91) Service (Day 9)
Gracefully logs notifications when provider credentials are not configured.
"""

import logging
import os
import smtplib
from email.message import EmailMessage
import requests
from config import get_db

logger = logging.getLogger(__name__)


def _log_notification(channel: str, recipient: str, subject: str, message: str,
                      template: str, status: str, error_message: str = "", user_id: int | None = None):
    db = None
    try:
        db = get_db()
        c = db.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS notification_logs (
                id            INT AUTO_INCREMENT PRIMARY KEY,
                user_id       INT DEFAULT NULL,
                channel       VARCHAR(20) NOT NULL,
                recipient     VARCHAR(255) NOT NULL,
                subject       VARCHAR(255) DEFAULT '',
                message       TEXT NOT NULL,
                template      VARCHAR(100) DEFAULT 'generic',
                status        VARCHAR(20) NOT NULL DEFAULT 'logged',
                error_message TEXT DEFAULT NULL,
                created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        c.execute(
            """INSERT INTO notification_logs
               (user_id, channel, recipient, subject, message, template, status, error_message)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (user_id, channel, recipient, subject[:255], message, template[:100], status, error_message or None),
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


def send_email_notification(to_email: str, subject: str, body: str,
                            template: str = "generic", user_id: int | None = None) -> dict:
    to_email = (to_email or "").strip()
    if not to_email or "@" not in to_email:
        return {"channel": "email", "status": "failed", "error": "Invalid email address"}

    smtp_host = os.getenv("SMTP_HOST", "").strip()
    if not smtp_host:
        logger.info("[notification:email:logged] to=%s subject=%s", to_email, subject)
        _log_notification("email", to_email, subject, body, template, "logged", user_id=user_id)
        return {"channel": "email", "status": "logged", "recipient": to_email}

    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASSWORD", "").strip()
    smtp_from = os.getenv("SMTP_FROM", smtp_user or "no-reply@mediguard.local")

    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = smtp_from
        msg["To"] = to_email
        msg.set_content(body)
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            if smtp_user and smtp_pass:
                server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        _log_notification("email", to_email, subject, body, template, "sent", user_id=user_id)
        return {"channel": "email", "status": "sent", "recipient": to_email}
    except Exception as exc:
        err = str(exc)
        logger.warning("[notification:email:failed] to=%s err=%s", to_email, err)
        _log_notification("email", to_email, subject, body, template, "failed", error_message=err, user_id=user_id)
        return {"channel": "email", "status": "failed", "recipient": to_email, "error": err}


def send_sms_notification(phone: str, message: str,
                          template: str = "generic", user_id: int | None = None) -> dict:
    phone = (phone or "").strip()
    if len(phone) < 6:
        return {"channel": "sms", "status": "failed", "error": "Invalid phone number"}

    authkey = os.getenv("MSG91_AUTHKEY", "").strip()
    template_id = os.getenv("MSG91_TEMPLATE_ID", "").strip()
    if not authkey or authkey.startswith("your_"):
        logger.info("[notification:sms:logged] to=%s msg=%s", phone, message[:80])
        _log_notification("sms", phone, "", message, template, "logged", user_id=user_id)
        return {"channel": "sms", "status": "logged", "recipient": phone}

    try:
        resp = requests.post(
            "https://api.msg91.com/api/v5/flow/",
            headers={"authkey": authkey, "content-type": "application/json"},
            json={
                "template_id": template_id,
                "recipients": [{"mobiles": phone.lstrip("+"), "message": message}],
            },
            timeout=10,
        )
        if resp.ok:
            _log_notification("sms", phone, "", message, template, "sent", user_id=user_id)
            return {"channel": "sms", "status": "sent", "recipient": phone}
        err = f"MSG91 HTTP {resp.status_code}"
        _log_notification("sms", phone, "", message, template, "failed", error_message=err, user_id=user_id)
        return {"channel": "sms", "status": "failed", "recipient": phone, "error": err}
    except Exception as exc:
        err = str(exc)
        _log_notification("sms", phone, "", message, template, "failed", error_message=err, user_id=user_id)
        return {"channel": "sms", "status": "failed", "recipient": phone, "error": err}


def send_appointment_confirmation(patient_name: str, email: str = "", phone: str = "",
                                  doctor_name: str = "Doctor", scheduled_at: str = "",
                                  join_url: str = "", user_id: int | None = None) -> dict:
    subject = f"MediGuard Appointment Confirmed — {doctor_name}"
    body_lines = [
        f"Hi {patient_name or 'Patient'},",
        "",
        f"Your consultation with {doctor_name} is confirmed.",
    ]
    if scheduled_at:
        body_lines.append(f"Scheduled Time: {scheduled_at}")
    if join_url:
        body_lines.append(f"Join Link: {join_url}")
    body_lines.extend(["", "Please join 5 minutes early. — MediGuard AI"])
    body = "\n".join(body_lines)

    results = {}
    if email:
        results["email"] = send_email_notification(
            email, subject, body, template="appointment_confirmation", user_id=user_id
        )
    if phone:
        sms_text = f"MediGuard: Appt with {doctor_name} confirmed for {scheduled_at or 'upcoming slot'}."
        if join_url:
            sms_text += f" Join: {join_url}"
        results["sms"] = send_sms_notification(
            phone, sms_text, template="appointment_confirmation", user_id=user_id
        )
    return results
