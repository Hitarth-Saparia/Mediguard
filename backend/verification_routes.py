"""
verification_routes.py - Doctor & Pharmacy License Verification Workflow (Day 6)
"""

import datetime
from flask import request, jsonify
from config import get_db
from auth_utils import require_roles


ALLOWED_STATUSES = {"pending", "verified", "rejected"}


def _ensure_verification_table(db):
    c = db.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS verification_requests (
            id                INT AUTO_INCREMENT PRIMARY KEY,
            user_id           INT NOT NULL,
            role              VARCHAR(30) NOT NULL,
            license_number    VARCHAR(100) NOT NULL,
            organization_name VARCHAR(200) DEFAULT '',
            document_url      VARCHAR(500) DEFAULT '',
            status            VARCHAR(20) NOT NULL DEFAULT 'pending',
            admin_notes       TEXT DEFAULT NULL,
            reviewed_by       INT DEFAULT NULL,
            reviewed_at       DATETIME DEFAULT NULL,
            created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at        DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            UNIQUE KEY uq_verification_user (user_id),
            INDEX idx_verification_status (status)
        )
    """)
    db.commit()


def _serialize(row: dict | None) -> dict | None:
    if not row:
        return None
    out = {}
    for k, v in row.items():
        if isinstance(v, (datetime.datetime, datetime.date)):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


def register_verification_routes(app):
    @app.route("/api/verification/submit", methods=["POST"])
    @require_roles("doctor", "pharmacist")
    def submit_verification():
        body = request.json or {}
        license_number = (body.get("license_number") or "").strip()
        organization_name = (body.get("organization_name") or "").strip()
        document_url = (body.get("document_url") or "").strip()

        if len(license_number) < 4:
            return jsonify({"error": "Please provide a valid license/registration number (at least 4 characters)."}), 400
        if document_url and not document_url.startswith(("http://", "https://")):
            return jsonify({"error": "Document URL must start with http:// or https://"}), 400

        user = request.current_user
        db = None
        try:
            db = get_db()
            _ensure_verification_table(db)
            c = db.cursor(dictionary=True)
            c.execute(
                """INSERT INTO verification_requests
                   (user_id, role, license_number, organization_name, document_url, status, admin_notes, reviewed_by, reviewed_at)
                   VALUES (%s, %s, %s, %s, %s, 'pending', NULL, NULL, NULL)
                   ON DUPLICATE KEY UPDATE
                     role = VALUES(role),
                     license_number = VALUES(license_number),
                     organization_name = VALUES(organization_name),
                     document_url = VALUES(document_url),
                     status = 'pending',
                     admin_notes = NULL,
                     reviewed_by = NULL,
                     reviewed_at = NULL""",
                (user["id"], user["role"], license_number, organization_name, document_url),
            )
            db.commit()
            c.execute("SELECT * FROM verification_requests WHERE user_id=%s", (user["id"],))
            return jsonify({
                "message": "Verification request submitted and pending admin review.",
                "verification": _serialize(c.fetchone()),
            }), 201
        except Exception:
            return jsonify({"error": "Failed to submit verification request"}), 500
        finally:
            if db:
                db.close()

    @app.route("/api/verification/me", methods=["GET"])
    @require_roles("doctor", "pharmacist")
    def my_verification_status():
        user = request.current_user
        db = None
        try:
            db = get_db()
            _ensure_verification_table(db)
            c = db.cursor(dictionary=True)
            c.execute("SELECT * FROM verification_requests WHERE user_id=%s", (user["id"],))
            row = c.fetchone()
            if not row:
                return jsonify({"status": "unsubmitted", "verified": False, "verification": None}), 200
            return jsonify({
                "status": row["status"],
                "verified": row["status"] == "verified",
                "verification": _serialize(row),
            }), 200
        except Exception:
            return jsonify({"error": "Failed to load verification status"}), 500
        finally:
            if db:
                db.close()

    @app.route("/api/verification/badge/<int:user_id>", methods=["GET"])
    def public_verification_badge(user_id):
        db = None
        try:
            db = get_db()
            _ensure_verification_table(db)
            c = db.cursor(dictionary=True)
            c.execute(
                "SELECT status, role, organization_name, reviewed_at FROM verification_requests WHERE user_id=%s LIMIT 1",
                (user_id,),
            )
            row = c.fetchone()
            if not row:
                return jsonify({"user_id": user_id, "verified": False, "status": "unsubmitted"}), 200
            return jsonify({
                "user_id": user_id,
                "verified": row["status"] == "verified",
                "status": row["status"],
                "role": row["role"],
                "organization_name": row["organization_name"],
                "reviewed_at": row["reviewed_at"].isoformat() if row.get("reviewed_at") else None,
            }), 200
        except Exception:
            return jsonify({"error": "Failed to fetch verification badge"}), 500
        finally:
            if db:
                db.close()

    @app.route("/api/admin/verifications", methods=["GET"])
    @require_roles("admin")
    def admin_list_verifications():
        status_filter = (request.args.get("status") or "").strip().lower()
        db = None
        try:
            db = get_db()
            _ensure_verification_table(db)
            c = db.cursor(dictionary=True)
            if status_filter in ALLOWED_STATUSES:
                c.execute(
                    """SELECT vr.*, u.name AS user_name, u.email AS user_email
                       FROM verification_requests vr
                       LEFT JOIN users u ON u.id = vr.user_id
                       WHERE vr.status=%s
                       ORDER BY vr.updated_at DESC""",
                    (status_filter,),
                )
            else:
                c.execute(
                    """SELECT vr.*, u.name AS user_name, u.email AS user_email
                       FROM verification_requests vr
                       LEFT JOIN users u ON u.id = vr.user_id
                       ORDER BY FIELD(vr.status, 'pending', 'rejected', 'verified'), vr.updated_at DESC"""
                )
            rows = [_serialize(r) for r in c.fetchall()]
            return jsonify({"verifications": rows, "count": len(rows)}), 200
        except Exception:
            return jsonify({"error": "Failed to list verification requests"}), 500
        finally:
            if db:
                db.close()

    @app.route("/api/admin/verifications/<int:vid>", methods=["PATCH"])
    @require_roles("admin")
    def admin_review_verification(vid):
        body = request.json or {}
        new_status = (body.get("status") or "").strip().lower()
        admin_notes = (body.get("admin_notes") or "").strip()

        if new_status not in {"verified", "rejected"}:
            return jsonify({"error": "Status must be 'verified' or 'rejected'"}), 400

        db = None
        try:
            db = get_db()
            _ensure_verification_table(db)
            c = db.cursor(dictionary=True)
            c.execute(
                """UPDATE verification_requests
                   SET status=%s, admin_notes=%s, reviewed_by=%s, reviewed_at=UTC_TIMESTAMP()
                   WHERE id=%s""",
                (new_status, admin_notes or None, request.current_user["id"], vid),
            )
            db.commit()
            if c.rowcount == 0:
                return jsonify({"error": "Verification request not found"}), 404
            c.execute("SELECT * FROM verification_requests WHERE id=%s", (vid,))
            return jsonify({
                "message": f"Verification marked as {new_status}.",
                "verification": _serialize(c.fetchone()),
            }), 200
        except Exception:
            return jsonify({"error": "Failed to update verification request"}), 500
        finally:
            if db:
                db.close()
