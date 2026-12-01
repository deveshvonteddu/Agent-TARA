# TARA: Threat Assessment, Risk Analysis and Assurance

> **An AI-Assisted Vulnerability Detection, Risk Assessment, and Mitigation Platform for Water and Electricity Infrastructure**

---

## 1. Project Overview

TARA is an industrial cybersecurity platform engineered to protect critical water reservoirs and electricity smart-grid infrastructure. It combines real-time external vulnerability feeds (NIST NVD CVE API & CISA Known Exploited Vulnerabilities catalog), deterministic OT rule-based assessment, a multi-factor risk scoring engine, telemetry anomaly detection (ESP32 water sensors & electric power feeds), a context-grounded AI assistant, verifiable remediation workflows, and a cryptographic SHA-256 tamper-evident audit trail.

TARA includes a completely independent, sandboxed **Simulation Lab** running on its own port to safely model cyber-physical threat scenarios.

---

## 2. Architecture & Technology Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons, Recharts, React Router v6.
- **Backend:** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.0, HTTPX, Pandas, NumPy, Scikit-learn, ReportLab.
- **Database:** SQLite (portable to PostgreSQL via SQLAlchemy).
- **Security & Cryptography:** Argon2id password hashing, JWT HS256 tokens, HMAC-SHA256 telemetry authentication, SHA-256 block hash chaining for audit integrity.
- **Simulation Lab:** Standalone FastAPI application on port 8050.

---

## 3. Quick Start Guide (Windows PowerShell)

All commands are tested and optimized for Windows PowerShell.

### Step 1: Open the Project Directory
```powershell
Set-Location "C:\Users\vonte\Documents\Codex\2026-11-12\continue-my-existing-tara-project-i-2\work\tara"
```

### Step 2: Configure Environment Variables
Copy `.env.example` to create `.env`:
```powershell
Copy-Item .env.example .env
```
*(The defaults in `.env.example` allow TARA to start immediately in local development mode without requiring private API keys).*

### Step 3: Set Up Python Backend Dependencies
If not already installed in your Python environment:
```powershell
python -m pip install -r backend\requirements.txt
```

### Step 4: Install Frontend Dependencies
```powershell
Set-Location "C:\Users\vonte\Documents\Codex\2026-11-12\continue-my-existing-tara-project-i-2\work\tara\frontend"
npm install
```

### Step 5: Start the Backend Server (Port 8000)
Open a PowerShell terminal and run:
```powershell
Set-Location "C:\Users\vonte\Documents\Codex\2026-11-12\continue-my-existing-tara-project-i-2\work\tara\backend"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
*The database (`tara.db`) and default assets will initialize and seed automatically upon startup.*

### Step 6: Start the Frontend Application (Port 5173)
In a second PowerShell terminal, run:
```powershell
Set-Location "C:\Users\vonte\Documents\Codex\2026-11-12\continue-my-existing-tara-project-i-2\work\tara\frontend"
npm run dev
```

### Step 7: Access TARA Web Platform
Open your browser at:
- **Main TARA Application:** [http://localhost:5173](http://localhost:5173)
- **FastAPI OpenAPI Interactive Docs:** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

**Default Initial Administrator Credentials:**
- **Username:** `admin`
- **Password:** `Admin@TARA2026!`

---

## 4. Running the Standalone Simulation Lab (Port 8050)

The **Simulation Lab** is completely independent of the production database and live monitoring feeds.

To run the simulator:
```powershell
Set-Location "C:\Users\vonte\Documents\Codex\2026-11-12\continue-my-existing-tara-project-i-2\work\tara\simulation-lab"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8050 --reload
```
Open your browser at:
- **Simulation Lab:** [http://localhost:8050](http://localhost:8050)

---

## 5. Running Automated Backend Tests

To run the unit and integration test suite:
```powershell
Set-Location "C:\Users\vonte\Documents\Codex\2026-11-12\continue-my-existing-tara-project-i-2\work\tara\backend"
$env:PYTHONPATH = "C:\Users\vonte\Documents\Codex\2026-11-12\continue-my-existing-tara-project-i-2\work\tara\backend"
python -m pytest tests\test_tara.py -v
```

**Test Coverage Highlights:**
1. `test_password_hashing_and_jwt`: Argon2id verification and JWT expiration.
2. `test_hmac_sha256_telemetry_signature`: Sensor payload authentication & anti-tampering.
3. `test_risk_score_calculation_formula`: Exact 5-factor mathematical weighting (0.30/0.25/0.20/0.15/0.10).
4. `test_cryptographic_audit_hash_chaining`: Genesis block link, sequential chain traversal, and tamper detection.
5. `test_water_telemetry_boundaries_and_replay`: Anti-replay monotonicity filter and hydraulic overflow rules.
6. `test_assessment_engine_execution`: Deterministic asset metadata and CVE alignment rules.

---

## 6. Real Online Data & API Integration Features

### 6.1 NIST NVD CVE 2.0 API
- Live endpoint: `GET /api/intelligence/cves`
- Supports keyword searches (`Modbus`, `SCADA`, `Siemens`, `Schneider`), CVSS metrics, CPE affected configurations, and references.
- Caching layer prevents rate limit penalties; falls back cleanly to local verified cache if rate limited or offline.
- Optional API key configured via `NVD_API_KEY` in `.env`.

### 6.2 CISA Known Exploited Vulnerabilities (KEV) Feed
- Manual synchronization: `POST /api/integrations/cisa/sync`
- Status inspection: `GET /api/integrations/cisa/status`
- Synchronizes official CISA catalog, matches CVEs against registered infrastructure assets, and elevates remediation urgency.

### 6.3 Electricity Telemetry & Dataset Upload
- Supports CSV uploads for the **UCI Individual Household Electric Power Consumption dataset** or industrial smart-meter formats.
- Performs schema inspection, missing-value profiling, and 2.80-sigma Z-score statistical anomaly detection.

### 6.4 ESP32 Water Sensor Telemetry & Replay Defense
- Prepares for ESP32 with **HC-SR04** ultrasonic water-level sensor and **YF-S201** flow sensor.
- Ingestion endpoint: `POST /api/telemetry/water`
- Validates sequence monotonicity and clock freshness to block packet replay attacks.
- Enforces HMAC-SHA256 signature verification using `TELEMETRY_HMAC_SECRET`.

### 6.5 Configurable AI Assistant
- Configurable via `LLM_API_KEY`, `LLM_PROVIDER`, `LLM_MODEL`.
- Grounded in database findings, asset topology, and NIST SP 800-82 guidelines.
- Deterministic expert fallback engine operates automatically when no LLM key is configured.

---

## 7. Operational Pages Sitemap

1. **Overview:** System KPI cards, findings by severity, real-time water and electricity trend waveforms.
2. **Asset Inventory:** OT asset registry, Purdue model network zones (L1-L4), CSV import.
3. **Vulnerability Intelligence:** Live NIST NVD search and CISA KEV catalog feed.
4. **Security Assessment:** Deterministic rule suite execution and empirical evidence viewer.
5. **Water Infrastructure:** Level (cm) & flow (L/min) telemetry, threshold alarms, ingestion test bench.
6. **Electricity Infrastructure:** Active power (kW) waveforms, CSV dataset upload, Z-score outlier alerts.
7. **Network & Access Security:** Purdue OT zoning visualizer, protocol hardening checklist, RBAC matrix.
8. **Risk Management:** Interactive 5-factor risk calculator and top-risk findings breakdown.
9. **Mitigation Center:** 4-stage remediation approval, staging, and automated verification re-check.
10. **TARA AI Assistant:** Context-aware interactive cybersecurity assistant.
11. **Audit & Integrity:** SHA-256 cryptographic hash-chain visualizer with one-click traversal integrity check.
12. **Reports:** Executive PDF generator (ReportLab) and CSV findings export.
13. **Data & Integrations:** Live health status and test connection handshake for all external integrations.
14. **Settings:** Environment configuration variables and links to NIST SP 800-82, CSF 2.0, CISA advisories.
15. **Simulation Lab (Port 8050):** Standalone sandboxed threat scenario simulator.

---

## 8. Cryptographic Assurance & Known Limitations

- **Hash Chaining Notice:** SHA-256 hash chaining reveals any modification, deletion, or reordering of logged events upon audit verification. However, an internal hash chain is not fully tamperproof against an adversary who gains root operating system privileges and rewrites the entire chain and its local database without external notary checkpoints.
- **Physical Safety Assurance:** TARA generates alerts, risk scores, and remediation recommendations. TARA **never** directly controls physical pumps, valves, or high-voltage circuit breakers. Physical actuations require verified human authorization.
- **Household vs Industrial Electricity:** Demonstrations using the UCI electricity dataset provide algorithm baseline validation for time-series anomaly detection, but must be distinguished from three-phase industrial substation grid telemetry.

See [Deployment and API permissions](docs/RELEASE_ACCESS.md) for production requirements and browser release checks.

See [Web Push security alerts](docs/WEB_PUSH.md) for optional setup and release checks.
