#!/usr/bin/env python3
"""
Seed realistic, synthetic sample data for MediGuard AI (no real personal data).
Idempotent: safe to run multiple times without creating duplicate demo records.
"""

import datetime
from config import get_db
from auth_utils import hash_password
from app import ensure_tables, ensure_owner_id_column


DEMO_USERS = [
    ("Aarav Mehta (Demo Patient)", "patient@mediguard.demo", "Demo@1234", "patient", None, "+919000010001"),
    ("Dr. Ananya Rao", "doctor@mediguard.demo", "Demo@1234", "doctor", "Cardiology", "+919000010002"),
    ("Rohan Kulkarni (Demo Pharmacist)", "pharmacist@mediguard.demo", "Demo@1234", "pharmacist", None, "+919000010003"),
    ("Admin Demo", "admin@mediguard.demo", "Demo@1234", "admin", None, "+919000010004"),
]

DEMO_DOCTORS = [
    ("Dr. Ananya Rao", "Cardiology", "MD, DM Cardiology", 11, "+919000010002", "doctor@mediguard.demo", "AR", "#2563eb", "available", 4.9, 500.00),
    ("Dr. Vikram Nair", "General Medicine", "MBBS, MD", 8, "+919000010005", "vikram.nair@mediguard.demo", "VN", "#059669", "available", 4.7, 350.00),
    ("Dr. Meera Joshi", "Pediatrics", "MBBS, DCH", 9, "+919000010006", "meera.joshi@mediguard.demo", "MJ", "#7c3aed", "available", 4.8, 400.00),
    ("Dr. Kabir Sen", "Neurology", "MD, DM Neurology", 14, "+919000010007", "kabir.sen@mediguard.demo", "KS", "#dc2626", "busy", 4.9, 650.00),
]

DEMO_PATIENTS = [
    ("Aarav Mehta", 45, "Male", "+919000010001", "O+", "Pune", "Penicillin", "Amlodipine 5mg"),
    ("Priya Nair", 32, "Female", "+919000020002", "A+", "Kochi", "Sulfa drugs", "Salbutamol Inhaler"),
    ("Siddharth Verma", 58, "Male", "+919000020003", "B+", "Jaipur", "None known", "Metformin 500mg, Warfarin 2mg"),
    ("Kavita Deshmukh", 29, "Female", "+919000020004", "AB+", "Nagpur", "Ibuprofen", "Sumatriptan 50mg PRN"),
    ("Devansh Patel", 64, "Male", "+919000020005", "O-", "Surat", "Aspirin sensitivity", "Atorvastatin 20mg, Clopidogrel 75mg"),
]

DEMO_INTERACTIONS = [
    ("Aspirin", "Warfarin", "Significantly increased risk of severe bleeding and hemorrhage", "critical"),
    ("Ibuprofen", "Aspirin", "Increased risk of gastrointestinal bleeding, ulcers, and reduced cardioprotective effect", "high"),
    ("Paracetamol", "Alcohol", "Increased risk of acute hepatotoxicity (liver damage)", "moderate"),
    ("Digoxin", "Amiodarone", "Elevated serum digoxin concentration leading to toxicity", "high"),
    ("Amlodipine", "Simvastatin", "Increased risk of myopathy and muscle pain", "moderate"),
]

DEMO_INVENTORY = [
    ("Paracetamol 500mg", "Analgesic", "Tablet", "500mg", "MediLab Demo", 120, 20),
    ("Amoxicillin 500mg", "Antibiotic", "Capsule", "500mg", "BioCare Demo", 45, 15),
    ("Metformin 500mg", "Antidiabetic", "Tablet", "500mg", "GlucoHealth Demo", 8, 15),       # Low stock
    ("Warfarin 2mg", "Anticoagulant", "Tablet", "2mg", "CardioPharma Demo", 4, 10),         # Low stock
    ("Atorvastatin 20mg", "Statin", "Tablet", "20mg", "CardioPharma Demo", 0, 10),          # Out of stock
    ("Aspirin 75mg", "Antiplatelet", "Tablet", "75mg", "MediLab Demo", 65, 20),
    ("Omeprazole 20mg", "Antacid / PPI", "Capsule", "20mg", "GastroCare Demo", 6, 12),      # Low stock
    ("Azithromycin 500mg", "Antibiotic", "Tablet", "500mg", "BioCare Demo", 38, 10),
]


def seed():
    db = get_db()
    try:
        ensure_tables(db)
        ensure_owner_id_column(db)
        c = db.cursor(dictionary=True)

        # 1. Users
        user_ids = {}
        for name, email, pwd, role, specialty, phone in DEMO_USERS:
            c.execute("SELECT id FROM users WHERE email=%s", (email,))
            row = c.fetchone()
            if row:
                user_ids[email] = row["id"]
            else:
                c.execute(
                    "INSERT INTO users (name, email, password, role, specialty, phone) VALUES (%s,%s,%s,%s,%s,%s)",
                    (name, email, hash_password(pwd), role, specialty, phone),
                )
                user_ids[email] = c.lastrowid
        db.commit()

        patient_uid = user_ids["patient@mediguard.demo"]
        doctor_uid = user_ids["doctor@mediguard.demo"]
        pharmacist_uid = user_ids["pharmacist@mediguard.demo"]

        # 2. Doctors
        for doc in DEMO_DOCTORS:
            c.execute("SELECT id FROM doctors WHERE email=%s", (doc[5],))
            if not c.fetchone():
                uid = doctor_uid if doc[5] == "doctor@mediguard.demo" else None
                c.execute(
                    """INSERT INTO doctors
                       (name, specialty, qualification, experience_yrs, phone, email,
                        avatar_initials, avatar_color, status, rating, consult_fee, user_id)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (*doc, uid),
                )
        db.commit()

        # 3. Patients (Digital Health Records)
        patient_ids = []
        for name, age, gender, phone, blood_group, village, allergies, meds in DEMO_PATIENTS:
            c.execute("SELECT id FROM patients WHERE name=%s AND phone=%s", (name, phone))
            row = c.fetchone()
            if row:
                patient_ids.append(row["id"])
            else:
                c.execute(
                    """INSERT INTO patients
                       (name, age, gender, phone, blood_group, village, known_allergies, current_medications)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (name, age, gender, phone, blood_group, village, allergies, meds),
                )
                patient_ids.append(c.lastrowid)
        db.commit()

        # 4. Sample Prescriptions
        if patient_ids:
            c.execute("SELECT COUNT(*) AS cnt FROM prescriptions WHERE patient_id=%s", (patient_ids[0],))
            if c.fetchone()["cnt"] == 0:
                c.execute(
                    """INSERT INTO prescriptions
                       (patient_id, medicine_name, dosage, duration, doctor_name, notes, safety_status)
                       VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                    (patient_ids[0], "Amlodipine", "5mg once daily", "30 days", "Dr. Ananya Rao", "Monitor BP weekly", "safe"),
                )
                c.execute(
                    """INSERT INTO prescriptions
                       (patient_id, medicine_name, dosage, duration, doctor_name, notes, safety_status)
                       VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                    (patient_ids[2], "Metformin", "500mg twice daily", "30 days", "Dr. Vikram Nair", "Take after meals", "safe"),
                )
                db.commit()

        # 5. Drug Interactions
        for da, db_drug, eff, sev in DEMO_INTERACTIONS:
            c.execute(
                """SELECT id FROM drug_interactions
                   WHERE (LOWER(drug_a)=%s AND LOWER(drug_b)=%s)
                      OR (LOWER(drug_a)=%s AND LOWER(drug_b)=%s) LIMIT 1""",
                (da.lower(), db_drug.lower(), db_drug.lower(), da.lower()),
            )
            if not c.fetchone():
                c.execute(
                    "INSERT INTO drug_interactions (drug_a, drug_b, effect, severity) VALUES (%s,%s,%s,%s)",
                    (da, db_drug, eff, sev),
                )
        db.commit()

        # 6. Pharmacy & Pharmacist Inventory
        c.execute("SELECT id FROM pharmacies WHERE owner_id=%s LIMIT 1", (pharmacist_uid,))
        pharm_row = c.fetchone()
        if not pharm_row:
            c.execute(
                """INSERT INTO pharmacies (name, address, area, city, phone, latitude, longitude, is_24hr, owner_id)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                ("MediGuard Demo Pharmacy", "100 Health Tech Park", "Tech District", "Demo City", "+919000010003", 18.5204, 73.8567, True, pharmacist_uid),
            )
            db.commit()
            pharm_id = c.lastrowid
        else:
            pharm_id = pharm_row["id"]

        for name, cat, form, strength, mfg, qty, min_lvl in DEMO_INVENTORY:
            c.execute("SELECT id FROM medicines WHERE name=%s AND owner_id=%s LIMIT 1", (name, pharmacist_uid))
            if not c.fetchone():
                c.execute(
                    """INSERT INTO medicines
                       (name, category, dosage_form, strength, manufacturer, quantity, min_stock_level, owner_id)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (name, cat, form, strength, mfg, qty, min_lvl, pharmacist_uid),
                )
            # Also sync into pharmacy_inventory for live-inventory routes
            c.execute("SELECT id FROM pharmacy_inventory WHERE pharmacy_id=%s AND medicine_name=%s LIMIT 1", (pharm_id, name))
            if not c.fetchone():
                c.execute(
                    """INSERT INTO pharmacy_inventory
                       (pharmacy_id, medicine_name, generic_name, quantity, unit_price, is_available, threshold_limit)
                       VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                    (pharm_id, name, cat, qty, 50.0, qty > 0, min_lvl),
                )
        db.commit()

        # 7. Sample Teleconsultation Appointment (Demo Mode)
        c.execute("SELECT id FROM appointments WHERE patient_user_id=%s LIMIT 1", (patient_uid,))
        if not c.fetchone():
            sched = (datetime.datetime.now() + datetime.timedelta(days=1)).replace(hour=10, minute=30, second=0, microsecond=0)
            c.execute(
                """INSERT INTO appointments
                   (patient_user_id, patient_name, age, gender, specialty, preferred_date, time_slot,
                    scheduled_at, symptoms, mode, status, zoom_meeting_id, zoom_join_url, zoom_start_url,
                    zoom_password, link_status)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    patient_uid,
                    "Aarav Mehta",
                    45,
                    "Male",
                    "Cardiology",
                    sched.strftime("%Y-%m-%d"),
                    "10:30 AM",
                    sched,
                    "Follow-up blood pressure check",
                    "video",
                    "confirmed",
                    "demo-884120934",
                    "https://zoom.us/j/demo-884120934?pwd=mediguard-demo",
                    "https://zoom.us/s/demo-884120934?pwd=mediguard-demo",
                    "mediguard-demo",
                    "demo",
                ),
            )
            db.commit()

        print("✅ Seed data loaded successfully (synthetic demo records).")
        print("Demo logins (password: Demo@1234):")
        for _, email, _, role, _, _ in DEMO_USERS:
            print(f"  - {role:10s}: {email}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
