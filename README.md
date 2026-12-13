# MediGuard

MediGuard is a full-stack healthcare management application with a browser-based frontend, a Python/Flask API, and a MySQL database. It brings patient records, prescriptions, pharmacy inventory, appointments, and clinical support tools together in one project.

> **Important:** MediGuard is a software project, not a medical device or a substitute for professional medical advice. Have a qualified clinician review clinical information and AI-generated output.

## What it includes

- Patient profiles, health records, and prescriptions
- Prescription safety checks and drug-interaction lookup
- Doctor appointments and teleconsultation integrations
- Pharmacy search and pharmacy inventory management
- Admin, doctor, pharmacist, nurse, and patient workflows
- Emergency quick-access tools
- Optional AI clinical and wellness features
- CSV/PDF exports and notifications

Some features depend on configured third-party services. The frontend can load without them, but database-backed features need a working MySQL database.

## How the project fits together

| Part | Technology | Purpose |
|---|---|---|
| Frontend | HTML, CSS, vanilla JavaScript | User interface, served as static files |
| Backend | Python, Flask | REST API, authentication, and application logic |
| Database | MySQL | Users, patients, appointments, pharmacy data, and more |
| Optional services | OpenAI-compatible API, Zoom, Google OAuth, MSG91 | AI, video meetings, sign-in, and SMS |

The frontend expects the API at `http://localhost:5001/api`. The local frontend server uses port `5500`.

## Project layout

```text
Mediguard/
├── frontend/
│   ├── index.html                 # App entry point
│   ├── script.js                  # Main interface and API calls
│   ├── features.js                # Feature-specific interface logic
│   ├── style.css                  # Main styles
│   └── ...                        # Supporting styles and scripts
├── backend/
│   ├── app.py                     # Flask API entry point
│   ├── auth_routes.py             # Authentication endpoints
│   ├── ai_clinical_intelligence.py
│   ├── pharmacy_routes.py
│   ├── init_db.py                 # Create/verify application tables
│   ├── requirements.txt           # Python dependencies
│   ├── .env.example               # Environment variable template
│   └── ...                        # Other API modules and SQL files
├── run.sh                         # Optional combined launcher
└── README.md
```

## Requirements

- Python 3.10 or newer
- MySQL 8 or newer, running locally or reachable over the network
- Git

External provider credentials are only needed for the corresponding integrations.

## Get started

### 1. Get the code

```bash
git clone https://github.com/Hitarth-Saparia/Mediguard.git
cd Mediguard
```

### 2. Create the database

Start MySQL, then create the database if it does not already exist:

```bash
mysql -u root -p -e \
  "CREATE DATABASE IF NOT EXISTS mediguard CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

Use the MySQL account that you plan to configure for the application if it is not `root`.

### 3. Install Python dependencies

From the project root:

```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
python -m pip install -r backend/requirements.txt
```

On Windows, activate the environment with:

```powershell
backend\.venv\Scripts\Activate.ps1
```

### 4. Configure the backend

Copy the template once, then edit `backend/.env` with your local settings:

```bash
cp backend/.env.example backend/.env
```

At minimum, set the database connection values:

```dotenv
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=mediguard
```

Do not overwrite an existing `backend/.env`; it may contain your local configuration. Never commit real credentials or API keys.

### 5. Initialize the database tables

With the virtual environment active:

```bash
cd backend
python init_db.py
cd ..
```

This connects using `backend/.env` and creates or verifies the application tables. The SQL files in `backend/` include additional feature schema and migration data; review them before applying them to an existing or production database.

## Run locally

Start the backend and frontend in separate terminals from the project root.

**Terminal 1 — backend API**

```bash
cd backend
.venv/bin/python app.py
```

The API listens at `http://localhost:5001`.

**Terminal 2 — frontend**

```bash
cd frontend
python3 -m http.server 5500 --bind 127.0.0.1
```

Open [http://127.0.0.1:5500](http://127.0.0.1:5500) in your browser.

To check the API and its database status, visit [http://localhost:5001/api/health](http://localhost:5001/api/health). Check the `database` field in the response: the API may respond while MySQL is unavailable, but database-backed features will not work.

### Optional combined launcher

The root `run.sh` starts both services and opens a browser. **It forcefully terminates processes using ports 5001 and 5500 before starting.** Use the separate-terminal instructions above if you do not want it to stop existing processes.

```bash
./run.sh
```

## Configuration

The complete template is in [`backend/.env.example`](backend/.env.example). Common settings:

| Variable | Needed for | Notes |
|---|---|---|
| `DB_HOST` | Database | MySQL host; defaults to `localhost` |
| `DB_USER` | Database | MySQL username; defaults to `root` |
| `DB_PASSWORD` | Database | MySQL password |
| `DB_NAME` | Database | Database name; defaults to `mediguard` |
| `JWT_SECRET` | Authentication | Set a long, random value. If omitted, a temporary secret is generated and tokens will not survive a backend restart. |
| `CLINICAL_AI_API_KEY` | AI features | API key for the configured clinical AI provider |
| `CLINICAL_AI_MODEL` | AI features | Model name; defaults to `gpt-4.1-mini` |
| `CLINICAL_AI_BASE_URL` | AI features | Optional API endpoint override |
| `ZOOM_ACCOUNT_ID`, `ZOOM_CLIENT_ID`, `ZOOM_CLIENT_SECRET` | Video appointments | Zoom Server-to-Server OAuth credentials |
| `GOOGLE_CLIENT_ID` | Google sign-in | Configure an OAuth client allowed to use your local frontend origin |
| `MSG91_AUTHKEY`, `MSG91_TEMPLATE_ID` | SMS | MSG91 credentials and template |
| `CORS_ALLOWED_ORIGINS` | Custom frontend origin | Optional comma-separated list of additional origins |

Do not put secrets in frontend files. Anything shipped to a browser is visible to users.

## API overview

The Flask API is rooted at `/api/`. Main endpoint groups include:

- `/auth` — registration, login, and profile operations
- `/patients`, `/prescriptions` — patient and prescription records
- `/drug-interactions` — interaction lookup and management
- `/appointments`, `/teleconsult` — appointments and video meetings
- `/inventory`, `/my-pharmacy` — pharmacy stock operations
- `/ai` — clinical and wellness support
- `/emergency` — emergency workflows
- `/admin` — administration and analytics
- `/health` — API and database health status

Most account-specific operations require a signed-in user. Protected requests use a bearer token in the `Authorization` header:

```text
Authorization: Bearer <token>
```

## Troubleshooting

| Symptom | What to check |
|---|---|
| `Can't connect to MySQL server` | Confirm MySQL is running, the host/port are correct, and the credentials in `backend/.env` work. |
| `Unknown database 'mediguard'` | Create the database using the command in **Create the database**. |
| `ModuleNotFoundError` when starting Flask | Activate `backend/.venv` and install `backend/requirements.txt`. |
| Port 5001 or 5500 is already in use | Stop the process you own using that port, or choose another port and update the frontend API URL/CORS configuration to match. |
| Google sign-in is rejected | Add the frontend origin you are using (for example, `http://127.0.0.1:5500`) to the OAuth client's authorized origins. |
| AI, Zoom, or SMS tools are unavailable | Check that the corresponding credentials are set; these integrations are optional. |

## Tests and development notes

- `backend/smoke_test.py` exercises API flows against a running backend and writes test data. Run it only against a development or disposable database.
- `backend/security_tests.py` contains security-focused checks.
- The frontend is served directly; there is no frontend package install or build step.

## Security and clinical use

- Keep `backend/.env` private and rotate any credentials that may have been exposed.
- Use a unique `JWT_SECRET` outside local development.
- Do not deploy Flask's development server (`python app.py`) to production.
- Review authentication, authorization, privacy, and medical safety requirements before using real patient data.
- AI output is decision support only and must be reviewed by a qualified professional.
