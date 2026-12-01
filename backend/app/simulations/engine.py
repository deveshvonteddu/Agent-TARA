"""
TARA Dual-Domain Physical Simulation Engine
Implements 15 Water Scenarios and 13 Electricity Scenarios with dynamic
hydraulic / AC power equations, state evolution, and presentation playback mode.
"""

from copy import deepcopy
from threading import Lock
import math
import random
from typing import Dict, Any, List, Optional

WATER_SCENARIOS = {
    "nominal_water": {
        "id": "nominal_water",
        "name": "Nominal Water Reservoir & Pumping Cycle",
        "domain": "Water",
        "category": "Normal Baseline",
        "description": "Standard hydraulic operating cycle. Tank level oscillates smoothly between 2.5m and 4.2m with 22-28 L/s flow. HMAC signatures valid, monotonic sequence numbers.",
        "risk_score": 8.5,
        "severity": "Informational",
        "timeline": [
            {"step": 0, "title": "Nominal Intake", "caption": "Intake pump PU1 running at nominal 115 L/s. Water reservoir filling smoothly.", "status": "Nominal"},
            {"step": 15, "title": "Diurnal Peak Consumption", "caption": "Distribution demand rises to 28 L/s. Tank level stabilizes at 3.4m.", "status": "Nominal"},
            {"step": 30, "title": "Automated Throttle", "caption": "Level upper limit reached; PLC throttles PU1 smoothly.", "status": "Nominal"},
            {"step": 45, "title": "Cycle Complete", "caption": "All hydraulic parameters within IEC 62443 secure operational limits.", "status": "Nominal"}
        ]
    },
    "sensor_bias_drift": {
        "id": "sensor_bias_drift",
        "name": "Stealthy Ultrasonic Sensor Bias Drift",
        "domain": "Water",
        "category": "Cyber-Physical Attack",
        "description": "Attacker injects a gradual negative offset into ultrasonic transducer T2. SCADA reads a declining level while the physical reservoir quietly fills toward overtopping.",
        "risk_score": 76.0,
        "severity": "High",
        "timeline": [
            {"step": 0, "title": "Baseline Calibration", "caption": "Transducer reading matches physical level (3.2m).", "status": "Nominal"},
            {"step": 10, "title": "Stealth Offset Injection", "caption": "Sensor report artificially drops -0.05 m/min. PLC increases pumping to compensate.", "status": "Warning"},
            {"step": 25, "title": "Process Divergence", "caption": "Reported level is 2.1m, but actual reservoir physical height reaches 5.6m.", "status": "High"},
            {"step": 40, "title": "Mitigation Trigger", "caption": "Cross-sensor boundary verification trips interlock and switches to mechanical float switch.", "status": "Mitigated"}
        ]
    },
    "overflow_surge": {
        "id": "overflow_surge",
        "name": "Abnormally High Water Level (Tank Overflow Surge)",
        "domain": "Water",
        "category": "Physical Hazard",
        "description": "Simulates inlet valve failure or false-data injection causing reservoir level to surge to 6.2m (safe limit: 5.5m). Triggers emergency high-level alarm.",
        "risk_score": 84.0,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "Pumping Surge", "caption": "Pump PU1 forced to 100% duty cycle via forged Modbus command.", "status": "Warning"},
            {"step": 12, "title": "High Limit Warning", "caption": "Level reaches 5.5m upper alarm threshold.", "status": "High"},
            {"step": 24, "title": "Critical Overflow Spill", "caption": "Level breaches 6.2m. Overflow spillway discharges fluid to secondary basin.", "status": "Critical"},
            {"step": 36, "title": "Emergency Cutoff", "caption": "Hardwired high-level float switch cuts 24V loop power to intake contactor.", "status": "Mitigated"}
        ]
    },
    "rapid_drain": {
        "id": "rapid_drain",
        "name": "Rapid Drainage / Main Pipe Rupture",
        "domain": "Water",
        "category": "Operational Fault",
        "description": "Simulates catastrophic downstream 400mm main rupture. Pressure collapses below 1.2 bar and reservoir drains at 180 L/s.",
        "risk_score": 88.5,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "Pressure Collapse", "caption": "Junction J280 pressure drops instantly from 3.8 bar to 0.9 bar.", "status": "Critical"},
            {"step": 10, "title": "Mass Imbalance", "caption": "Flow differential Qin - Qout exceeds -140 L/s. Rapid drain active.", "status": "Critical"},
            {"step": 25, "title": "Automatic Isolation", "caption": "Hydraulic slam-shut safety valve isolates ruptured sector.", "status": "Mitigated"}
        ]
    },
    "pump_cavitation": {
        "id": "pump_cavitation",
        "name": "Pump Cavitation & VFD Hunting Attack",
        "domain": "Water",
        "category": "Cyber-Physical Attack",
        "description": "Attacker rapidly toggles pump VFD frequency between 20 Hz and 60 Hz, inducing suction vapor cavitation and mechanical impeller destruction.",
        "risk_score": 79.0,
        "severity": "High",
        "timeline": [
            {"step": 0, "title": "Nominal VFD Speed", "caption": "Inverter operating at 50.0 Hz steady state.", "status": "Nominal"},
            {"step": 8, "title": "Rapid Frequency Modulation", "caption": "Inverter toggles 25Hz - 60Hz every 2 seconds. Severe vibration.", "status": "Critical"},
            {"step": 20, "title": "Vibration Trip", "caption": "Accelerated bearing wear detected. Acoustic transducer trips VFD lockout.", "status": "Mitigated"}
        ]
    },
    "replay_attack": {
        "id": "replay_attack",
        "name": "SCADA Telemetry Replay Attack",
        "domain": "Water",
        "category": "Cyber Attack",
        "description": "Attacker replays recorded benign packet frames (#1042) to conceal physical tank draining and pump shutdown.",
        "risk_score": 82.0,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "Packet Interception", "caption": "Attacker captures 60-second window of nominal Modbus TCP traffic.", "status": "Warning"},
            {"step": 15, "title": "Telemetry Freeze", "caption": "SCADA displays static 3.4m level while actual water continues draining.", "status": "Critical"},
            {"step": 30, "title": "Nonce Freshness Check", "caption": "Cryptographic timestamp and sequence number mismatch flags replay violation.", "status": "Mitigated"}
        ]
    },
    "mitm_setpoint": {
        "id": "mitm_setpoint",
        "name": "Man-in-the-Middle Setpoint Tampering",
        "domain": "Water",
        "category": "Cyber Attack",
        "description": "Attacker poisons ARP table between SCADA HMI and Level 1 PLC, rewriting pump shutdown setpoints from 4.5m to 7.0m.",
        "risk_score": 86.0,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "ARP Spoofing", "caption": "Rogue node intercepts traffic at Purdue L2/L3 switch.", "status": "Warning"},
            {"step": 12, "title": "Setpoint Alteration", "caption": "Setpoints overwritten in PLC holding registers 40010-40012.", "status": "Critical"},
            {"step": 25, "title": "Config Integrity Check", "caption": "TARA SHA-256 baseline configuration check detects unauthorized register delta.", "status": "Mitigated"}
        ]
    },
    "chemical_overdose": {
        "id": "chemical_overdose",
        "name": "Chemical Dosing Override (Chlorine Spike)",
        "domain": "Water",
        "category": "Life Safety Hazard",
        "description": "Sodium hypochlorite dosing pump overridden to maximum stroke rate. Residual chlorine climbs past safe drinking limits (4.2 mg/L).",
        "risk_score": 92.0,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "Nominal Chlorination", "caption": "Free chlorine residual maintained at 1.2 mg/L.", "status": "Nominal"},
            {"step": 10, "title": "Dosing Pulse Override", "caption": "Metering pump pulse frequency spiked by 400%.", "status": "Critical"},
            {"step": 22, "title": "Toxic Threshold Exceeded", "caption": "Amperometric analyzer measures 4.2 mg/L (EPA Limit: 4.0 mg/L).", "status": "Critical"},
            {"step": 32, "title": "Chemical Feed Interlock", "caption": "Redundant chemical safety solenoid cuts power to hypochlorite dosing line.", "status": "Mitigated"}
        ]
    },
    "stealthy_leak": {
        "id": "stealthy_leak",
        "name": "Stealthy Low-Rate Distribution Leak",
        "domain": "Water",
        "category": "Operational Fault",
        "description": "Minor pinhole leakage (8 L/s) masked under nighttime background consumption profile.",
        "risk_score": 48.0,
        "severity": "Medium",
        "timeline": [
            {"step": 0, "title": "Baseline Night Flow", "caption": "Night minimum demand expectation: 12 L/s.", "status": "Nominal"},
            {"step": 15, "title": "Unaccounted Flow", "caption": "Measured consumption remains flat at 20 L/s between 02:00-04:00.", "status": "Warning"},
            {"step": 30, "title": "Acoustic Correlation", "caption": "District metering area (DMA) water balance identifies sub-surface leak location.", "status": "Mitigated"}
        ]
    },
    "valve_freeze": {
        "id": "valve_freeze",
        "name": "Regulating Valve Actuator Freeze / Stiction",
        "domain": "Water",
        "category": "Operational Fault",
        "description": "Pressure reducing valve V2 mechanical actuator freezes at 0% position, cutting flow and spiking upstream pressure to 6.8 bar.",
        "risk_score": 68.0,
        "severity": "High",
        "timeline": [
            {"step": 0, "title": "Modulation Demand", "caption": "PLC commands valve V2 to open 50% to relieve junction pressure.", "status": "Nominal"},
            {"step": 10, "title": "Mechanical Stiction", "caption": "Position feedback stuck at 0%. Hydraulic flow drops to zero.", "status": "High"},
            {"step": 25, "title": "Bypass Valve Engaged", "caption": "Differential pressure bypass automatically opens to safeguard transmission line.", "status": "Mitigated"}
        ]
    },
    "multi_well_depletion": {
        "id": "multi_well_depletion",
        "name": "Coordinated Multi-Well Depletion",
        "domain": "Water",
        "category": "Resource Threat",
        "description": "Simultaneous continuous drawdown of all 5 groundwater wellheads causing rapid aquifer cone of depression and pump dry-run risks.",
        "risk_score": 74.0,
        "severity": "High",
        "timeline": [
            {"step": 0, "title": "Multi-Well Drawdown", "caption": "Pumps PU6 through PU10 commanded to 100% capacity simultaneously.", "status": "Warning"},
            {"step": 15, "title": "Static Head Depression", "caption": "Well groundwater level drops below minimum submergence depth (12m).", "status": "High"},
            {"step": 30, "title": "Aquifer Protection Trip", "caption": "Wellhead level switches shut down pumps to prevent dry-running impeller seizure.", "status": "Mitigated"}
        ]
    },
    "dos_false_alarm": {
        "id": "dos_false_alarm",
        "name": "Denial-of-Service Alarm Storm",
        "domain": "Water",
        "category": "Cyber Attack",
        "description": "Attacker floods SCADA alarm queue with 500 fake high-priority alarms/sec, blinding human operators to genuine faults.",
        "risk_score": 72.0,
        "severity": "High",
        "timeline": [
            {"step": 0, "title": "Alarm Queue Flooding", "caption": "SCADA alarm buffer flooded at 500 events/second.", "status": "Warning"},
            {"step": 15, "title": "Operator Blindness", "caption": "Alarm acknowledge latency spikes past 120 seconds.", "status": "High"},
            {"step": 25, "title": "ISA-18.2 Rationalization", "caption": "Dynamic alarm rate limiter filters duplicate unverified telemetry alarms.", "status": "Mitigated"}
        ]
    },
    "scada_broadcast_storm": {
        "id": "scada_broadcast_storm",
        "name": "SCADA Fieldbus Broadcast Storm",
        "domain": "Water",
        "category": "Network Attack",
        "description": "Layer 2 Ethernet switching loop or malware flood exhausting bandwidth on the plant OT ring.",
        "risk_score": 80.0,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "Loop Initiation", "caption": "Broadcast storm packet rate reaches 95,000 pps.", "status": "Critical"},
            {"step": 10, "title": "PLC Comms Timeout", "caption": "Remote I/O timeout threshold exceeded (150ms).", "status": "Critical"},
            {"step": 20, "title": "STP Loop Protection", "caption": "Rapid Spanning Tree Protocol (RSTP) automatically shuts down offending port.", "status": "Mitigated"}
        ]
    },
    "booster_power_loss": {
        "id": "booster_power_loss",
        "name": "Auxiliary Power Loss to Booster Station",
        "domain": "Water",
        "category": "Inter-Infrastructure Dependency",
        "description": "Electrical grid trip severs main feeder to high-lift pumping station, testing gravity flow failover.",
        "risk_score": 75.0,
        "severity": "High",
        "timeline": [
            {"step": 0, "title": "Grid Feeder Outage", "caption": "Incoming 400V 3-phase feeder drops to 0 Volts.", "status": "Critical"},
            {"step": 8, "title": "Pumps Inertial Deceleration", "caption": "Booster pump flow drops from 120 L/s to 0 L/s in 4 seconds.", "status": "High"},
            {"step": 18, "title": "Diesel Gen-Set Start", "caption": "Automatic transfer switch (ATS) detects blackout and cranks auxiliary diesel generator.", "status": "Mitigated"}
        ]
    },
    "automated_failsafe": {
        "id": "automated_failsafe",
        "name": "Automated Defense & Failsafe Shutdown Verification",
        "domain": "Water",
        "category": "Security Verification",
        "description": "Validation drill of TARA safety interlocks. Automatically clamps valves and throttles pumps upon multi-factor breach.",
        "risk_score": 15.0,
        "severity": "Informational",
        "timeline": [
            {"step": 0, "title": "Simulated Infiltration", "caption": "Test payload injected to simulate critical overpressure hazard.", "status": "Warning"},
            {"step": 10, "title": "TARA Rule Enforcement", "caption": "Assessment engine flags Critical risk (Score: 88.5).", "status": "High"},
            {"step": 20, "title": "Autonomous Safe State", "caption": "Actuator SV-01 clamped to 15%. Process stabilized at 2.4m safe head.", "status": "Mitigated"}
        ]
    }
}

ELECTRICITY_SCENARIOS = {
    "nominal_electricity": {
        "id": "nominal_electricity",
        "name": "Nominal Substation & Feeder Baseline",
        "domain": "Electricity",
        "category": "Normal Baseline",
        "description": "Standard 3-phase distribution feeder operation. Voltage at 230V RMS, 50.0 Hz, 0.94 power factor, THD < 2%.",
        "risk_score": 9.0,
        "severity": "Informational",
        "timeline": [
            {"step": 0, "title": "Nominal Grid Sync", "caption": "Substation bus synchronized at 50.00 Hz, 230.2 V RMS.", "status": "Nominal"},
            {"step": 15, "title": "Balanced Feeder Demand", "caption": "Active power loads at 52.4 kW with 0.95 power factor.", "status": "Nominal"},
            {"step": 30, "title": "Thermal Equilibrium", "caption": "Core transformer temperature stable at 46.5°C.", "status": "Nominal"}
        ]
    },
    "overvoltage_surge": {
        "id": "overvoltage_surge",
        "name": "Transient Overvoltage Surge (Capacitor Switching)",
        "domain": "Electricity",
        "category": "Physical Transient",
        "description": "Capacitor bank switching or lightning strike causing feeder voltage to surge to 275V (nominal: 230V).",
        "risk_score": 78.0,
        "severity": "High",
        "timeline": [
            {"step": 0, "title": "Bank Energization", "caption": "Capacitor bank contactor closes with restrike.", "status": "Warning"},
            {"step": 10, "title": "Transient Peak", "caption": "Bus voltage surges to 276.4 V RMS (+20.1% overvoltage).", "status": "Critical"},
            {"step": 22, "title": "Surge Arrester Discharge", "caption": "Metal-oxide varistor (MOV) conducts transient to ground; voltage clamps to 238V.", "status": "Mitigated"}
        ]
    },
    "undervoltage_sag": {
        "id": "undervoltage_sag",
        "name": "Undervoltage Sag (Heavy Motor Inrush)",
        "domain": "Electricity",
        "category": "Operational Fault",
        "description": "Simultaneous direct-on-line start of large industrial induction motors sagging line voltage to 178V.",
        "risk_score": 69.0,
        "severity": "High",
        "timeline": [
            {"step": 0, "title": "Motor Inrush", "caption": "6x rated full-load current demanded on Feeder 2.", "status": "High"},
            {"step": 12, "title": "Bus Voltage Sag", "caption": "Voltage sags to 178.5 V RMS. Power factor dips to 0.68.", "status": "Critical"},
            {"step": 25, "title": "Soft-Starter Transition", "caption": "Thyristor soft-starter ramps motor to speed; bus voltage recovers.", "status": "Mitigated"}
        ]
    },
    "overcurrent_spike": {
        "id": "overcurrent_spike",
        "name": "Feeder Overcurrent Spike / Phase Fault",
        "domain": "Electricity",
        "category": "Physical Fault",
        "description": "Downstream tree contact or cable insulation puncture drawing 750 Amperes fault current.",
        "risk_score": 86.0,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "Insulation Breakdown", "caption": "Phase-to-ground fault initiates.", "status": "Critical"},
            {"step": 8, "title": "Fault Current Peak", "caption": "Current spikes to 740 Amperes (420% rated ampacity).", "status": "Critical"},
            {"step": 18, "title": "Instantaneous Relay Trip", "caption": "IEC 60255 ANSI 50 relay detects overcurrent and trips vacuum breaker in 45ms.", "status": "Mitigated"}
        ]
    },
    "reactive_imbalance": {
        "id": "reactive_imbalance",
        "name": "Low Power Factor & Reactive Load Imbalance",
        "domain": "Electricity",
        "category": "Power Quality",
        "description": "Severe inductive loading pulling power factor down to 0.65 lagging, causing excess thermal line losses.",
        "risk_score": 55.0,
        "severity": "Medium",
        "timeline": [
            {"step": 0, "title": "Uncompensated Inductive Load", "caption": "Heavy arc furnace / motor load online.", "status": "Warning"},
            {"step": 15, "title": "Reactive Surge", "caption": "Reactive power climbs to 38.5 kVAR; Power factor degrades to 0.64.", "status": "High"},
            {"step": 28, "title": "Static VAR Compensator", "caption": "Automatic capacitor bank steps in 25 kVAR, correcting power factor to 0.94.", "status": "Mitigated"}
        ]
    },
    "frequency_instability": {
        "id": "frequency_instability",
        "name": "Grid Frequency Instability / AGC Manipulation",
        "domain": "Electricity",
        "category": "Cyber Attack",
        "description": "Cyber manipulation of generator governor setpoints causing frequency to swing between 48.8 Hz and 51.4 Hz.",
        "risk_score": 88.0,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "Governor Command Tampering", "caption": "Forged DNP3 packet rewrites generation target.", "status": "Warning"},
            {"step": 12, "title": "Under-Frequency Swing", "caption": "Grid frequency drops to 48.85 Hz (Exceeds NERC standard).", "status": "Critical"},
            {"step": 24, "title": "Under-Frequency Load Shedding", "caption": "UFLS Stage 1 trips non-critical feeder to balance grid inertia.", "status": "Mitigated"}
        ]
    },
    "harmonic_resonance": {
        "id": "harmonic_resonance",
        "name": "Harmonic Distortion (Inverter Injection)",
        "domain": "Electricity",
        "category": "Cyber-Physical Attack",
        "description": "Compromised grid-tied smart solar inverters injecting 5th and 7th harmonics, raising THD to 16.5%.",
        "risk_score": 75.0,
        "severity": "High",
        "timeline": [
            {"step": 0, "title": "PWM Switching Corruption", "caption": "Inverter firmware modified to distort sinusoidal synthesis.", "status": "Warning"},
            {"step": 14, "title": "THD Breach", "caption": "Total Harmonic Distortion reaches 16.5% (IEEE 519 limit: 5.0%).", "status": "Critical"},
            {"step": 26, "title": "Active Harmonic Filter", "caption": "Shunt active filter injects anti-phase harmonics, dropping THD back to 2.1%.", "status": "Mitigated"}
        ]
    },
    "smart_meter_theft": {
        "id": "smart_meter_theft",
        "name": "Smart Meter False Data Injection (Energy Theft)",
        "domain": "Electricity",
        "category": "Cyber Fraud",
        "description": "Attacker rewrites optical port firmware on AMI smart meter to under-report active power consumption by 75%.",
        "risk_score": 62.0,
        "severity": "Medium",
        "timeline": [
            {"step": 0, "title": "Meter Firmware Tampering", "caption": "Optical probe injected altered multiplier calibration.", "status": "Warning"},
            {"step": 15, "title": "Discrepancy Signature", "caption": "Reported active power is 8 kW, but feeder current indicates 35 kW physical load.", "status": "High"},
            {"step": 28, "title": "TARA Cross-Correlation", "caption": "Physics-informed power calculation P = V*I*PF flags meter tampering.", "status": "Mitigated"}
        ]
    },
    "relay_trip": {
        "id": "relay_trip",
        "name": "Protective Relay Trip / Loss of Mains",
        "domain": "Electricity",
        "category": "Outage Incident",
        "description": "Accidental breaker trip or malicious trip command sent via unauthenticated IEC 61850 GOOSE message.",
        "risk_score": 83.0,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "Rogue GOOSE Injection", "caption": "Unauthenticated multicast GOOSE packet injected on substation VLAN.", "status": "Critical"},
            {"step": 8, "title": "Breaker Contacts Open", "caption": "Substation Feeder Breaker 52-1 opens. 1,400 customers de-energized.", "status": "Critical"},
            {"step": 20, "title": "Re-closing Interlock", "caption": "Synchro-check relay verifies phase angle before initiating automated re-closure.", "status": "Mitigated"}
        ]
    },
    "reverse_power_flow": {
        "id": "reverse_power_flow",
        "name": "Solar PV Reverse Power Flow & Overvoltage",
        "domain": "Electricity",
        "category": "Grid Integration Issue",
        "description": "Excess distributed rooftop solar generation on low-load Sunday driving reverse power through distribution transformer.",
        "risk_score": 58.0,
        "severity": "Medium",
        "timeline": [
            {"step": 0, "title": "Solar Generation Surge", "caption": "Midday solar irradiance peaks at 1,020 W/m² while consumption is low.", "status": "Warning"},
            {"step": 12, "title": "Reverse Current", "caption": "Power flows backwards across substation bus (-18.5 kW). Feeder voltage rises.", "status": "High"},
            {"step": 25, "title": "Smart Inverter Curtailment", "caption": "Volt-VAR curve commands inverters to absorb reactive power and curtail 20%.", "status": "Mitigated"}
        ]
    },
    "transformer_overheat": {
        "id": "transformer_overheat",
        "name": "Transformer Cooling Sabotage & Thermal Overload",
        "domain": "Electricity",
        "category": "Physical / Cyber Attack",
        "description": "Attacker disables radiator oil pumps and cooling fans via SCADA RTU. Winding temperature surges to 98°C.",
        "risk_score": 87.0,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "Fan Power Cut", "caption": "Cooling contactor control circuit disabled.", "status": "Warning"},
            {"step": 14, "title": "Thermal Runaway", "caption": "Transformer core temperature rises past 85°C alarm threshold.", "status": "Critical"},
            {"step": 26, "title": "Winding Peak (98°C)", "caption": "Insulation thermal limit approaching. Dielectric breakdown hazard.", "status": "Critical"},
            {"step": 36, "title": "Emergency Load Shed", "caption": "SCADA sheds 40% non-critical feeder load; backup gravity radiators engaged.", "status": "Mitigated"}
        ]
    },
    "substation_replay": {
        "id": "substation_replay",
        "name": "Substation RTU DNP3 Replay Attack",
        "domain": "Electricity",
        "category": "Cyber Attack",
        "description": "Attacker captures and replays normal substation telemetry while a physical phase fault occurs.",
        "risk_score": 85.0,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "DNP3 Packet Sniffing", "caption": "Attacker logs DNP3 Outstation response fragments.", "status": "Warning"},
            {"step": 12, "title": "Replay Commenced", "caption": "Static normal telemetry re-broadcast to EMS control room.", "status": "Critical"},
            {"step": 25, "title": "DNP3-SA Crypto Fail", "caption": "TARA Secure Authentication (DNP3-SA) flags missing challenge-response HMAC.", "status": "Mitigated"}
        ]
    },
    "coordinated_blackout": {
        "id": "coordinated_blackout",
        "name": "Coordinated Cyber Attack / Multi-Feeder Blackout",
        "domain": "Electricity",
        "category": "Catastrophic Cyber Attack",
        "description": "Coordinated multi-vector attack mimicking Ukraine 2015 incident: breaker open commands, UPS drain, and firmware wiping.",
        "risk_score": 96.0,
        "severity": "Critical",
        "timeline": [
            {"step": 0, "title": "Credential Compromise", "caption": "VPN access leveraged to access substation human-machine interface.", "status": "Critical"},
            {"step": 10, "title": "Sequential Breaker Opening", "caption": "Feeders 1, 2, 3, and 4 commanded to open simultaneously.", "status": "Critical"},
            {"step": 20, "title": "Total Substation Blackout", "caption": "Bus power collapsed to 0 kW. Critical municipal hospital transferred to islanded microgrid.", "status": "Critical"},
            {"step": 32, "title": "Black Start & Island Isolation", "caption": "Air-gapped manual black start procedure initiated with zero-trust firmware re-flash.", "status": "Mitigated"}
        ]
    }
}

class SimulationEngine:
    def __init__(self):
        self._lock = Lock()
        self.active_domain = "water"
        self.active_scenario_id = "nominal_water"
        self.is_running = True
        self.playback_step = 0
        self.playback_speed = 1.0 # 1.0x, 2.0x
        self.step_counter = 0

        self._pump_restore = None
        self._pump_override = None
        self._valve_restore = None

        # Physical states
        self.water_state = {
            "water_level_m": 3.2,
            "flow_rate_lps": 25.0,
            "intake_flow_lps": 115.0,
            "pressure_bar": 3.8,
            "valve_open_pct": 50.0,
            "pump_rpm": 1450,
            "pump_status": "RUNNING",
            "pump_throttled": False,
            "valve_status": "OPEN",
            "turbidity_ntu": 0.45,
            "free_chlorine_mg_l": 1.25,
            "sensor_health": "HEALTHY",
            "crypto_integrity": "VALID"
        }

        self.electricity_state = {
            "active_power_kw": 52.4,
            "reactive_power_kvar": 18.2,
            "voltage_v": 230.2,
            "current_a": 232.0,
            "power_factor": 0.94,
            "frequency_hz": 50.00,
            "thd_percent": 1.8,
            "substation_temp_c": 46.5,
            "breaker_status": "CLOSED",
            "inverter_status": "NORMAL"
        }

    def set_scenario(self, scenario_id: str):
        with self._lock:
            if scenario_id in WATER_SCENARIOS:
                self.active_domain = "water"
                self.active_scenario_id = scenario_id
            elif scenario_id in ELECTRICITY_SCENARIOS:
                self.active_domain = "electricity"
                self.active_scenario_id = scenario_id
            else:
                raise ValueError(f"Scenario '{scenario_id}' not recognized.")
            self.playback_step = 0
            self._reset_physical_states()
            return self._snapshot()

    def _reset_physical_states(self):
        if self.active_domain == "water":
            self._pump_restore = None
            self._pump_override = None
            self._valve_restore = None
            self.water_state = {
                "water_level_m": 3.2,
                "flow_rate_lps": 25.0,
                "intake_flow_lps": 115.0,
                "pressure_bar": 3.8,
                "valve_open_pct": 50.0,
                "pump_rpm": 1450,
                "pump_status": "RUNNING",
            "pump_throttled": False,
                "valve_status": "OPEN",
                "turbidity_ntu": 0.45,
                "free_chlorine_mg_l": 1.25,
                "sensor_health": "HEALTHY",
                "crypto_integrity": "VALID"
            }
        else:
            self.electricity_state = {
                "active_power_kw": 52.4,
                "reactive_power_kvar": 18.2,
                "voltage_v": 230.2,
                "current_a": 232.0,
                "power_factor": 0.94,
                "frequency_hz": 50.00,
                "thd_percent": 1.8,
                "substation_temp_c": 46.5,
                "breaker_status": "CLOSED",
                "inverter_status": "NORMAL"
            }

    def step(self) -> Dict[str, Any]:
        """Advance exactly one manual or playback tick, including when paused."""
        with self._lock:
            self.step_counter += 1
            self.playback_step += 1
            if self.active_domain == "water":
                self._update_water_physics(self.playback_step)
                if self._pump_override is not None:
                    self.water_state.update(self._pump_override)
                if self._valve_restore is not None:
                    self.water_state.update(valve_status="CLOSED", valve_open_pct=0.0, flow_rate_lps=0.0)
            else:
                self._update_electricity_physics(self.playback_step)
            return self._snapshot()

    def snapshot(self) -> Dict[str, Any]:
        """Read the current frame without advancing physics or randomness."""
        with self._lock:
            return self._snapshot()

    def _snapshot(self) -> Dict[str, Any]:
        t = self.playback_step
        if self.active_domain == "water":
            state_data = dict(self.water_state)
            scenario_meta = deepcopy(WATER_SCENARIOS[self.active_scenario_id])
        else:
            state_data = dict(self.electricity_state)
            scenario_meta = deepcopy(ELECTRICITY_SCENARIOS[self.active_scenario_id])

        # Find current timeline event caption
        timeline = scenario_meta.get("timeline", [])
        active_caption = "Simulation progressing nominally."
        active_title = "Step Progression"
        current_status = "Nominal"
        for ev in sorted(timeline, key=lambda x: x["step"]):
            if t >= ev["step"]:
                active_caption = ev["caption"]
                active_title = ev["title"]
                current_status = ev["status"]

        return {
            "domain": self.active_domain,
            "scenario": scenario_meta,
            "step": self.playback_step,
            "is_running": self.is_running,
            "playback_speed": self.playback_speed,
            "state": state_data,
            "presentation": {
                "step": self.playback_step,
                "title": active_title,
                "caption": active_caption,
                "status": current_status,
                "timeline": timeline
            }
        }

    def _update_water_physics(self, t: int):
        scen = self.active_scenario_id
        w = self.water_state

        # Differential mass balance: dh/dt = (Qin - Qout) / Area (Tank area = 50 m^2)
        # Qin and Qout in m^3/s (1000 L = 1 m^3)
        if scen == "nominal_water":
            w["water_level_m"] = round(3.2 + 0.6 * math.sin(t * 0.15) + random.gauss(0, 0.02), 2)
            w["flow_rate_lps"] = round(25.0 + 3.0 * math.sin(t * 0.15), 1)
            w["pressure_bar"] = round(3.8 + 0.2 * math.cos(t * 0.15), 2)
            w["pump_status"] = "RUNNING"
            w["valve_status"] = "OPEN"
        elif scen == "sensor_bias_drift":
            # Actual level stays steady, reported sensor level drops
            w["water_level_m"] = round(max(0.8, 3.2 - t * 0.08), 2)
            w["sensor_health"] = "DRIFTING"
            w["flow_rate_lps"] = 32.0 # PLC pumped harder thinking level was low
        elif scen == "overflow_surge":
            w["water_level_m"] = round(min(6.5, 3.2 + t * 0.12), 2)
            w["intake_flow_lps"] = 158.0
            w["pressure_bar"] = round(3.8 + t * 0.06, 2)
            w["flow_rate_lps"] = 48.0
        elif scen == "rapid_drain":
            w["water_level_m"] = round(max(0.4, 3.8 - t * 0.14), 2)
            w["pressure_bar"] = round(max(0.6, 3.8 - t * 0.12), 2)
            w["flow_rate_lps"] = round(min(185.0, 25.0 + t * 5.0), 1)
            w["valve_status"] = "ISOLATED" if t > 25 else "OPEN"
        elif scen == "pump_cavitation":
            w["pump_status"] = "CAVITATING"
            w["flow_rate_lps"] = round(abs(math.sin(t * 0.8)) * 120.0, 1)
            w["pump_rpm"] = int(1450 + 400 * math.sin(t * 0.9))
        elif scen == "chemical_overdose":
            w["free_chlorine_mg_l"] = round(min(4.8, 1.25 + t * 0.12), 2)
            w["turbidity_ntu"] = round(0.45 + t * 0.04, 2)
        elif scen == "replay_attack":
            w["water_level_m"] = 3.42 # Frozen static value
            w["flow_rate_lps"] = 24.50
            w["crypto_integrity"] = "REPLAY_DETECTED" if t > 20 else "VALID"
        elif scen == "valve_freeze":
            w["valve_status"] = "FROZEN"
            w["valve_open_pct"] = 0.0
            w["pressure_bar"] = round(min(6.8, 3.8 + t * 0.15), 2)
            w["flow_rate_lps"] = 0.0
        else:
            # Default generic dynamics
            w["water_level_m"] = round(3.2 + 0.5 * math.sin(t * 0.1), 2)
            w["flow_rate_lps"] = round(25.0 + 2.0 * math.sin(t * 0.1), 1)

    def _update_electricity_physics(self, t: int):
        scen = self.active_scenario_id
        e = self.electricity_state

        if scen == "nominal_electricity":
            e["voltage_v"] = round(230.0 + 1.5 * math.sin(t * 0.2), 1)
            e["frequency_hz"] = round(50.00 + 0.03 * math.sin(t * 0.1), 2)
            e["active_power_kw"] = round(52.0 + 3.0 * math.sin(t * 0.2), 1)
            e["power_factor"] = round(0.94 + 0.01 * math.cos(t * 0.2), 2)
            e["thd_percent"] = 1.8
            e["substation_temp_c"] = 46.5
            e["breaker_status"] = "CLOSED"
        elif scen == "overvoltage_surge":
            e["voltage_v"] = round(min(278.0, 230.0 + t * 3.5), 1)
            e["current_a"] = round(232.0 + t * 2.0, 1)
        elif scen == "undervoltage_sag":
            e["voltage_v"] = round(max(174.0, 230.0 - t * 3.8), 1)
            e["current_a"] = round(min(580.0, 232.0 + t * 25.0), 1)
            e["power_factor"] = round(max(0.62, 0.94 - t * 0.02), 2)
        elif scen == "overcurrent_spike":
            e["current_a"] = round(min(760.0, 232.0 + t * 45.0), 1)
            e["breaker_status"] = "TRIPPED" if t > 18 else "CLOSED"
        elif scen == "frequency_instability":
            e["frequency_hz"] = round(50.00 + 1.2 * math.sin(t * 0.4), 2)
        elif scen == "harmonic_resonance":
            e["thd_percent"] = round(min(18.5, 1.8 + t * 0.8), 1)
            e["power_factor"] = round(max(0.65, 0.94 - t * 0.02), 2)
        elif scen == "smart_meter_theft":
            e["active_power_kw"] = round(max(8.0, 52.0 - t * 2.8), 1) # Fraudulent low kW
            e["current_a"] = 240.0 # Physical current remains high!
        elif scen == "transformer_overheat":
            e["substation_temp_c"] = round(min(99.0, 46.5 + t * 2.2), 1)
        elif scen == "coordinated_blackout":
            e["active_power_kw"] = 0.0 if t > 12 else round(52.0 - t * 4.0, 1)
            e["voltage_v"] = 0.0 if t > 12 else round(230.0 - t * 18.0, 1)
            e["breaker_status"] = "TRIPPED" if t > 10 else "CLOSED"
        else:
            e["voltage_v"] = round(230.0 + 2.0 * math.sin(t * 0.2), 1)
            e["frequency_hz"] = round(50.00 + 0.05 * math.sin(t * 0.1), 2)

    def apply_control(self, action: str, value: Any = None) -> Dict[str, Any]:
        """Apply a control and return its immediate state without taking a tick."""
        with self._lock:
            if (
                (action in {"trip_breaker", "close_breaker"} and self.active_domain != "electricity")
                or (action in {"throttle_pump", "restore_pump", "close_valve", "open_valve"} and self.active_domain != "water")
            ):
                raise ValueError(f"Control '{action}' is unavailable in the {self.active_domain} scenario.")
            if action == "trip_breaker":
                self.electricity_state["breaker_status"] = "TRIPPED"
                self.electricity_state["active_power_kw"] = 0.0
                self.electricity_state["current_a"] = 0.0
            elif action == "close_breaker":
                self.electricity_state["breaker_status"] = "CLOSED"
                self.electricity_state["active_power_kw"] = 52.0
            elif action == "throttle_pump":
                rpm = 800 if value is None else value
                if type(rpm) is not int or rpm < 0:
                    raise ValueError("Pump speed must be a nonnegative integer RPM.")
                try:
                    flow = round(rpm / 1450.0 * 115.0, 1)
                except OverflowError as exc:
                    raise ValueError("Pump speed is out of range.") from exc
                if self._pump_restore is None:
                    self._pump_restore = {key: self.water_state[key] for key in ("pump_rpm", "pump_status", "intake_flow_lps")}
                self._pump_override = dict(pump_rpm=rpm, pump_status="THROTTLED", intake_flow_lps=flow, pump_throttled=True)
                self.water_state.update(self._pump_override)
                self.water_state["pump_rpm"] = rpm
                self.water_state["intake_flow_lps"] = flow
            elif action == "restore_pump":
                # Restore the scenario operating point saved before manual intervention.
                if self._pump_restore is not None:
                    self.water_state.update(self._pump_restore)
                self.water_state["pump_throttled"] = False
                self._pump_restore = self._pump_override = None
            elif action == "close_valve":
                if self._valve_restore is None:
                    self._valve_restore = {key: self.water_state[key] for key in ("valve_open_pct", "flow_rate_lps")}
                self.water_state["valve_status"] = "CLOSED"
                self.water_state["valve_open_pct"] = 0.0
                self.water_state["flow_rate_lps"] = 0.0
            elif action == "open_valve":
                self.water_state["valve_status"] = "OPEN"
                if self._valve_restore is not None:
                    self.water_state.update(self._valve_restore)
                else:
                    self.water_state["valve_open_pct"] = 50.0
                self._valve_restore = None
            elif action == "pause":
                self.is_running = False
            elif action == "resume":
                self.is_running = True
            elif action == "reset":
                self.playback_step = 0
                self._reset_physical_states()

            else:
                raise ValueError(f"Unknown simulation control: {action}.")

            return self._snapshot()


simulation_engine = SimulationEngine()
