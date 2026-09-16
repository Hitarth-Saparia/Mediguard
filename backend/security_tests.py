#!/usr/bin/env python3
"""
MediGuard Security Test Suite
Tests authentication hardening, bcrypt migration, JWT validation & revocation,
RBAC enforcement, IDOR/BOLA protection, SQL injection resilience, rate limiting,
and HTTP security headers.
"""
import json
import time
import unittest
import jwt

from app import app
from auth_utils import (
    hash_password,
    verify_password,
    validate_password_strength,
    create_jwt_token,
    verify_jwt_token,
    revoke_token,
    is_token_revoked,
    verify_and_upgrade_password,
    JWT_SECRET,
    JWT_ALGORITHM,
)
from config import get_db

class MediGuardSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = app.test_client()
        app.testing = True

    # ═══════════════════════════════════════════════════════════
    # 1. PASSWORD SECURITY & BCRYPT
    # ═══════════════════════════════════════════════════════════
    def test_01_bcrypt_hashing(self):
        """Verify bcrypt generates secure salt and verifies correctly."""
        password = "SecurePassword@123!"
        hashed = hash_password(password)
        self.assertTrue(hashed.startswith("$2b$") or hashed.startswith("$2a$"), "Hash must be bcrypt")
        self.assertTrue(verify_password(password, hashed), "Valid password must verify")
        self.assertFalse(verify_password("WrongPassword@999", hashed), "Invalid password must fail")

    def test_02_password_strength_policy(self):
        """Verify password complexity requirements."""
        self.assertFalse(validate_password_strength("short")[0], "Short password must be rejected")
        self.assertFalse(validate_password_strength("nouppercase123!")[0], "Missing uppercase must be rejected")
        self.assertFalse(validate_password_strength("NOLOWERCASE123!")[0], "Missing lowercase must be rejected")
        self.assertFalse(validate_password_strength("NoDigitsHere!!")[0], "Missing digit must be rejected")
        self.assertFalse(validate_password_strength("NoSpecialChar123")[0], "Missing special char must be rejected")
        self.assertTrue(validate_password_strength("StrongPass@2026")[0], "Strong password must be accepted")

    def test_03_legacy_sha256_upgrade(self):
        """Verify legacy SHA-256 hashes are transparently upgraded to bcrypt on login."""
        import hashlib
        legacy_pwd = "LegacySecret@123"
        legacy_hash = hashlib.sha256(legacy_pwd.encode("utf-8")).hexdigest()
        
        # Test simulated verification with upgrade
        db = get_db()
        cursor = db.cursor(dictionary=True)
        test_email = f"legacy_test_{int(time.time())}@mediguard.local"
        cursor.execute(
            "INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, %s)",
            ("Legacy User", test_email, legacy_hash, "patient")
        )
        db.commit()
        user_id = cursor.lastrowid

        # Verify and upgrade
        upgraded = verify_and_upgrade_password(legacy_pwd, legacy_hash, user_id, db)
        self.assertTrue(upgraded, "Legacy password should match")

        # Check that hash in DB is now bcrypt
        cursor.execute("SELECT password FROM users WHERE id=%s", (user_id,))
        updated_row = cursor.fetchone()
        self.assertTrue(updated_row["password"].startswith("$2b$"), "Password hash in DB must be upgraded to bcrypt")

        # Cleanup
        cursor.execute("DELETE FROM users WHERE id=%s", (user_id,))
        db.commit()
        db.close()

    # ═══════════════════════════════════════════════════════════
    # 2. JWT SECURITY & TOKEN REVOCATION
    # ═══════════════════════════════════════════════════════════
    def test_04_jwt_signing_and_claims(self):
        """Verify JWT is cryptographically signed with claims and expiry."""
        token = create_jwt_token(user_id=42, role="doctor", email="doc@mediguard.local")
        claims = verify_jwt_token(token)
        self.assertIsNotNone(claims)
        self.assertEqual(str(claims.get("sub")), "42")
        self.assertEqual(claims.get("role"), "doctor")
        self.assertEqual(claims.get("email"), "doc@mediguard.local")
        self.assertIn("jti", claims)
        self.assertIn("exp", claims)

    def test_05_jwt_tampering_rejected(self):
        """Verify tampered JWT signature or payload is strictly rejected."""
        token = create_jwt_token(user_id=1, role="patient", email="patient@mediguard.local")
        parts = token.split(".")
        # Tamper payload
        tampered = f"{parts[0]}.eyJyZXF1ZXN0ZWQiOiAiYWRtaW4ifQ.{parts[2]}"
        self.assertIsNone(verify_jwt_token(tampered), "Tampered JWT must be rejected")

    def test_06_jwt_revocation_on_logout(self):
        """Verify token revocation blacklist rejects logged out tokens."""
        token = create_jwt_token(user_id=10, role="pharmacist", email="pharma@mediguard.local")
        self.assertIsNotNone(verify_jwt_token(token))
        
        # Revoke token
        revoke_token(token)
        self.assertTrue(is_token_revoked(token))
        self.assertIsNone(verify_jwt_token(token), "Revoked token must be rejected upon verification")

    # ═══════════════════════════════════════════════════════════
    # 3. HTTP SECURITY HEADERS & CORS
    # ═══════════════════════════════════════════════════════════
    def test_07_http_security_headers(self):
        """Verify essential security headers are injected into every response."""
        res = self.client.get("/api/health")
        headers = res.headers
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(headers.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertEqual(headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")
        self.assertIn("default-src 'self'", headers.get("Content-Security-Policy", ""))

    # ═══════════════════════════════════════════════════════════
    # 4. RBAC & IDOR / BOLA CONTROLS
    # ═══════════════════════════════════════════════════════════
    def test_08_self_assigned_admin_registration_blocked(self):
        """Verify registration prevents users from assigning themselves admin privileges."""
        res = self.client.post("/api/auth/register", json={
            "name": "Attacker",
            "email": f"attacker_{int(time.time())}@evil.local",
            "password": "StrongPassword@123!",
            "role": "admin"
        })
        self.assertEqual(res.status_code, 403, "Self-assigned admin registration must be forbidden")

    def test_09_unauthenticated_protected_endpoint(self):
        """Verify endpoints reject requests without a valid Bearer token."""
        res = self.client.get("/api/patients")
        self.assertEqual(res.status_code, 401, "Missing auth token must yield 401")

    def test_10_patient_rbac_restriction(self):
        """Verify patients cannot export all patient data (RBAC check)."""
        patient_token = create_jwt_token(user_id=999, role="patient", email="pat@mediguard.local")
        res = self.client.get(
            "/api/patients/export",
            headers={"Authorization": f"Bearer {patient_token}"}
        )
        self.assertEqual(res.status_code, 403, "Patients must be forbidden from exporting patient directory")

    def test_11_patient_idor_protection(self):
        """Verify patient cannot access another patient's medical records (IDOR check)."""
        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT id, name, phone FROM patients LIMIT 1")
        existing_patient = cursor.fetchone()
        db.close()

        if existing_patient:
            pid = existing_patient["id"]
            # Generate token for a DIFFERENT patient with no matching phone or name
            attacker_token = create_jwt_token(user_id=888, role="patient", email="unrelated@mediguard.local")
            res = self.client.get(
                f"/api/patients/{pid}",
                headers={"Authorization": f"Bearer {attacker_token}"}
            )
            self.assertEqual(res.status_code, 403, "Patient accessing another patient's ID must be blocked with 403")

    def test_12_doctor_task_idor_protection(self):
        """Verify doctor cannot update or delete tasks belonging to another doctor."""
        doctor_token = create_jwt_token(user_id=777, role="doctor", email="doc_a@mediguard.local")
        # Attempt to delete task 999999 (or non-owned task)
        res = self.client.delete(
            "/api/doctors/tasks/999999",
            headers={"Authorization": f"Bearer {doctor_token}"}
        )
        self.assertIn(res.status_code, [403, 404], "Non-owned doctor task modification must return 403/404")

    # ═══════════════════════════════════════════════════════════
    # 5. INPUT VALIDATION & INJECTION RESILIENCE
    # ═══════════════════════════════════════════════════════════
    def test_13_sql_injection_resilience(self):
        """Verify search inputs handle SQL injection payloads safely without syntax errors."""
        doc_token = create_jwt_token(user_id=1, role="doctor", email="doctor@mediguard.local")
        sqli_payload = "' OR '1'='1' --"
        res = self.client.get(
            f"/api/patients?search={sqli_payload}",
            headers={"Authorization": f"Bearer {doc_token}"}
        )
        self.assertIn(res.status_code, [200, 404], "Parameterized query should handle SQL injection safely without 500 syntax error")
        data = res.get_json()
        self.assertNotIn("error", data if isinstance(data, dict) else {})

    def test_14_negative_inventory_validation(self):
        """Verify negative stock update is rejected with 400."""
        pharma_token = create_jwt_token(user_id=5, role="pharmacist", email="pharma@mediguard.local")
        res = self.client.post(
            "/api/live-inventory/update-stock",
            headers={"Authorization": f"Bearer {pharma_token}"},
            json={"pharmacy_id": 1, "medicine_id": 1, "quantity": -50}
        )
        self.assertEqual(res.status_code, 400, "Negative inventory update must be rejected")

    # ═══════════════════════════════════════════════════════════
    # 6. RATE LIMITING
    # ═══════════════════════════════════════════════════════════
    def test_15_auth_rate_limiting(self):
        """Verify repeated login attempts trigger 429 Too Many Requests."""
        status_codes = []
        for _ in range(12):
            res = self.client.post("/api/auth/login", json={
                "email": "nonexistent@mediguard.local",
                "password": "WrongPassword@123"
            })
            status_codes.append(res.status_code)
        
        self.assertIn(429, status_codes, "Rate limiter must trigger HTTP 429 after exceeding limit")


if __name__ == "__main__":
    unittest.main(verbosity=2)
