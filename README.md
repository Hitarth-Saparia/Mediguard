# MediGuard AI — SDG 3 Healthcare & Medication Safety Platform

**MediGuard AI** is a full-stack healthcare management and medication safety platform built for **UN Sustainable Development Goal 3 (SDG 3: Good Health and Well-being)**. It brings AI-assisted drug interaction checking, Zoom teleconsultation (with automatic Demo Mode fallback), digital health records, pharmacy inventory tracking with low-stock alerts, and role-based clinical workflows into one accessible web application.

> **Important:** MediGuard is an educational/capstone software prototype, not a medical device or a substitute for professional medical advice. Always have a qualified clinician review clinical information and AI-generated output.

---

## SDG 3 Alignment (Good Health and Well-being)

- **Target 3.8 (Universal Health Coverage & Access to Safe Medicines):** Enables rural and urban patients to consult doctors remotely via teleconsultation and locate nearby pharmacies with live medicine availability.
- **Target 3.d (Health Risk Reduction & Early Warning):** Prevents adverse drug events (ADEs) through automated drug-drug interaction screening, duplicate therapy detection, and prescription safety alerts.

---

## Problem Statement

Medication errors, harmful drug-drug interactions, fragmented patient health records, and limited access to timely specialist consultations—especially in semi-urban and rural areas—cause preventable hospitalizations and treatment delays. Meanwhile, local pharmacies often lack real-time low-stock visibility for essential medicines.

## Project Objective

Build a unified, role-based healthcare web prototype that:
1. Screens medicine pairs and prescriptions for dangerous drug interactions before dispensing.
2. Connects patients and doctors through video teleconsultation with seamless booking and meeting links.
3. Digitizes patient health records, prescriptions, and downloadable PDF summaries.
4. Tracks pharmacy medicine stock with automated low-stock and out-of-stock alerts.

---

## Key Features

- **AI Drug Interaction Checker & Safety Guard:** Screens medicine pairs (e.g., Aspirin + Warfarin, Ibuprofen + Aspirin, Paracetamol + Alcohol) with severity ratings (`CRITICAL`, `HIGH`, `MODERATE`), clinical advice, and friendly validation for unrecognized inputs.
- **Teleconsultation (Zoom + Demo Mode Fallback):** Patients can book video appointments and receive instant Zoom meeting links. When Zoom API credentials are not configured, the backend automatically falls back to a clearly labelled **Demo Mode** sample meeting link.
- **Digital Health Records & Prescriptions:** Create, view, and update patient profiles, allergies, current medications, prescriptions, and exportable PDF/CSV reports.
- **Pharmacy Inventory & Low-Stock Alerts:** Add, update, restock, and delete medicines with automatic `In Stock`, `Low Stock`, and `Out of Stock` indicators.
- **Role-Based Access Control (RBAC):** Dedicated workflows and JWT authentication for **Patient**, **Doctor**, **Pharmacist**, and **Admin** roles.
- **Emergency Quick Access & Ayurveda Support:** Emergency hospital/ambulance workflows and integrative wellness lookup.

---

## Tech Stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend | HTML5, CSS3, Vanilla JavaScript, Lucide Icons | Responsive single-page interface (`http://127.0.0.1:5500`) |
| Backend | Python 3.10+, Flask, Flask-CORS | REST API, JWT + bcrypt auth, RBAC, PDF generation (`http://127.0.0.1:5001`) |
| Database | MySQL 8+ | Users, patients, prescriptions, medicines, drug interactions, appointments |
| Integrations | Zoom Server-to-Server OAuth (optional Demo fallback), OpenAI-compatible AI, Google OAuth, MSG91 | Video consults, clinical AI, sign-in, SMS |

---

## Folder Structure

```text
Mediguard/
├── frontend/
│   ├── index.html                 # Main application entry point
│   ├── script.js                  # Core UI logic and API client
│   ├── features.js                # Teleconsult, AI safety, and clinical UI modules
│   ├── emergency_quick_access.js  # Emergency workflow UI
│   ├── style.css                  # Main stylesheet
│   └── ...                        # Supporting CSS patches
├── backend/
│   ├── app.py                     # Flask API entry point & core routes
│   ├── auth_routes.py             # Extended auth (OTP / Google OAuth)
│   ├── auth_utils.py              # JWT, bcrypt, RBAC, rate limiting
│   ├── ai_safety_guard.py         # Drug interaction & prescription safety engine
│   ├── ai_clinical_intelligence.py# Optional LLM clinical analysis & wellness plans
│   ├── teleconsult_v2.py          # Zoom teleconsultation + Demo Mode fallback
│   ├── doctor_portal.py           # Doctor profile, agenda, tasks, consultations
│   ├── pharmacy_routes.py         # Pharmacy finder & live inventory management
│   ├── emergency_quick_access.py  # Emergency dispatch routes
│   ├── ayurveda.py                # Ayurveda wellness routes
│   ├── init_db.py                 # Database table initializer
│   ├── seed_data.py               # Synthetic sample data seeder
│   ├── security_tests.py          # 15 automated security & RBAC tests
│   ├── requirements.txt           # Python dependencies
│   └── .env.example               # Environment variable template
├── requirements.txt               # Root Python requirements (-r backend/requirements.txt)
├── run.sh                         # Combined Mac/Linux launcher
└── README.md
```

---

## Setup & Installation (macOS / Linux)

### 1. Clone the repository

```bash
git clone https://github.com/Hitarth-Saparia/Mediguard.git
cd Mediguard
```

### 2. Start MySQL and create the database

On macOS (if installed via MySQL Community Server):
```bash
sudo /usr/local/mysql/support-files/mysql.server start
```
Then create the database:
```bash
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS mediguard CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

### 3. Create a virtual environment and install dependencies

```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
cp backend/.env.example backend/.env
```
Edit `backend/.env` and set at minimum `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, and `JWT_SECRET`.  
*(Optional: leave `ZOOM_*` blank or set `ZOOM_DEMO_MODE=true` to use Demo Mode sample meeting links.)*

### 5. Initialize tables and load sample seed data

```bash
cd backend
python init_db.py
python seed_data.py
cd ..
```

`seed_data.py` loads realistic synthetic patients, doctors, medicines, drug interactions, and demo accounts (no real personal data):
- **Patient:** `patient@mediguard.demo` / `Demo@1234`
- **Doctor:** `doctor@mediguard.demo` / `Demo@1234`
- **Pharmacist:** `pharmacist@mediguard.demo` / `Demo@1234`
- **Admin:** `admin@mediguard.demo` / `Demo@1234`

---

## How to Run

### Option A: Two terminals (Recommended)

**Terminal 1 — Backend API (`http://127.0.0.1:5001`):**
```bash
cd backend
.venv/bin/python app.py
```

**Terminal 2 — Frontend UI (`http://127.0.0.1:5500`):**
```bash
cd frontend
python3 -m http.server 5500 --bind 127.0.0.1
```

Open **http://127.0.0.1:5500/index.html** in your browser.  
Verify backend health at **http://127.0.0.1:5001/api/health**.

### Option B: Unified launcher

```bash
./run.sh
```

---

## Running Tests

```bash
cd backend
.venv/bin/python security_tests.py
```

---

## Screenshots

All 9 capstone verification screenshots are saved in [`docs/screenshots/`](docs/screenshots/):

- [Homepage](docs/screenshots/01_homepage.png) — Landing page & SDG 3 overview
- [Login Modal](docs/screenshots/02_login_modal.png) — Role-based login with security verification
- [Patient Dashboard](docs/screenshots/03_patient_dashboard.png) — Patient overview, vitals, appointments, and care timeline
- [Drug Interaction Input](docs/screenshots/04_drug_interaction_input.png) — AI Drug Interaction Checker (`Aspirin` + `Warfarin`)
- [Drug Interaction Warning](docs/screenshots/05_drug_interaction_warning.png) — `CRITICAL` bleeding risk warning & clinical advice
- [Drug Interaction Error Handling](docs/screenshots/06_drug_interaction_error.png) — Friendly validation error for unrecognized medicine
- [Teleconsultation](docs/screenshots/07_teleconsultation.png) — Video consultation booking & Zoom meeting link
- [Digital Health Records](docs/screenshots/08_health_records.png) — Doctor Portal Patient Registry
- [Pharmacy Inventory](docs/screenshots/09_pharmacy_inventory.png) — Live Pharmacy Inventory with Low Stock & Out of Stock alerts

---

## Future Scope

- Integration with national digital health IDs (e.g., ABHA / FHIR-compliant EHR exchange).
- Multilingual voice-assisted symptom & prescription guidance for rural patients.
- Automated barcode/OCR prescription scanning using Vision AI.
- Predictive pharmacy demand forecasting for essential medicines.
