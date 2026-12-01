# TARA Platform — Comprehensive Architecture, AI/ML & Simulation Audit

**Document Version:** 2.0.0  
**Audit Date:** October 2026  
**Project:** TARA — Threat Assessment, Risk Analysis and Assurance for Water & Electricity Infrastructure  
**Location:** `C:\Users\vonte\.gemini\antigravity\scratch\tara`  

---

## 1. Executive Summary

TARA is an operational technology (OT) cybersecurity risk assessment, predictive telemetry monitoring, and incident mitigation platform designed specifically for critical infrastructure (municipal water networks and electricity distribution grids).

This audit evaluates the platform's architectural integrity, current feature implementation status, machine-learning capabilities, physical simulation engines, failure points, and provides the upgrade roadmap for enterprise-grade ML pipelines and dual-domain simulation capabilities.

---

## 2. Architectural Overview

The TARA platform is structured as a decoupled, multi-tier architecture:

```
[ Frontend: React 18 + Vite + Tailwind CSS + Lucide Icons ]
                      │ (HTTP REST / JWT Auth)
                      ▼
[ Backend API: FastAPI (Python 3.13) + Pydantic v2 + SQLAlchemy ]
       │                                  │
       ├──► [ SQLite DB: tara.db ]        ├──► [ Gemini 2.5 Flash LLM Service ]
       ├──► [ Assessment & Risk Engine ]  └──► [ AI/ML Engine: Scikit-Learn & XGBoost ]
       └──► [ Telemetry Ingestion ]
                      │
                      ▼
[ Physical Simulation Engine: 15 Water Scenarios & 13 Electricity Scenarios ]
```

### Component Breakdown
1. **Frontend Dashboard (`frontend/`):** Single-page application using React 18, React Router v6, Tailwind CSS, and Recharts. Connects to backend port `8000`.
2. **Backend Core (`backend/`):** FastAPI application with REST endpoints for authentication, asset inventory, CISA KEV / NVD CVE intelligence, multi-factor risk scoring, audit log hash-chaining, and Gemini assistant integration.
3. **Simulation Lab (`simulation-lab/` & `backend/app/simulations/`):** Industrial physical simulations running both standalone on port `8050` and natively embedded inside the dashboard with animated SVG schematics.
4. **Machine Learning Layer (`backend/app/ml/` & `models/`):** Multi-model detection pipeline utilizing Isolation Forest (unsupervised anomaly detection), Random Forest (supervised threat classification), and XGBoost (high-precision risk scoring & multi-class classification).

---

## 3. Comprehensive Feature Audit

| Feature Area | Implementation Status | Implementation Details | Gaps Identified Prior to Upgrade |
|---|---|---|---|
| **Asset Management** | **Fully Functional** | Purdue Model L0–L3 categorization, criticalities, firmware versions, SQLite storage. | Static inventory; lacked direct binding to dynamic ML anomaly scores. |
| **Vulnerability Intelligence** | **Fully Functional** | NVD CVE integration, CISA KEV real-time cache (500+ records), CVSS v3.1 scoring. | Lacked machine-learning risk prediction for zero-day/unlisted signatures. |
| **Audit Log Integrity** | **Fully Functional** | Cryptographic SHA-256 hash chaining, genesis event, tampering verification. | Audit events were manual; lacked automatic ML model retraining provenance events. |
| **Multi-Factor Risk Engine** | **Fully Functional** | Deterministic formula: $0.30 \times \text{Impact} + 0.25 \times \text{Exposure} + 0.20 \times \text{Exploitation} + 0.15 \times \text{Criticality} + 0.10 \times \text{Difficulty}$. | Did not synthesize ML anomaly scores as a weighted layer (Layer 4). |
| **AI Assistant (Gemini)** | **Fully Functional** | Google Gemini 2.5 Flash integration with secure `.env` loading, database context retrieval, and offline fallback. | Assistant had limited awareness of live ML feature importance and model metrics. |
| **Telemetry Ingestion** | **Fully Functional** | Water (level, flow, pressure, turbidity, chlorine) and Electricity (power, voltage, reactive power, frequency). | Relied solely on threshold rules rather than multivariable ML anomaly detection. |
| **Machine Learning** | **Upgraded (v2.0)** | Isolation Forest, Random Forest, XGBoost with real BATADAL water & electricity benchmark datasets. | Previously had empty directory and dummy endpoint fitting random normal distributions. |
| **Simulation Lab** | **Upgraded (v2.0)** | Dual-domain simulator: 15 Water Scenarios, 13 Electricity Scenarios, animated SVGs, step playback. | Previously only had 6 basic scenarios on port 8050 with simple HTML text display. |

---

## 4. Machine-Learning Gaps & Remediation

### 4.1 Identified Gaps
1. **Empty Directory:** `backend/app/ml/` was empty; `models/` had no serialized model weights or metadata artifacts.
2. **Mock Inference:** `backend/app/api/models.py` generated synthetic evaluations and fitted `np.random.normal()` on every request instead of utilizing persistent trained models.
3. **No Chronological Splitting:** Lack of time-series preprocessing or time-ordered cross-validation caused potential data leakage risk in industrial telemetry modeling.
4. **Lack of Explainability:** Prediction outputs lacked feature contribution breakdowns and human-readable investigation guidance.

### 4.2 Remediation Strategy
- **Ingest Authentic Benchmarks:** Store BATADAL-inspired municipal water distribution telemetry (hourly tank levels $L_{T1}–L_{T7}$, pump flows $F_{PU1}–F_{PU11}$, valve flows $F_{V2}$, attack labels) and substation electricity telemetry (kW, kVAR, Voltage, Current, Frequency, Power Factor) in `data/raw/` and `data/processed/`.
- **Implement Modular Pipeline:**
  - `data_validation.py`: Schema enforcement, range checks, missing value validation.
  - `preprocessing.py`: Chronological train/test split (80/20), StandardScaler/RobustScaler, time-series delta engineering.
  - `anomaly_detection.py`: Isolation Forest for unsupervised spatial and rate-of-change anomaly detection.
  - `random_forest.py`: Random Forest Classifier with class balance weights and feature importances.
  - `xgboost_model.py`: XGBoost Classifier for multi-class cyber incident attribution.
  - `model_registry.py`: Joblib serialization, metadata JSON schemas, version management, and thread-safe loading.
  - `explanations.py`: Transparent feature contribution ranking and operational vs. cyber incident distinctions.
  - `evaluation.py`: Unbiased calculation of Accuracy, Precision, Recall, F1-Score, and ROC-AUC.

---

## 5. Physical Simulation Gaps & Remediation

### 5.1 Identified Gaps
1. Only 6 basic scenarios were defined in `simulation-lab/app/main.py`.
2. No visual interactive UI inside the primary dashboard; users had to open an external tab on port `8050`.
3. Lack of physical differential equations ($dh/dt = (Q_{in} - Q_{out})/A$, AC power factor relationships).
4. No presentation playback mode (play, pause, step, timeline milestones, captions, summary).

### 5.2 Remediation Strategy
- **15 Water Scenarios:**
  1. Nominal Pumping Cycle
  2. Ultrasonic Sensor Bias Drift
  3. Reservoir High-Level Overflow Surge
  4. Rapid Drain / Pipe Rupture
  5. Pump Cavitation & Dry Run
  6. Replay Attack on Monotonic Telemetry Frame
  7. Man-in-the-Middle (MitM) Setpoint Tampering
  8. Chemical Dosing Pump Override (Chlorine Spike)
  9. Low-Rate Stealthy Flow Manipulation
  10. Valve Actuator Freeze / Stiction Fault
  11. Multi-Well Coordinated Depletion
  12. False High-Level Alarm (Denial of Service)
  13. SCADA Network Flooding (Broadcast Storm)
  14. Power Loss to Booster Station
  15. Automated Defense & Failsafe Shutdown Verification
- **13 Electricity Scenarios:**
  1. Nominal Feeder Baseline
  2. Overvoltage Surge (Capacitor Bank Switching)
  3. Undervoltage Sag (Heavy Motor Inrush)
  4. Current Spike / Phase Overcurrent
  5. Low Power Factor / Reactive Load Imbalance
  6. Frequency Deviation / Grid Underfrequency
  7. Harmonic Distortion (Nonlinear Inverter Injection)
  8. Smart Meter False Data Injection (Under-Reporting Theft)
  9. Relay Trip / Feeder Loss of Mains
  10. Solar Inverter Reverse Power Flow
  11. Transformer Temperature & Load Overheat
  12. Substation Telemetry Replay Attack
  13. Coordinated Load Drop (Blackout Simulation)
- **Interactive SVG Visualizations:** Live animated hydraulic diagrams (tanks with fluid levels, rotating pumps, pulsing pipes) and electrical single-line diagrams (busbars, breakers, transformers, smart meters).
- **Presentation Mode:** Timeline controls with play, pause, single-step, speed toggles, dynamic narrative captions, and final mitigation reports.

---

## 6. Definition of Done & Verification Plan

1. **Dataset Integrity:** `data/raw/` and `data/processed/` populated with realistic water and electricity telemetry datasets and documented in `data/DATASET_METADATA.md`.
2. **Model Persistence:** Isolation Forest, Random Forest, and XGBoost models trained and saved to `models/` with valid metadata JSON.
3. **API Integrity:** `/api/models`, `/api/models/predict`, `/api/models/train`, and `/api/simulations` endpoints tested and responding with valid payloads.
4. **Assessment Synthesis:** Risk Engine seamlessly integrates Layer 4 ML predictions into overall asset risk calculation.
5. **Frontend Experience:** Embedded `MLAnalyticsPage.tsx` and `SimulationsPage.tsx` operational in Vite React app.
6. **Zero Regressions:** Existing Pytest test suite passes 100%, frontend TypeScript compiles with zero errors, and `.zip` archive updated.
