# TARA Simulation Lab — Sandboxed Industrial Infrastructure Scenario Simulator

The **TARA Simulation Lab** is a separate, independent software application designed to model controlled physical, telemetry, and configuration cybersecurity scenarios for water and electricity critical infrastructure without connecting to live industrial equipment.

## Controlled Scenarios Supported

1. **Nominal Water Reservoir & Pumping Cycle**: Baseline steady-state operations within safe hydraulic limits (20-180 cm level, 5-45 L/min flow).
2. **Abnormally High Water Level (Tank Overflow Hazard)**: Simulated inlet valve excursion pushing level past 220 cm threshold.
3. **Ultrasonic Sensor Disconnection / Signal Loss**: Hardware loss-of-signal simulation with transducer fault diagnostics.
4. **Replay / Stale Message Injection Attack**: Replayed sequence numbers and expired timestamps violating HMAC anti-replay policy.
5. **Abnormal Power Consumption / Grid Surge**: Load surge (>4-sigma standard deviation) on electricity bus.
6. **Weak Baseline vs. Hardened Defense Comparison**: Purdue L2 cleartext control vs. IEC 62443 zone segmentation with mutual TLS and firewall filtering.

## Startup Instructions

To start the independent Simulation Lab on port **8050**:

```powershell
Set-Location "C:\Users\vonte\Documents\Codex\2026-11-12\continue-my-existing-tara-project-i-2\work\tara\simulation-lab"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8050
```

Then open your browser at:
`http://127.0.0.1:8050`

This service is optional and is not started by the main backend or Vite. The main
Physical Simulations page checks its read-only status before offering a link.
Its scenario readings and remediation scores are synthetic demonstration values,
not live findings, measured asset risk, or independent remediation verification.
