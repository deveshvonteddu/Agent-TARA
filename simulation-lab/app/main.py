import time
import math
import random
from typing import Dict, Any, List
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(
    title="TARA Simulation Lab",
    description="Independent Sandboxed Industrial Infrastructure Scenario Simulator",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 15 Water Scenarios and 13 Electricity Scenarios
SCENARIOS = {
    # WATER (15)
    "nominal_water": {
        "id": "nominal_water",
        "name": "1. Nominal Water Reservoir & Pumping Cycle",
        "domain": "Water",
        "category": "Normal Baseline",
        "description": "Standard hydraulic operating cycle. Tank level oscillates smoothly between 2.5m and 4.2m with 22-28 L/s flow. Monotonic sequence numbers.",
        "default_level": 3.2,
        "default_flow": 25.0,
        "anomaly": False,
        "risk_score": 8.5,
        "severity": "Informational",
        "mitigation": "Maintain standard SCADA polling baseline."
    },
    "sensor_bias_drift": {
        "id": "sensor_bias_drift",
        "name": "2. Stealthy Ultrasonic Sensor Bias Drift",
        "domain": "Water",
        "category": "Cyber-Physical Attack",
        "description": "Attacker injects gradual negative offset into ultrasonic transducer. SCADA reads declining level while actual reservoir fills.",
        "default_level": 1.4,
        "default_flow": 32.0,
        "anomaly": True,
        "risk_score": 76.0,
        "severity": "High",
        "mitigation": "Cross-validate against secondary hydrostatic pressure transmitter and optical float switches."
    },
    "overflow_surge": {
        "id": "overflow_surge",
        "name": "3. High Water Level (Tank Overflow Surge)",
        "domain": "Water",
        "category": "Physical Hazard",
        "description": "Inlet valve failure or forged Modbus command forces PU1 to 100%, causing level to surge to 6.2m (safe limit: 5.5m).",
        "default_level": 6.2,
        "default_flow": 48.0,
        "anomaly": True,
        "risk_score": 84.0,
        "severity": "Critical",
        "mitigation": "Engage secondary safety shutoff valve SV-01 and throttle intake pump PU1."
    },
    "rapid_drain": {
        "id": "rapid_drain",
        "name": "4. Rapid Drainage / Main Pipe Rupture",
        "domain": "Water",
        "category": "Operational Fault",
        "description": "400mm main transmission line rupture. Pressure collapses below 1.0 bar and reservoir drains at 180 L/s.",
        "default_level": 0.8,
        "default_flow": 180.0,
        "anomaly": True,
        "risk_score": 88.5,
        "severity": "Critical",
        "mitigation": "Trigger automated slam-shut isolation valve and engage district zone metering."
    },
    "pump_cavitation": {
        "id": "pump_cavitation",
        "name": "5. Pump Cavitation & VFD Hunting Attack",
        "domain": "Water",
        "category": "Cyber-Physical Attack",
        "description": "VFD drive oscillation between 20Hz and 60Hz inducing destructive impeller vapor cavitation.",
        "default_level": 3.0,
        "default_flow": 12.0,
        "anomaly": True,
        "risk_score": 79.0,
        "severity": "High",
        "mitigation": "Lock VFD ramp rates via firmware write-protect switch and acoustic vibration sensor trips."
    },
    "replay_attack": {
        "id": "replay_attack",
        "name": "6. SCADA Telemetry Replay Attack",
        "domain": "Water",
        "category": "Cyber Attack",
        "description": "Attacker replays recorded benign packet frame #1042 repeatedly to mask physical tank drain.",
        "default_level": 3.4,
        "default_flow": 24.0,
        "anomaly": True,
        "risk_score": 82.0,
        "severity": "Critical",
        "mitigation": "Enforce monotonic sequence verification and timestamp freshness check (<300s window)."
    },
    "mitm_setpoint": {
        "id": "mitm_setpoint",
        "name": "7. Man-in-the-Middle Setpoint Tampering",
        "domain": "Water",
        "category": "Cyber Attack",
        "description": "ARP poisoning between SCADA HMI and PLC rewrites holding registers 40010-40012 to bypass high-limit alarm.",
        "default_level": 5.8,
        "default_flow": 42.0,
        "anomaly": True,
        "risk_score": 86.0,
        "severity": "Critical",
        "mitigation": "Implement IEC 62443 L2 dynamic ARP inspection and PLC memory checksum verification."
    },
    "chemical_overdose": {
        "id": "chemical_overdose",
        "name": "8. Chemical Dosing Override (Chlorine Spike)",
        "domain": "Water",
        "category": "Life Safety Hazard",
        "description": "Sodium hypochlorite dosing pump overridden to max stroke rate; residual chlorine reaches 4.4 mg/L (EPA limit 4.0).",
        "default_level": 3.2,
        "default_flow": 25.0,
        "anomaly": True,
        "risk_score": 92.0,
        "severity": "Critical",
        "mitigation": "Hardwired interlock on dosing pump contactor driven by independent amperometric chlorine analyzer."
    },
    "stealthy_leak": {
        "id": "stealthy_leak",
        "name": "9. Stealthy Low-Rate Distribution Leak",
        "domain": "Water",
        "category": "Operational Fault",
        "description": "Minor pinhole leakage (8 L/s) masked under nighttime background consumption profile.",
        "default_level": 2.8,
        "default_flow": 20.0,
        "anomaly": True,
        "risk_score": 48.0,
        "severity": "Medium",
        "mitigation": "Acoustic leak loggers and night minimum flow mass-balance analysis."
    },
    "valve_freeze": {
        "id": "valve_freeze",
        "name": "10. Regulating Valve Actuator Freeze / Stiction",
        "domain": "Water",
        "category": "Operational Fault",
        "description": "Pressure reducing valve V2 actuator stuck at 0%; flow halts and upstream junction pressure spikes to 6.8 bar.",
        "default_level": 3.2,
        "default_flow": 0.0,
        "anomaly": True,
        "risk_score": 68.0,
        "severity": "High",
        "mitigation": "Automated bypass valve engagement and valve position deviation alarm."
    },
    "multi_well_depletion": {
        "id": "multi_well_depletion",
        "name": "11. Coordinated Multi-Well Depletion",
        "domain": "Water",
        "category": "Resource Threat",
        "description": "Simultaneous continuous drawdown of all 5 groundwater wellheads causing rapid aquifer cone of depression.",
        "default_level": 1.2,
        "default_flow": 140.0,
        "anomaly": True,
        "risk_score": 74.0,
        "severity": "High",
        "mitigation": "Aquifer minimum submergence level switches to lock out pump contactors."
    },
    "dos_false_alarm": {
        "id": "dos_false_alarm",
        "name": "12. Denial-of-Service Alarm Storm",
        "domain": "Water",
        "category": "Cyber Attack",
        "description": "Attacker floods SCADA alarm queue with 500 fake high-priority alarms/sec, blinding human operators.",
        "default_level": 3.2,
        "default_flow": 25.0,
        "anomaly": True,
        "risk_score": 72.0,
        "severity": "High",
        "mitigation": "ISA-18.2 alarm rationalization and dynamic rate limiting on field telemetry queues."
    },
    "scada_broadcast_storm": {
        "id": "scada_broadcast_storm",
        "name": "13. SCADA Fieldbus Broadcast Storm",
        "domain": "Water",
        "category": "Network Attack",
        "description": "Layer 2 switching loop or packet storm exhausting bandwidth on the plant OT ring network.",
        "default_level": 3.2,
        "default_flow": 25.0,
        "anomaly": True,
        "risk_score": 80.0,
        "severity": "Critical",
        "mitigation": "Rapid Spanning Tree Protocol (RSTP) port shutdown and storm control packet caps."
    },
    "booster_power_loss": {
        "id": "booster_power_loss",
        "name": "14. Auxiliary Power Loss to Booster Station",
        "domain": "Water",
        "category": "Inter-Infrastructure",
        "description": "Electrical grid feeder loss trips high-lift pumping station, testing gravity flow failover.",
        "default_level": 2.1,
        "default_flow": 0.0,
        "anomaly": True,
        "risk_score": 75.0,
        "severity": "High",
        "mitigation": "Automatic Transfer Switch (ATS) engages auxiliary diesel generator within 15 seconds."
    },
    "automated_failsafe": {
        "id": "automated_failsafe",
        "name": "15. Automated Defense & Failsafe Shutdown",
        "domain": "Water",
        "category": "Security Verification",
        "description": "Validation drill of TARA safety interlocks. Automatically clamps valves and throttles pumps upon breach.",
        "default_level": 3.2,
        "default_flow": 24.0,
        "anomaly": False,
        "risk_score": 15.0,
        "severity": "Informational",
        "mitigation": "Verified: All automated emergency interlocks operating nominally."
    },

    # ELECTRICITY (13)
    "nominal_electricity": {
        "id": "nominal_electricity",
        "name": "16. Nominal Substation & Feeder Baseline",
        "domain": "Electricity",
        "category": "Normal Baseline",
        "description": "Standard 3-phase distribution feeder operation. Voltage at 230V RMS, 50.0 Hz, 0.94 power factor, THD < 2%.",
        "default_level": 230.2, # Voltage
        "default_flow": 52.4,   # kW Active Power
        "anomaly": False,
        "risk_score": 9.0,
        "severity": "Informational",
        "mitigation": "Maintain nominal feeder metering and automatic voltage regulation."
    },
    "overvoltage_surge": {
        "id": "overvoltage_surge",
        "name": "17. Transient Overvoltage Surge",
        "domain": "Electricity",
        "category": "Physical Transient",
        "description": "Capacitor bank switching or lightning strike causing feeder voltage to surge to 276V.",
        "default_level": 276.4,
        "default_flow": 68.0,
        "anomaly": True,
        "risk_score": 78.0,
        "severity": "High",
        "mitigation": "Metal-oxide varistor (MOV) surge arrester discharge and tap-changer step down."
    },
    "undervoltage_sag": {
        "id": "undervoltage_sag",
        "name": "18. Undervoltage Sag (Heavy Motor Inrush)",
        "domain": "Electricity",
        "category": "Operational Fault",
        "description": "Direct-on-line start of large industrial induction motors sagging line voltage to 178V.",
        "default_level": 178.5,
        "default_flow": 82.0,
        "anomaly": True,
        "risk_score": 69.0,
        "severity": "High",
        "mitigation": "Engage solid-state soft starter and dynamic voltage restorer (DVR)."
    },
    "overcurrent_spike": {
        "id": "overcurrent_spike",
        "name": "19. Feeder Overcurrent Spike / Phase Fault",
        "domain": "Electricity",
        "category": "Physical Fault",
        "description": "Downstream tree contact or cable insulation puncture drawing 740 Amperes fault current.",
        "default_level": 215.0,
        "default_flow": 158.0,
        "anomaly": True,
        "risk_score": 86.0,
        "severity": "Critical",
        "mitigation": "ANSI 50/51 instantaneous overcurrent trip on vacuum circuit breaker."
    },
    "reactive_imbalance": {
        "id": "reactive_imbalance",
        "name": "20. Low Power Factor & Reactive Load",
        "domain": "Electricity",
        "category": "Power Quality",
        "description": "Severe inductive loading pulling power factor down to 0.64 lagging.",
        "default_level": 228.0,
        "default_flow": 48.0,
        "anomaly": True,
        "risk_score": 55.0,
        "severity": "Medium",
        "mitigation": "Engage automatic switched shunt capacitor bank (25 kVAR step)."
    },
    "frequency_instability": {
        "id": "frequency_instability",
        "name": "21. Grid Frequency Instability / AGC Manipulation",
        "domain": "Electricity",
        "category": "Cyber Attack",
        "description": "Cyber manipulation of generator governor setpoints causing frequency to swing wildly (48.8 - 51.4 Hz).",
        "default_level": 230.0,
        "default_flow": 55.0,
        "anomaly": True,
        "risk_score": 88.0,
        "severity": "Critical",
        "mitigation": "Under-frequency load shedding (UFLS Stage 1) and isolated frequency governor lockout."
    },
    "harmonic_resonance": {
        "id": "harmonic_resonance",
        "name": "22. Harmonic Distortion (Inverter Injection)",
        "domain": "Electricity",
        "category": "Cyber-Physical Attack",
        "description": "Compromised grid-tied smart solar inverters injecting 5th/7th harmonics; THD reaches 16.5%.",
        "default_level": 234.0,
        "default_flow": 54.0,
        "anomaly": True,
        "risk_score": 75.0,
        "severity": "High",
        "mitigation": "Engage shunt active power filter and disconnect rogue inverter gateways."
    },
    "smart_meter_theft": {
        "id": "smart_meter_theft",
        "name": "23. Smart Meter False Data Injection (Energy Theft)",
        "domain": "Electricity",
        "category": "Cyber Fraud",
        "description": "Altered meter firmware under-reports active power consumption by 75% while physical current remains high.",
        "default_level": 230.0,
        "default_flow": 12.0, # Fraudulent kW
        "anomaly": True,
        "risk_score": 62.0,
        "severity": "Medium",
        "mitigation": "Physics-informed power validation P = V*I*PF to isolate tampered AMI meters."
    },
    "relay_trip": {
        "id": "relay_trip",
        "name": "24. Protective Relay Trip / Loss of Mains",
        "domain": "Electricity",
        "category": "Outage Incident",
        "description": "Unauthenticated multicast IEC 61850 GOOSE trip message injected on substation VLAN.",
        "default_level": 0.0,
        "default_flow": 0.0,
        "anomaly": True,
        "risk_score": 83.0,
        "severity": "Critical",
        "mitigation": "Enforce IEC 62351-6 cryptographic GOOSE signature verification."
    },
    "reverse_power_flow": {
        "id": "reverse_power_flow",
        "name": "25. Solar PV Reverse Power Flow",
        "domain": "Electricity",
        "category": "Grid Integration Issue",
        "description": "Excess distributed rooftop solar generation driving reverse power across distribution transformer (-18 kW).",
        "default_level": 244.0,
        "default_flow": -18.5,
        "anomaly": True,
        "risk_score": 58.0,
        "severity": "Medium",
        "mitigation": "Volt-VAR curve inverter curtailment and automatic on-load tap changer."
    },
    "transformer_overheat": {
        "id": "transformer_overheat",
        "name": "26. Transformer Cooling Sabotage & Overheat",
        "domain": "Electricity",
        "category": "Physical / Cyber Attack",
        "description": "Cooling fans sabotaged; core transformer temperature reaches 98.5°C.",
        "default_level": 226.0,
        "default_flow": 74.0,
        "anomaly": True,
        "risk_score": 87.0,
        "severity": "Critical",
        "mitigation": "Automated shedding of non-vital feeder loads and emergency radiator fans."
    },
    "substation_replay": {
        "id": "substation_replay",
        "name": "27. Substation RTU DNP3 Replay Attack",
        "domain": "Electricity",
        "category": "Cyber Attack",
        "description": "Captured DNP3 Outstation frames replayed to conceal a live physical phase fault.",
        "default_level": 230.0,
        "default_flow": 52.0,
        "anomaly": True,
        "risk_score": 85.0,
        "severity": "Critical",
        "mitigation": "DNP3-SA (Secure Authentication) challenge-response HMAC keys."
    },
    "coordinated_blackout": {
        "id": "coordinated_blackout",
        "name": "28. Coordinated Multi-Feeder Blackout Attack",
        "domain": "Electricity",
        "category": "Catastrophic Attack",
        "description": "Coordinated cyber assault: simultaneous breaker trips and UPS discharge plunging substation into blackout.",
        "default_level": 0.0,
        "default_flow": 0.0,
        "anomaly": True,
        "risk_score": 96.0,
        "severity": "Critical",
        "mitigation": "Air-gapped manual black start procedure and islanded microgrid transfer."
    }
}

simulation_state = {
    "active_scenario": "nominal_water",
    "is_running": True,
    "remediation_applied": False,
    "step": 0
}

class StepParams(BaseModel):
    scenario: str
    apply_remediation: bool = False

@app.get("/api/state")
def get_state():
    scenario = SCENARIOS.get(simulation_state["active_scenario"], SCENARIOS["nominal_water"])
    rem_active = simulation_state["remediation_applied"]
    
    level = scenario["default_level"]
    flow = scenario["default_flow"]
    risk = scenario["risk_score"]
    sev = scenario["severity"]
    
    if rem_active:
        if scenario["domain"] == "Water":
            level = 3.2
            flow = 24.5
        else:
            level = 230.0
            flow = 52.0
        risk = 12.0
        sev = "Informational"

    return {
        "is_running": simulation_state["is_running"],
        "active_scenario": scenario,
        "remediation_applied": rem_active,
        "step": simulation_state["step"],
        "current_readings": {
            "level": level,
            "flow": flow,
            "risk_score": risk,
            "severity": sev
        },
        "scenarios": list(SCENARIOS.values())
    }

@app.post("/api/scenario/select")
def select_scenario(params: StepParams):
    if params.scenario not in SCENARIOS:
        raise HTTPException(status_code=404, detail="Scenario not found")
    simulation_state["active_scenario"] = params.scenario
    simulation_state["remediation_applied"] = params.apply_remediation
    simulation_state["step"] = 0
    return get_state()

@app.post("/api/remediation/toggle")
def toggle_remediation():
    simulation_state["remediation_applied"] = not simulation_state["remediation_applied"]
    return get_state()

@app.post("/api/step")
def step_sim():
    simulation_state["step"] += 1
    return get_state()

@app.get("/", response_class=HTMLResponse)
def index():
    return """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>TARA — Critical Infrastructure Simulation Lab</title>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <script src="https://cdn.tailwindcss.com"></script>
    <style>
        body { background: #070d19; color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        .glow-cyan { box-shadow: 0 0 15px rgba(6, 182, 212, 0.25); }
        .pipe-flow { stroke-dasharray: 8; animation: flow 1s linear infinite; }
        @keyframes flow { to { stroke-dashoffset: -16; } }
    </style>
</head>
<body class="p-6 max-w-7xl mx-auto">
    <header class="flex justify-between items-center pb-6 border-b border-slate-800">
        <div>
            <div class="flex items-center space-x-3">
                <span class="px-2.5 py-1 text-xs font-bold rounded bg-cyan-500/20 text-cyan-400 border border-cyan-500/30">SIMULATION LAB v2.0</span>
                <h1 class="text-2xl font-bold tracking-tight text-white">TARA Physical Scenario Engine</h1>
            </div>
            <p class="text-sm text-slate-400 mt-1">28 Comprehensive Cyber-Physical Scenarios (15 Water Infrastructure + 13 Electricity Grid)</p>
        </div>
        <div class="flex items-center space-x-4">
            <span class="inline-flex items-center px-3 py-1 rounded-full text-xs font-medium bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                <span class="w-2 h-2 mr-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                Engine Running (Port 8050)
            </span>
            <a href="http://localhost:5173" class="px-4 py-2 text-xs font-semibold rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 transition border border-slate-700">
                &larr; Back to Main Dashboard
            </a>
        </div>
    </header>

    <div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mt-6">
        <!-- Scenario Selector Card -->
        <div class="lg:col-span-1 bg-slate-900 border border-slate-800 rounded-xl p-5 shadow-lg flex flex-col h-[750px]">
            <div class="flex justify-between items-center mb-3">
                <h2 class="text-xs font-bold uppercase tracking-wider text-cyan-400">Threat Scenarios (28)</h2>
                <div class="flex space-x-2 text-xs">
                    <button onclick="filterDomain('All')" class="px-2 py-0.5 rounded bg-slate-800 text-slate-300 hover:bg-slate-700">All</button>
                    <button onclick="filterDomain('Water')" class="px-2 py-0.5 rounded bg-cyan-950 text-cyan-300">Water</button>
                    <button onclick="filterDomain('Electricity')" class="px-2 py-0.5 rounded bg-amber-950 text-amber-300">Grid</button>
                </div>
            </div>
            <div class="space-y-2 overflow-y-auto flex-1 pr-1" id="scenario-list"></div>
        </div>

        <!-- Live Diagnostics & Controls -->
        <div class="lg:col-span-2 space-y-6">
            <!-- Dynamic Diagram Container -->
            <div class="bg-slate-900 border border-slate-800 rounded-xl p-5 shadow-lg">
                <div class="flex justify-between items-center mb-3">
                    <h3 class="text-xs font-bold uppercase tracking-wider text-slate-400" id="diagram-title">Interactive Process Diagram</h3>
                    <div class="flex items-center space-x-2">
                        <button onclick="stepSimulation()" class="px-3 py-1 bg-slate-800 hover:bg-slate-700 text-xs font-semibold rounded text-slate-200 border border-slate-700">
                            Step +1
                        </button>
                        <button id="rem-btn" onclick="toggleRemediation()" class="px-3 py-1 bg-cyan-600 hover:bg-cyan-500 text-xs font-bold rounded text-slate-950 shadow">
                            Apply Safety Interlock
                        </button>
                    </div>
                </div>

                <div class="w-full h-64 bg-slate-950/80 rounded-lg border border-slate-800 flex items-center justify-center p-4" id="diagram-container">
                    <!-- Dynamic SVG injected via JS -->
                </div>
            </div>

            <!-- Scenario Details Card -->
            <div class="bg-slate-900 border border-slate-800 rounded-xl p-5 shadow-lg">
                <div class="flex items-start justify-between">
                    <div>
                        <div class="flex items-center space-x-2">
                            <span id="domain-badge" class="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider"></span>
                            <span id="sev-badge" class="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider"></span>
                        </div>
                        <h2 class="text-lg font-bold text-white mt-1.5" id="scenario-name">Loading...</h2>
                    </div>
                    <div class="text-right">
                        <div class="text-xs text-slate-400">TARA Risk Score</div>
                        <div class="text-2xl font-black" id="risk-score">--</div>
                    </div>
                </div>
                <p class="text-xs text-slate-300 mt-3 leading-relaxed" id="scenario-desc"></p>
                <div class="mt-4 p-3 bg-slate-950/60 rounded-lg border border-slate-800/80">
                    <div class="text-[11px] font-semibold text-cyan-400 uppercase tracking-wider">Recommended OT Mitigation Action</div>
                    <div class="text-xs text-slate-200 mt-1" id="scenario-mitigation"></div>
                </div>
            </div>

            <!-- Telemetry Gauges -->
            <div class="grid grid-cols-2 gap-4">
                <div class="bg-slate-900 border border-slate-800 rounded-xl p-4 shadow">
                    <div class="text-xs text-slate-400 font-medium" id="metric-1-label">Water Level / Voltage</div>
                    <div class="text-2xl font-bold text-cyan-400 mt-1" id="metric-1-val">--</div>
                </div>
                <div class="bg-slate-900 border border-slate-800 rounded-xl p-4 shadow">
                    <div class="text-xs text-slate-400 font-medium" id="metric-2-label">Flow Rate / Active Power</div>
                    <div class="text-2xl font-bold text-teal-400 mt-1" id="metric-2-val">--</div>
                </div>
            </div>
        </div>
    </div>

    <p id="simulation-error" role="alert" class="mx-auto max-w-7xl px-4 text-amber-300"></p>
    <script>
        let allScenarios = [];
        let currentFilter = 'All';

        async function loadSimulation(url, options) {
            const response = await fetch(url, options);
            const data = await response.json();
            if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Simulation request failed.');
            return data;
        }

        function renderState(data) {
            allScenarios = data.scenarios;
            renderScenarioList(data.scenarios, data.active_scenario.id);
            renderActiveDetails(data.active_scenario, data.current_readings, data.remediation_applied);
            renderDiagram(data.active_scenario, data.current_readings, data.remediation_applied);
        }

        async function fetchState() {
            try {
                renderState(await loadSimulation('/api/state'));
            } catch (error) {
                document.getElementById('simulation-error').textContent = error.message;
            }
        }

        function filterDomain(dom) {
            currentFilter = dom;
            fetchState();
        }

        function renderScenarioList(scenarios, activeId) {
            const list = document.getElementById('scenario-list');
            const filtered = scenarios.filter(s => currentFilter === 'All' || s.domain.toLowerCase() === currentFilter.toLowerCase());
            list.innerHTML = filtered.map(s => `
                <div onclick="selectScenario('${s.id}')" class="p-2.5 rounded-lg border text-left cursor-pointer transition ${
                    s.id === activeId 
                        ? 'bg-cyan-950/40 border-cyan-500/50 text-white glow-cyan' 
                        : 'bg-slate-950/40 border-slate-800/80 text-slate-300 hover:bg-slate-800/40'
                }">
                    <div class="flex items-center justify-between text-xs font-semibold">
                        <span class="truncate">${s.name}</span>
                        <span class="text-[10px] ml-1.5 px-1.5 py-0.2 rounded font-mono ${s.anomaly ? 'bg-red-500/20 text-red-400' : 'bg-emerald-500/20 text-emerald-400'}">
                            ${s.anomaly ? 'Anomaly' : 'Nominal'}
                        </span>
                    </div>
                </div>
            `).join('');
        }

        function renderActiveDetails(scenario, readings, remApplied) {
            document.getElementById('scenario-name').innerText = scenario.name;
            document.getElementById('scenario-desc').innerText = scenario.description;
            document.getElementById('scenario-mitigation').innerText = scenario.mitigation;
            document.getElementById('risk-score').innerText = readings.risk_score.toFixed(1);
            
            const isWater = scenario.domain === 'Water';
            document.getElementById('metric-1-label').innerText = isWater ? 'Reservoir Level (m)' : 'Grid Voltage (V)';
            document.getElementById('metric-1-val').innerText = readings.level.toFixed(1) + (isWater ? ' m' : ' V');
            document.getElementById('metric-2-label').innerText = isWater ? 'Discharge Flow (L/s)' : 'Active Power (kW)';
            document.getElementById('metric-2-val').innerText = readings.flow.toFixed(1) + (isWater ? ' L/s' : ' kW');

            const domBadge = document.getElementById('domain-badge');
            domBadge.innerText = scenario.domain;
            domBadge.className = isWater ? 'px-2 py-0.5 rounded text-[10px] font-bold bg-cyan-950 text-cyan-300 border border-cyan-800' : 'px-2 py-0.5 rounded text-[10px] font-bold bg-amber-950 text-amber-300 border border-amber-800';

            const sevBadge = document.getElementById('sev-badge');
            sevBadge.innerText = readings.severity;
            sevBadge.className = readings.severity === 'Critical' ? 'px-2 py-0.5 rounded text-[10px] font-bold bg-red-950 text-red-300 border border-red-800' : (readings.severity === 'High' ? 'px-2 py-0.5 rounded text-[10px] font-bold bg-orange-950 text-orange-300 border border-orange-800' : 'px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-800');

            const remBtn = document.getElementById('rem-btn');
            remBtn.innerText = remApplied ? 'Disable Safety Interlock' : 'Apply Safety Interlock';
            remBtn.className = remApplied ? 'px-3 py-1 bg-amber-600 hover:bg-amber-500 text-xs font-bold rounded text-slate-950 shadow' : 'px-3 py-1 bg-cyan-600 hover:bg-cyan-500 text-xs font-bold rounded text-slate-950 shadow';
        }

        function renderDiagram(scenario, readings, remApplied) {
            const container = document.getElementById('diagram-container');
            const isWater = scenario.domain === 'Water';
            
            if (isWater) {
                const fillPct = Math.min(100, Math.max(10, (readings.level / 7.0) * 100));
                const waterColor = scenario.anomaly && !remApplied ? '#ef4444' : '#06b6d4';
                container.innerHTML = `
                    <svg class="w-full h-full" viewBox="0 0 600 200">
                        <!-- Tank Outline -->
                        <rect x="220" y="30" width="160" height="140" rx="8" fill="#0f172a" stroke="#334155" stroke-width="3" />
                        <!-- Water Fill -->
                        <rect x="223" y="${167 - (fillPct * 1.3)}" width="154" height="${fillPct * 1.3}" rx="4" fill="${waterColor}" fill-opacity="0.4" />
                        <!-- Inlet Pipe -->
                        <line x1="40" y1="60" x2="220" y2="60" stroke="${waterColor}" stroke-width="6" class="pipe-flow" />
                        <!-- Outlet Pipe -->
                        <line x1="380" y1="140" x2="560" y2="140" stroke="${waterColor}" stroke-width="6" class="pipe-flow" />
                        <!-- Intake Pump PU1 -->
                        <circle cx="120" cy="60" r="18" fill="#1e293b" stroke="#38bdf8" stroke-width="2" />
                        <text x="120" y="64" text-anchor="middle" fill="#38bdf8" font-size="10" font-weight="bold">PU-1</text>
                        <!-- Discharge Valve V2 -->
                        <polygon points="460,130 480,150 460,150 480,130" fill="${remApplied ? '#10b981' : '#f59e0b'}" stroke="#e2e8f0" stroke-width="1" />
                        <text x="470" y="122" text-anchor="middle" fill="#94a3b8" font-size="10">V-2</text>
                        <!-- Tank Label -->
                        <text x="300" y="105" text-anchor="middle" fill="#f8fafc" font-size="14" font-weight="bold">Storage Tank T-1</text>
                        <text x="300" y="125" text-anchor="middle" fill="${waterColor}" font-size="12" font-mono font-weight="bold">${readings.level.toFixed(2)} m</text>
                    </svg>
                `;
            } else {
                const volt = readings.level;
                const statusColor = scenario.anomaly && !remApplied ? '#ef4444' : '#10b981';
                container.innerHTML = `
                    <svg class="w-full h-full" viewBox="0 0 600 200">
                        <!-- Substation 3-Phase Busbar -->
                        <line x1="80" y1="50" x2="520" y2="50" stroke="#f59e0b" stroke-width="8" />
                        <text x="300" y="40" text-anchor="middle" fill="#fbbf24" font-size="11" font-weight="bold">11kV / 400V Substation Primary Bus</text>
                        <!-- Transformer T1 -->
                        <circle cx="200" cy="110" r="22" fill="none" stroke="#38bdf8" stroke-width="3" />
                        <circle cx="200" cy="135" r="22" fill="none" stroke="#38bdf8" stroke-width="3" />
                        <text x="200" y="126" text-anchor="middle" fill="#e2e8f0" font-size="9" font-weight="bold">TR-01</text>
                        <!-- Vacuum Circuit Breaker 52-1 -->
                        <rect x="360" y="95" width="40" height="40" rx="6" fill="#1e293b" stroke="${statusColor}" stroke-width="2" />
                        <text x="380" y="118" text-anchor="middle" fill="${statusColor}" font-size="10" font-weight="bold">${remApplied ? 'TRIP' : 'CLOSE'}</text>
                        <text x="380" y="150" text-anchor="middle" fill="#94a3b8" font-size="10">CB 52-1</text>
                        <!-- Smart AMI Meter -->
                        <rect x="470" y="95" width="50" height="35" rx="4" fill="#0f172a" stroke="#06b6d4" stroke-width="2" />
                        <text x="495" y="116" text-anchor="middle" fill="#06b6d4" font-size="9" font-mono font-weight="bold">AMI</text>
                        <!-- Connecting Feeder Lines -->
                        <line x1="200" y1="54" x2="200" y2="88" stroke="#f59e0b" stroke-width="4" />
                        <line x1="380" y1="54" x2="380" y2="95" stroke="#f59e0b" stroke-width="4" />
                        <line x1="495" y1="54" x2="495" y2="95" stroke="#f59e0b" stroke-width="4" />
                        <!-- Telemetry Overlay -->
                        <text x="300" y="180" text-anchor="middle" fill="${statusColor}" font-size="13" font-mono font-weight="bold">
                            V: ${readings.level.toFixed(1)} V | P: ${readings.flow.toFixed(1)} kW | Status: ${readings.severity}
                        </text>
                    </svg>
                `;
            }
        }

        async function runCommand(url, options = {}) {
            const error = document.getElementById('simulation-error');
            error.textContent = '';
            try {
                renderState(await loadSimulation(url, { ...options, method: 'POST' }));
            } catch (failure) {
                error.textContent = failure.message;
            }
        }

        function selectScenario(id) {
            return runCommand('/api/scenario/select', {
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ scenario: id })
            });
        }

        function toggleRemediation() {
            return runCommand('/api/remediation/toggle');
        }

        function stepSimulation() {
            return runCommand('/api/step');
        }

        // Initialize on load
        fetchState();
        setInterval(fetchState, 3000);
    </script>
</body>
</html>"""
