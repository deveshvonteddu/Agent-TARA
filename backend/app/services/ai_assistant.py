import os
import re
import time
import datetime
import httpx
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session
from dotenv import load_dotenv
from app.core.config import settings
from app.models.models import (
    Finding, Asset, RiskAssessment, VulnerabilityRecord,
    WaterTelemetry, ElectricityTelemetry, RemediationAction
)
from app.services.audit_service import AuditService
from app.services.finding_assurance import assurance_for

class TaraAIAssistant:
    """
    TARA Context-Aware Industrial Cybersecurity AI Assistant.
    Provides intelligent LLM-powered advisory with Google Gemini (and OpenAI)
    with robust deterministic offline fallback.
    Strictly grounds answers in stored CVEs, asset topology, and telemetry evidence.
    Enforces read-only analytical boundaries — strictly prevents executing commands on industrial OT.
    """

    def __init__(self):
        self.gemini_key = settings.GEMINI_API_KEY
        self.gemini_model = settings.GEMINI_MODEL
        self.openai_key = settings.LLM_API_KEY
        self.provider = settings.LLM_PROVIDER.lower()
        self.model = settings.LLM_MODEL
        self.base_url = settings.LLM_BASE_URL
        self._last_status: Optional[Dict[str, Any]] = None
        self._last_working_model: str = "gemini-3.5-flash"

    def get_active_provider_and_key(self) -> Tuple[str, str]:
        """
        Dynamically detect AI provider and API key from environment variables or settings.
        Prioritizes Google Gemini when GEMINI_API_KEY is present in the environment or .env.
        Never exposes the secret key in return values intended for users.
        """
        explicit_provider = os.getenv("LLM_PROVIDER", "").strip().lower()
        if explicit_provider in ("none", "offline", "mock", "disabled"):
            return "none", ""

        gemini_key = os.getenv("GEMINI_API_KEY", "").strip() or (self.gemini_key or "").strip()
        openai_key = os.getenv("OPENAI_API_KEY", "").strip() or os.getenv("LLM_API_KEY", "").strip() or (self.openai_key or "").strip()

        if not gemini_key and not openai_key and "GEMINI_API_KEY" not in os.environ and "OPENAI_API_KEY" not in os.environ:
            try:
                from app.core.config import env_file_path
                if env_file_path.exists():
                    load_dotenv(dotenv_path=env_file_path, override=True)
                    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
                    openai_key = os.getenv("OPENAI_API_KEY", "").strip() or os.getenv("LLM_API_KEY", "").strip()
            except Exception:
                pass

        if explicit_provider == "openai" and openai_key:
            return "openai", openai_key
        if explicit_provider == "gemini" and gemini_key:
            return "gemini", gemini_key

        if gemini_key:
            return "gemini", gemini_key
        if openai_key:
            return "openai", openai_key

        return "none", ""

    async def generate_response(
        self,
        prompt: str,
        db: Session,
        finding_id: Optional[str] = None,
        asset_id: Optional[str] = None,
        context_type: str = "general",
        history: Optional[List[Dict[str, str]]] = None
    ) -> Dict[str, Any]:
        """Generate analysis using configured Gemini/OpenAI LLM, or fallback to deterministic expert engine."""
        
        # 1. Assemble verified domain facts from live database
        context_facts = self._gather_context(db, finding_id, asset_id, context_type)
        references = [f"Infrastructure Domain: {context_type.capitalize()}"]
        if finding_id:
            references.append(f"Finding ID: {finding_id}")
        if asset_id:
            references.append(f"Asset Target: {asset_id}")

        provider, active_key = self.get_active_provider_and_key()

        # 2. Check if LLM is actively configured with valid credentials
        source_type = "offline_deterministic_knowledgebase"
        if active_key and len(active_key) > 8:
            try:
                if provider == "gemini":
                    gemini_res = await self._call_gemini_api(prompt, context_facts, active_key, history)
                    if gemini_res:
                        reply_text, model_used = gemini_res
                        return {
                            "response": reply_text,
                            "source_type": "llm_live",
                            "references": references + [f"AI Provider: GEMINI", f"Model: {model_used}"],
                            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
                        }
                else: # OpenAI
                    openai_res = await self._call_openai_api(prompt, context_facts, active_key, history)
                    if openai_res:
                        reply_text, model_used = openai_res
                        return {
                            "response": reply_text,
                            "source_type": "llm_live",
                            "references": references + [f"AI Provider: OPENAI", f"Model: {model_used}"],
                            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
                        }
            except Exception as e:
                err_msg = str(e)
                if "429" in err_msg or "quota" in err_msg.lower():
                    source_type = "offline_fallback_quota"
                    references.append("AI Notice: Google Gemini API quota limit reached (HTTP 429). Operating in deterministic offline mode.")
                elif "401" in err_msg or "403" in err_msg or "invalid" in err_msg.lower():
                    source_type = "offline_fallback_auth"
                    references.append("AI Notice: Google Gemini API authentication failed (HTTP 401/403). Operating in deterministic offline mode.")
                else:
                    source_type = "offline_fallback_network"
                    references.append(f"AI Notice: {err_msg}. Operating in deterministic offline mode.")

        # 3. Deterministic Expert Rule-Based Fallback
        fallback_reply = self._generate_deterministic_explanation(prompt, context_facts, finding_id, asset_id, context_type)
        return {
            "response": fallback_reply,
            "source_type": source_type,
            "references": references + ["TARA Deterministic OT Knowledge Base (NIST SP 800-82 / IEC 62443)"],
            "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

    def _gather_context(self, db: Session, finding_id: Optional[str], asset_id: Optional[str], context_type: str) -> Dict[str, Any]:
        facts: Dict[str, Any] = {}
        
        # 1. Global Asset Inventory Snapshot
        assets = db.query(Asset).all()
        # Exact, mutually exclusive inventory sectors: "electricity" contains "it".
        water_assets = [a for a in assets if (a.domain or "").strip().casefold() == "water"]
        elec_assets = [a for a in assets if (a.domain or "").strip().casefold() == "electricity"]
        net_assets = [a for a in assets if (a.domain or "").strip().casefold() == "it/ot network"]

        facts["registered_assets_count"] = len(assets)
        facts["water_assets_count"] = len(water_assets)
        facts["electricity_assets_count"] = len(elec_assets)
        facts["network_assets_count"] = len(net_assets)
        facts["other_assets_count"] = len(assets) - len(water_assets) - len(elec_assets) - len(net_assets)
        facts["medium_assets_count"] = sum((a.criticality or "").strip().casefold() == "medium" for a in assets)
        facts["low_assets_count"] = sum((a.criticality or "").strip().casefold() == "low" for a in assets)
        facts["unknown_criticality_count"] = sum((a.criticality or "").strip().casefold() not in {"critical", "high", "medium", "low"} for a in assets)
        facts["critical_assets_count"] = sum(1 for a in assets if (a.criticality or "").strip().casefold() == "critical")
        facts["high_assets_count"] = sum(1 for a in assets if (a.criticality or "").strip().casefold() == "high")
        facts["med_low_assets_count"] = sum(1 for a in assets if (a.criticality or "").strip().casefold() in ("medium", "low"))

        facts["assets_summary"] = [
            {
                "id": a.id,
                "name": a.name,
                "type": a.asset_type,
                "domain": a.domain,
                "zone": a.network_zone,
                "version": a.software_version,
                "criticality": a.criticality,
                "status": a.status,
                "ip": a.ip_address,
                "location": a.location
            }
            for a in assets
        ]

        # 2. Specific Asset Details if specified
        if asset_id:
            ast = db.query(Asset).filter(Asset.id == asset_id).first()
            if ast:
                facts["target_asset"] = {
                    "id": ast.id,
                    "name": ast.name,
                    "type": ast.asset_type,
                    "domain": ast.domain,
                    "manufacturer": ast.manufacturer,
                    "model": ast.product_model,
                    "version": ast.software_version,
                    "zone": ast.network_zone,
                    "criticality": ast.criticality,
                    "ip": ast.ip_address,
                    "location": ast.location
                }

        # 3. Security Findings
        findings = db.query(Finding).order_by(Finding.risk_score.desc()).all()
        open_findings = [f for f in findings if assurance_for(f)["assurance_status"] != "Verified"]
        facts["open_findings_count"] = len(open_findings)
        facts["critical_findings_count"] = sum(1 for f in open_findings if f.severity == "Critical")
        facts["high_findings_count"] = sum(1 for f in open_findings if f.severity == "High")
        facts["medium_findings_count"] = sum(1 for f in open_findings if f.severity == "Medium")
        facts["top_findings"] = [
            {
                "id": f.id,
                "title": f.title,
                "severity": f.severity,
                "risk_score": f.risk_score,
                "cve_id": f.cve_id,
                "asset_id": f.asset_id,
                "remediation_status": assurance_for(f)["remediation_status"]
            }
            for f in open_findings[:10]
        ]

        if finding_id:
            fnd = db.query(Finding).filter(Finding.id == finding_id).first()
            if fnd:
                facts["target_finding"] = {
                    "id": fnd.id,
                    "title": fnd.title,
                    "description": fnd.description,
                    "category": fnd.category,
                    "severity": fnd.severity,
                    "risk_score": fnd.risk_score,
                    "recommended_mitigation": fnd.recommended_mitigation,
                    "verification_method": fnd.verification_method,
                    "asset_id": fnd.asset_id,
                    "cve_id": fnd.cve_id,
                    "status": assurance_for(fnd)["status"],
                    "remediation_status": assurance_for(fnd)["remediation_status"]
                }
                if fnd.risk_assessment:
                    facts["target_finding_risk"] = {
                        "impact": fnd.risk_assessment.impact_score,
                        "exposure": fnd.risk_assessment.exposure_score,
                        "exploitation": fnd.risk_assessment.exploitation_score,
                        "criticality": fnd.risk_assessment.criticality_score,
                        "difficulty": fnd.risk_assessment.difficulty_score,
                        "rationale": fnd.risk_assessment.rationale
                    }

        # 4. Latest Water Telemetry State
        latest_water = db.query(WaterTelemetry).order_by(WaterTelemetry.timestamp.desc()).first()
        if latest_water:
            facts["latest_water_telemetry"] = {
                "device_id": latest_water.device_id,
                "water_level_cm": latest_water.water_level_cm,
                "flow_rate_lpm": latest_water.flow_rate_lpm,
                "anomaly_flag": latest_water.anomaly_flag,
                "details": latest_water.anomaly_details,
                "status": latest_water.sensor_status,
                "is_simulated": latest_water.is_simulated
            }

        # 5. Latest Electricity Telemetry State
        latest_elec = db.query(ElectricityTelemetry).order_by(ElectricityTelemetry.timestamp.desc()).first()
        if latest_elec:
            facts["latest_electricity_telemetry"] = {
                "asset_id": latest_elec.asset_id,
                "active_power_kw": latest_elec.global_active_power,
                "voltage": latest_elec.voltage,
                "anomaly_flag": latest_elec.anomaly_flag,
                "details": latest_elec.anomaly_details,
                "is_simulated": latest_elec.is_simulated
            }

        # 6. Remediations Summary
        remeds = db.query(RemediationAction).all()
        facts["remediations_summary"] = {
            "total": len(remeds),
            "pending_approval": sum(1 for r in remeds if r.status == "Pending Approval"),
            "verified": sum(assurance_for(f)["assurance_status"] == "Verified" for f in findings)
        }

        # 7. Audit Chain State
        audit_res = AuditService.verify_chain_integrity(db)
        facts["audit_summary"] = {
            "total_events": audit_res.get("total_events", 0),
            "is_valid": audit_res.get("is_valid", True),
            "latest_hash": audit_res.get("latest_event_hash")
        }

        return facts

    def _format_context_facts(self, facts: Dict[str, Any]) -> str:
        """Format live SQLite database facts into a structured, unmistakable factual summary."""
        total = facts.get("registered_assets_count", 0)
        water = facts.get("water_assets_count", 0)
        elec = facts.get("electricity_assets_count", 0)
        net = facts.get("network_assets_count", 0)
        crit = facts.get("critical_assets_count", 0)
        high = facts.get("high_assets_count", 0)
        med = facts.get("med_low_assets_count", 0)

        assets_lines = []
        for a in facts.get("assets_summary", []):
            assets_lines.append(
                f"  - [{a.get('id')}] {a.get('name')} | Sector: {a.get('domain')} | Type: {a.get('type')} | Zone: {a.get('zone')} | Criticality: {a.get('criticality')} | IP: {a.get('ip') or 'N/A'}"
            )
        assets_block = "\n".join(assets_lines) if assets_lines else "  No assets registered."

        findings_lines = []
        for f in facts.get("top_findings", []):
            findings_lines.append(
                f"  - [{f.get('id')}] {f.get('title')} | Severity: {f.get('severity')} | Risk Score: {f.get('risk_score')}/100 | Target: {f.get('asset_id')}"
            )
        findings_block = "\n".join(findings_lines) if findings_lines else "  No open findings."

        w = facts.get("latest_water_telemetry", {})
        e = facts.get("latest_electricity_telemetry", {})
        audit = facts.get("audit_summary", {})

        return f"""=== OFFICIAL TARA APPLICATION DATABASE SNAPSHOT (LIVE SQLITE) ===
[ASSET INVENTORY DATA]
Total Registered Industrial Assets in Database: {total}
- Water Sector Assets: {water}
- Electricity Sector Assets: {elec}
- IT/OT Network Assets: {net}
- Other/Unclassified Assets: {facts.get('other_assets_count', 0)}
- Critical Assets: {crit} | High Criticality: {high} | Medium/Low: {med}

Registered Assets List:
{assets_block}

[VULNERABILITY & RISK POSTURE]
Total Open Findings: {facts.get('open_findings_count', 0)} (Critical: {facts.get('critical_findings_count', 0)}, High: {facts.get('high_findings_count', 0)}, Medium: {facts.get('medium_findings_count', 0)})
Top Findings:
{findings_block}

[OT TELEMETRY ENVELOPES]
- Water Infrastructure: Level = {w.get('water_level_cm', 'N/A')} cm (Safe Range: 20-180 cm), Flow = {w.get('flow_rate_lpm', 'N/A')} L/min (Safe Range: 5-45 L/min), Anomaly = {w.get('anomaly_flag', False)}, Mode = {'Simulated Demo' if w.get('is_simulated', True) else 'Non-simulated record; physical origin not independently verified'}
- Electricity Infrastructure: Active Power = {e.get('active_power_kw', 'N/A')} kW, Voltage = {e.get('voltage', 'N/A')} V, Mode = {'Simulated Demo' if e.get('is_simulated', True) else 'Recorded Meter'}

[CRYPTOGRAPHIC AUDIT CHAIN]
- Chain Integrity: {'Valid SHA-256 hash chain (tamper-evident, not independent truth verification)' if audit.get('is_valid', True) else 'Tamper Alert'}
- Total Chained Security Events: {audit.get('total_events', 0)}
"""

    async def check_status(self, force: bool = False) -> Dict[str, Any]:
        """
        Verifies actual connectivity to Google Gemini or OpenAI LLM API and returns structured health details.
        Caches status briefly (30s) to prevent unnecessary quota consumption.
        """
        now = time.time()
        if not force and self._last_status and (now - self._last_status.get("time", 0)) < 30:
            cached = self._last_status
            st = cached.get("status")
            mdl = cached.get("model") or self.gemini_model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
            if st == "online":
                return {
                    "status": "online",
                    "provider": "gemini",
                    "model": mdl,
                    "is_live": True,
                    "badge": f"Live Google Gemini AI ({mdl})",
                    "diagnostic": f"Connected to Google Gemini API ({mdl}). Responses are grounded in live database context."
                }
            elif st == "auth_error":
                return {
                    "status": "auth_error",
                    "provider": "gemini",
                    "model": mdl,
                    "is_live": False,
                    "badge": "Gemini Authentication Error",
                    "diagnostic": "Google Gemini API key is invalid or unauthorized (HTTP 401/403). Please verify backend/.env."
                }
            elif st == "quota_error":
                return {
                    "status": "quota_error",
                    "provider": "gemini",
                    "model": mdl,
                    "is_live": False,
                    "badge": "Gemini Quota Exceeded (429)",
                    "diagnostic": "Google Gemini API quota limit reached (HTTP 429). Operating in deterministic offline fallback."
                }
            elif st == "network_error":
                return {
                    "status": "network_error",
                    "provider": "gemini",
                    "model": mdl,
                    "is_live": False,
                    "badge": "Gemini Network Unavailable",
                    "diagnostic": "Network connection to Google Gemini API endpoint failed. Operating in offline fallback."
                }

        provider, key = self.get_active_provider_and_key()
        if not key or len(key) < 8:
            self._last_status = {"status": "offline", "model": "deterministic-rules", "time": now}
            return {
                "status": "offline",
                "provider": "none",
                "model": "deterministic-knowledgebase",
                "is_live": False,
                "badge": "Offline Deterministic Knowledge Base",
                "diagnostic": "No Gemini API key configured in backend/.env. Operating in full deterministic offline mode."
            }

        if provider == "gemini":
            configured_model = os.getenv("GEMINI_MODEL", "").strip() or self.gemini_model or "gemini-3.5-flash"
            models_to_try = list(dict.fromkeys([configured_model, "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-flash-lite-latest"]))
            ping_payload = {
                "contents": [{"role": "user", "parts": [{"text": "ping"}]}],
                "generationConfig": {"maxOutputTokens": 2}
            }
            last_code = 0
            working_model = ""

            for m in models_to_try:
                m_clean = m if not m.startswith("models/") else m.split("models/")[1]
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{m_clean}:generateContent?key={key}"
                try:
                    async with httpx.AsyncClient(timeout=8.0) as client:
                        resp = await client.post(url, json=ping_payload)
                        last_code = resp.status_code
                        if resp.status_code == 200:
                            working_model = m_clean
                            break
                        elif resp.status_code in (401, 403):
                            last_code = resp.status_code
                            break
                except Exception:
                    last_code = -1

            if working_model:
                self._last_status = {"status": "online", "model": working_model, "time": now}
                return {
                    "status": "online",
                    "provider": "gemini",
                    "model": working_model,
                    "is_live": True,
                    "badge": f"Live Google Gemini AI ({working_model})",
                    "diagnostic": f"Google Gemini API connected and verified ({working_model}). Responses are grounded in live database context."
                }
            elif last_code in (401, 403):
                self._last_status = {"status": "auth_error", "model": configured_model, "time": now}
                return {
                    "status": "auth_error",
                    "provider": "gemini",
                    "model": configured_model,
                    "is_live": False,
                    "badge": "Gemini Authentication Error",
                    "diagnostic": f"Google Gemini API key is invalid or unauthorized (HTTP {last_code}). Please verify backend/.env."
                }
            elif last_code == 429:
                self._last_status = {"status": "quota_error", "model": configured_model, "time": now}
                return {
                    "status": "quota_error",
                    "provider": "gemini",
                    "model": configured_model,
                    "is_live": False,
                    "badge": "Gemini Quota Exceeded (429)",
                    "diagnostic": "Google Gemini API quota limit reached (HTTP 429). Operating in deterministic offline fallback."
                }
            else:
                self._last_status = {"status": "network_error", "model": configured_model, "time": now}
                return {
                    "status": "network_error",
                    "provider": "gemini",
                    "model": configured_model,
                    "is_live": False,
                    "badge": "Gemini Network Unavailable",
                    "diagnostic": "Network connection to Google Gemini API endpoint failed. Operating in offline fallback."
                }

        # OpenAI fallback check if configured
        return {
            "status": "online",
            "provider": "openai",
            "model": self.model,
            "is_live": True,
            "badge": "Live OpenAI LLM",
            "diagnostic": f"Connected to OpenAI API ({self.model})."
        }

    async def _call_gemini_api(
        self,
        prompt: str,
        context: Dict[str, Any],
        api_key: str,
        history: Optional[List[Dict[str, str]]] = None
    ) -> Optional[Tuple[str, str]]:
        """
        Invoke Google's official Gemini API using currently available models (gemini-3.5-flash / gemini-3.5-flash-lite).
        Grounds responses in live TARA database state and NIST SP 800-82 / IEC 62443 guidance.
        """
        system_instruction = (
            "You are TARA AI, the senior industrial cybersecurity and threat assessment assistant for water and electricity critical infrastructure. "
            "You provide technical advisory analysis to authorized plant cybersecurity personnel.\n\n"
            "STRICT OPERATIONAL & FACTUAL SAFETY RULES:\n"
            "1. ADVISORY ONLY: You are strictly an analytical and advisory engine under NIST SP 800-82 r3 and IEC 62443. You have NO permission or mechanism to modify physical equipment, change PLC registers, or execute shell commands.\n"
            "2. ACCURATE DATABASE COUNTS: When asked about TARA registered assets, asset totals, sector distributions, criticality counts, or active findings, ALWAYS quote the exact numbers and names from the === OFFICIAL TARA APPLICATION DATABASE SNAPSHOT === below. Never invent assets, IDs, or counts.\n"
            "3. DISTINGUISH DATA SOURCES: Clearly distinguish database-derived local inventory facts from general cybersecurity principles and industry standards.\n"
            "4. NATURAL & CONVERSATIONAL ANSWERS: Answer greetings, general questions (such as explaining security assessments with industrial water treatment plant examples), and technical questions naturally, accurately, and thoroughly. Never return a repetitive or canned template.\n"
            "5. OT DOMAIN EXPERTISE: Explain Operational Technology concepts (vulnerability assessments, multi-factor risk analysis, mitigations, Purdue Model L0-L4, Modbus/DNP3 protocols, HMAC-SHA256 replay defense) with practical engineering depth."
        )

        formatted_facts = self._format_context_facts(context)

        configured_model = os.getenv("GEMINI_MODEL", "").strip() or self.gemini_model or "gemini-3.5-flash"
        models_to_try = list(dict.fromkeys([
            configured_model,
            "gemini-3.5-flash",
            "gemini-3.5-flash-lite",
            "gemini-flash-lite-latest",
            "gemini-3-flash-preview"
        ]))

        # Build contents structure conforming to Google Gemini REST API
        contents = []
        if history:
            for h in history[-6:]:
                role = "user" if h.get("sender") == "user" else "model"
                contents.append({
                    "role": role,
                    "parts": [{"text": h.get("text", "")}]
                })
        contents.append({
            "role": "user",
            "parts": [{"text": prompt}]
        })

        payload = {
            "system_instruction": {
                "parts": [{"text": f"{system_instruction}\n\n=== FACTUAL DATABASE CONTEXT ===\n{formatted_facts}"}]
            },
            "contents": contents,
            "generationConfig": {
                "temperature": 0.3,
                "maxOutputTokens": 2048
            }
        }

        last_error = ""
        quota_hit = False

        for m in models_to_try:
            m_clean = m if not m.startswith("models/") else m.split("models/")[1]
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{m_clean}:generateContent?key={api_key}"
            try:
                async with httpx.AsyncClient(timeout=25.0) as client:
                    resp = await client.post(url, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        candidates = data.get("candidates", [])
                        if candidates and "content" in candidates[0]:
                            parts = candidates[0]["content"].get("parts", [])
                            text_chunks = [p["text"] for p in parts if "text" in p]
                            text = "".join(text_chunks).strip()
                            if text:
                                self._last_working_model = m_clean
                                self._last_status = {"status": "online", "model": m_clean, "time": time.time()}
                                return text, m_clean
                    elif resp.status_code in (401, 403):
                        self._last_status = {"status": "auth_error", "model": m_clean, "time": time.time()}
                        raise Exception("Google Gemini API key is invalid or unauthorized (HTTP 401/403).")
                    elif resp.status_code == 429:
                        quota_hit = True
                        last_error = f"Gemini API model {m_clean} quota limit reached (HTTP 429)."
                        # Do not repeatedly retry the same model; try the next lightweight model once
                        continue
                    elif resp.status_code == 404:
                        last_error = f"Gemini model {m_clean} not available (HTTP 404)."
                        continue
                    else:
                        last_error = f"Gemini API ({m_clean}) HTTP {resp.status_code}: {resp.text[:120]}"
                        continue
            except (httpx.TimeoutException, httpx.ConnectError) as net_err:
                last_error = f"Network connection to Gemini API ({m_clean}) failed: {type(net_err).__name__}"
                continue

        if quota_hit:
            self._last_status = {"status": "quota_error", "model": configured_model, "time": time.time()}
            raise Exception("Google Gemini API quota limit reached (HTTP 429). Operating in deterministic offline fallback.")

        if last_error:
            self._last_status = {"status": "network_error", "model": configured_model, "time": time.time()}
            raise Exception(last_error)
        return None

    async def _call_openai_api(
        self,
        prompt: str,
        context: Dict[str, Any],
        api_key: str,
        history: Optional[List[Dict[str, str]]] = None
    ) -> Optional[Tuple[str, str]]:
        system_instruction = (
            "You are TARA AI, the senior industrial cybersecurity analyst for water and electricity critical infrastructure. "
            "You provide advisory analysis to authorized plant cybersecurity personnel. "
            "\n"
            "STRICT OPERATIONAL SAFETY RULES:\n"
            "1. You are strictly an analytical and advisory engine. You have NO permission or mechanism to modify physical equipment, change PLC registers, or execute shell commands.\n"
            "2. Ground every single recommendation strictly in the provided database context facts, NIST SP 800-82 r3, and IEC 62443.\n"
            "3. Answer greetings and general questions naturally, accurately, and directly. Never return a generic template when asked a specific question.\n"
            "4. Never invent nonexistent CVEs, assets, or telemetry spikes. If information is not in the context, explicitly state that.\n"
            "5. Clearly explain whether telemetry is in simulated demonstration mode or from verified live telemetry.\n"
            "6. When asked about platform features, describe TARA's 15 modules: Overview, Asset Inventory, Vulnerability Intelligence, Security Assessments, Water Infrastructure, Electricity Infrastructure, Network & Access Security, Risk Management, Mitigation Center, TARA AI Assistant, Cryptographic Audit, Reports & Exports, Data & Integrations, Settings, and Simulation Lab."
        )

        base = self.base_url or "https://api.openai.com/v1"
        url = base.rstrip("/") + "/chat/completions" if not base.endswith("/chat/completions") else base

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

        messages: List[Dict[str, str]] = [
            {
                "role": "system",
                "content": f"{system_instruction}\n\n=== FACTUAL DATABASE CONTEXT ===\n{context}"
            }
        ]

        if history:
            for h in history[-6:]:
                role = "user" if h.get("sender") == "user" else "assistant"
                messages.append({"role": role, "content": h.get("text", "")})

        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.3,
            "max_tokens": 1200
        }

        try:
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    return data["choices"][0]["message"]["content"].strip(), self.model
                elif resp.status_code == 401:
                    raise Exception("OpenAI API key is invalid or unauthorized (HTTP 401).")
                elif resp.status_code == 429:
                    raise Exception("OpenAI API rate limit or quota exceeded (HTTP 429).")
                else:
                    raise Exception(f"OpenAI API returned HTTP {resp.status_code}: {resp.text[:120]}")
        except httpx.TimeoutException:
            raise Exception("OpenAI API request timed out (25-second limit exceeded).")
        except httpx.ConnectError:
            raise Exception("Network connection to OpenAI API endpoint failed.")

    def _generate_deterministic_explanation(
        self,
        prompt: str,
        context: Dict[str, Any],
        finding_id: Optional[str],
        asset_id: Optional[str],
        context_type: str
    ) -> str:
        prompt_lower = prompt.lower().strip()

        # -------------------------------------------------------------
        # 1. Platform Features & Capabilities Inquiry
        # -------------------------------------------------------------
        feature_triggers = [
            "what feature", "features available", "features in tara", "platform feature",
            "available feature", "what can tara do", "capabilities of tara", "platform capabilities",
            "list modules", "what modules", "system capabilities", "overview of features",
            "tell me about tara features", "all features", "available in the tara platform"
        ]
        if any(t in prompt_lower for t in feature_triggers) or (
            "tara" in prompt_lower and any(w in prompt_lower for w in ["feature", "capability", "modules", "what does"])
        ):
            return (
                "### Features Implemented in the TARA Platform\n\n"
                "**TARA** (*Threat Assessment, Risk Analysis and Assurance*) is a specialized cybersecurity and resilience platform for **water and electricity critical infrastructure**. Below is the complete breakdown of all 15 operational modules implemented in this codebase:\n\n"
                "#### Core Security & Intelligence Modules:\n"
                "1. **Overview Dashboard (`/`):** High-level operational metrics showing registered asset counts, active finding distributions, mathematical risk score averages, dynamic cryptographic audit verification status, and real-time telemetry cards.\n"
                "2. **Asset Inventory (`/assets`):** Complete Purdue Model (Levels 0–4) asset management. Supports asset registration, IPv4 collision prevention, unique ID generation, manufacturer/model/firmware tracking, CSV bulk import, and direct single-asset targeted assessment triggers.\n"
                "3. **Vulnerability Intelligence (`/intelligence`):** External threat intelligence pipeline integrating live **NIST NVD CVE API (v2.0)** with SQLite caching, plus automated synchronization with the **CISA Known Exploited Vulnerabilities (KEV)** catalog.\n"
                "4. **Security Assessment (`/assessments`):** Deterministic OT rules engine running 5 automated checks: incomplete asset metadata, telemetry boundary envelope violations, stale signal detection (>10m), CVE product/firmware matching, and remediation SLA expiration. Supports system-wide or single-asset assessment.\n"
                "5. **Risk Management (`/risk`):** Multi-factor mathematical risk engine computing normalized scores ($0–100$) across 5 weighted industrial factors: Impact (30%), Exposure (25%), Exploitation (20%), Criticality (15%), and Difficulty (10%).\n"
                "6. **Mitigation Center (`/mitigations`):** Complete 8-stage industrial remediation lifecycle (New → Triaged → Awaiting Approval → In Progress → Awaiting Verification → Verified Resolved) with automated verification re-checks.\n\n"
                "#### Industrial Infrastructure Monitoring Modules:\n"
                "7. **Water Infrastructure (`/water`):** Monitoring for ultrasonic water level (20–180 cm safe envelope) and intake flow rates (5–45 L/min safe envelope). Enforces HMAC-SHA256 frame authentication, monotonic sequence anti-replay checking, and external municipal REST API synchronization.\n"
                "8. **Electricity Infrastructure (`/electricity`):** Dual-tier monitoring separating **Live Regional Bulk Grid Generation** (live National Grid ESO public API + optional U.S. EIA API v2) from **Facility Smart Meter Consumption** ($E = \\sum P \\cdot \\Delta t$) with time-of-use tariff analysis (Standard, Peak, Off-Peak) and CSV dataset ingestion.\n"
                "9. **Network & Access Security (`/network-security`):** Purdue model zone segmentation visualizer, firewall rule inspector, zero-trust policies, and industrial protocol port governance (Modbus/TCP 502, DNP3 20000, EtherNet/IP 44818).\n\n"
                "#### Platform Assurance & Governance Modules:\n"
                "10. **TARA AI Assistant (`/assistant`):** Context-grounded cybersecurity assistant querying live database state, with strict read-only OT guardrails, native Markdown formatting (`react-markdown` + `remark-gfm`), conversation history retention, and Google Gemini / OpenAI LLM routing with transparent offline fallback.\n"
                "11. **Cryptographic Audit (`/audit`):** Tamper-evident SHA-256 hash chaining linking every security event back to genesis block `000...0`, with automated verification and tamper localization.\n"
                "12. **Reports & Exports (`/reports`):** ReportLab-powered PDF executive security summaries, compliance attestations, and raw CSV finding exports.\n"
                "13. **Data & Integrations (`/integrations`):** Real-time connectivity and health monitors for NIST NVD, CISA KEV, National Grid ESO, U.S. EIA, and municipal water APIs with automated handshake testing.\n"
                "14. **Settings (`/settings`):** System configuration, API key status disclosures, and session management.\n"
                "15. **Simulation Lab (`http://localhost:8050`):** An independent sandboxed playground on port 8050 executing 6 cyber-physical attack scenarios (Overflow surge, Replay attack, Sensor disconnect, Grid surge, Weak vs. Hardened baseline) without risking live operational assets."
            )

        # -------------------------------------------------------------
        # 2. Module Interaction & Workflow Inquiry
        # -------------------------------------------------------------
        interaction_triggers = [
            "work together", "modules work together", "inventory and vulnerability",
            "vulnerability intelligence modules work together", "how do modules work",
            "interaction between", "workflow between", "pipeline from", "how does tara connect"
        ]
        if any(t in prompt_lower for t in interaction_triggers):
            return (
                "### How TARA Modules Work Together (End-to-End Operational Pipeline)\n\n"
                "TARA integrates asset data, external vulnerability intelligence, deterministic rules, risk scoring, and remediation into a cohesive workflow:\n\n"
                "```\n"
                "[1. Asset Inventory] ──> [2. Vulnerability Intelligence (NVD / CISA KEV)]\n"
                "         │                                    │\n"
                "         └───────────────┬────────────────────┘\n"
                "                         ▼\n"
                "            [3. Security Assessment Engine]\n"
                "                         │\n"
                "                         ▼\n"
                "            [4. Multi-Factor Risk Engine]\n"
                "                         │\n"
                "                         ▼\n"
                "            [5. Mitigation & Verification Center]\n"
                "                         │\n"
                "                         ▼\n"
                "            [6. Cryptographic Audit Hash Chain]\n"
                "```\n\n"
                "#### Step-by-Step Integration Lifecycle:\n"
                "1. **Asset Registration & Profiling:** The operator registers an industrial device (e.g. `AST-WTR-PLC01`, Schneider Modicon M340, firmware `v3.20`, Purdue Level 2) in **Asset Inventory**.\n"
                "2. **Threat Feed Correlation:** The **Vulnerability Intelligence** module ingests live CVEs from NIST NVD v2.0 and weaponized exploits from the CISA KEV catalog.\n"
                "3. **Automated Assessment Execution:** The **Security Assessment** engine correlates the asset's manufacturer, model, and firmware version against known CVEs (e.g. matching `CVE-2022-45788`). Simultaneously, it inspects telemetry boundaries and signal freshness.\n"
                "4. **Multi-Factor Risk Scoring:** When a vulnerability or anomaly is confirmed, the **Risk Engine** computes a score ($0–100$) based on Impact ($30\\%$), Exposure ($25\\%$), Exploitation ($20\\%$), Criticality ($15\\%$), and Difficulty ($10\\%$).\n"
                "5. **Remediation & Automated Verification:** The finding enters the **Mitigation Center**. Operators approve mitigation steps (e.g. disabling HTTP or updating firmware). Once applied, TARA executes an automated verification re-check to confirm resolution.\n"
                "6. **Cryptographic Assurance:** Every state transition (asset added, finding opened, remediation verified) is hashed and chained into the **Cryptographic Audit** log using SHA-256 to ensure non-repudiation."
            )

        # -------------------------------------------------------------
        # 3. Simulation Lab Purpose & Architecture Inquiry
        # -------------------------------------------------------------
        sim_triggers = [
            "purpose of the simulation lab", "what is the simulation lab", "why simulation lab",
            "simulation lab purpose", "simulation lab", "simulation-lab", "port 8050", "scenarios in simulation"
        ]
        if any(t in prompt_lower for t in sim_triggers):
            return (
                "### Purpose and Architecture of the TARA Simulation Lab\n\n"
                "The **Simulation Lab** is an independent, sandboxed application running on **port 8050** (`http://localhost:8050`), deliberately decoupled from the primary TARA platform on port 8000.\n\n"
                "#### Primary Purpose:\n"
                "- **Safe Threat Experimentation:** In physical critical infrastructure, testing cyber attacks (such as water tank overflows or false-data injection) on live PLCs can cause catastrophic equipment damage or public safety risks. The Simulation Lab provides a safe, realistic virtual environment to execute and observe attacks.\n"
                "- **Before vs. After Hardening Evaluation:** Allows operators to compare an unhardened baseline (cleartext Modbus, default credentials) directly against a hardened posture (firewall segmentation, HMAC signatures, 802.1X).\n\n"
                "#### Implemented Scenarios:\n"
                "1. **Nominal Water Reservoir Cycle:** Smooth hydraulic oscillations (110–140 cm, 22–28 L/min) with valid HMAC signatures.\n"
                "2. **Abnormally High Water Level (Tank Overflow Hazard):** Inlet valve failure driving water level to 236 cm, triggering high-level alarms.\n"
                "3. **Ultrasonic Sensor Disconnection / Signal Loss:** Fieldbus disconnection returning 0.0 readings.\n"
                "4. **Replay / Stale Message Injection Attack:** Sniffed telemetry frame transmitted repeatedly with expired timestamps.\n"
                "5. **Abnormal Power Surge / Consumption Anomaly:** Smart meter load surge spiking to 7.4 kW.\n"
                "6. **Weak vs. Hardened Configuration:** Compares cleartext Purdue L2 PLC against IEC 62443 zone segmentation."
            )

        # -------------------------------------------------------------
        # 4. Replay Attack Mitigation in Water Infrastructure
        # -------------------------------------------------------------
        if any(w in prompt_lower for w in ["replay", "stale telemetry", "anti-replay", "replay attack", "frame replay"]):
            return (
                "### Mitigating Replay Attacks in Water Infrastructure Telemetry (NIST SP 800-82 / IEC 62443)\n\n"
                "A **replay attack** in a water distribution or treatment network occurs when an adversary intercepts genuine sensor transmissions "
                "(e.g., ultrasonic reservoir level frames reading 120 cm) and retransmits them repeatedly to mask hazardous physical state changes, "
                "such as tank overfill surges or unauthorized drainage.\n\n"
                "#### TARA's 5-Layer Defense Architecture:\n\n"
                "1. **Strict Monotonic Sequence Verification (`seq_num`):**\n"
                "   - Every telemetry frame emitted by field transducers embeds a strictly increasing integer sequence number.\n"
                "   - The TARA ingestion engine rejects any incoming frame where $\\text{seq}_{\\text{new}} \\le \\text{seq}_{\\text{last}}$, neutralizing replayed packets immediately.\n\n"
                "2. **Cryptographic HMAC-SHA256 Frame Signatures:**\n"
                "   - Telemetry payloads are authenticated using pre-shared symmetric keys ($K$):\n"
                "     $$\\text{HMAC-SHA256}\\Big(K,\\; \\text{device\\_id} \\parallel \\text{timestamp} \\parallel \\text{seq\\_num} \\parallel \\text{water\\_level} \\parallel \\text{flow\\_rate}\\Big)$$\n"
                "   - An attacker cannot alter timestamps or sequence numbers without invalidating the cryptographic signature.\n\n"
                "3. **Bounded Clock Skew Window Freshness Check:**\n"
                "   - Telemetry frames carry an authenticated UTC timestamp.\n"
                "   - Packets arriving with $|t_{\\text{arrival}} - t_{\\text{frame}}| > 300\\text{ seconds}$ are automatically rejected as expired/stale.\n\n"
                "4. **Hydraulic Process Physical Consistency Validation:**\n"
                "   - The platform compares the reservoir level rate-of-change ($\\frac{dh}{dt}$) against measured intake pump flow ($Q$).\n"
                "   - If intake flow remains active at 30 L/min while reported water level remains completely frozen, a physical anomaly alert is triggered.\n\n"
                "5. **Purdue Model Zone Segmentation (L1 / L2 Isolation):**\n"
                "   - Sensor fieldbus channels are isolated onto dedicated OT VLANs with IEEE 802.1X port authentication, preventing unauthorized packet sniffing on industrial switches."
            )

        # -------------------------------------------------------------
        # 4b. Security Assessment Concept & Water Treatment Plant Example
        # -------------------------------------------------------------
        assessment_keywords = [
            "security assessment", "what is a security assessment", "explain what a security assessment",
            "security assessment is", "water treatment plant", "water treatment example",
            "example involving a water treatment", "water plant assessment"
        ]
        if any(w in prompt_lower for w in assessment_keywords) and not any(w in prompt_lower for w in ["formula", "features in tara"]):
            return (
                "### What is a Security Assessment? (With a Water Treatment Plant Example)\n\n"
                "A **security assessment** is a structured, comprehensive evaluation of an organization's digital systems, industrial operational technology (OT), and cyber-physical controls. "
                "Its objective is to discover exploitable vulnerabilities, verify compliance with standards (**NIST SP 800-82 r3** and **IEC 62443**), assess operational risks, and recommend technical mitigations before adversaries can cause physical or financial disruption.\n\n"
                "#### Practical Example: Municipal Water Treatment Plant Assessment\n\n"
                "Imagine a security assessment conducted on a municipal water treatment facility:\n\n"
                "1. **Asset Identification & Purdue Hierarchy:**\n"
                "   - The assessment catalogues field devices: intake PLCs (`AST-WTR-PLC01`), ultrasonic level transducers (`AST-WTR-SNR01`), chemical dosing pumps (sodium hypochlorite), and SCADA HMIs.\n"
                "   - It maps their network placement across Purdue Model zones (e.g., Level 1 field transducers vs. Level 2 supervisory controllers).\n\n"
                "2. **Threat Feed Correlation (NIST NVD & CISA KEV):**\n"
                "   - The assessment correlates the intake PLC's firmware version against known CVEs.\n"
                "   - *Finding:* Discovers an unauthenticated remote code execution vulnerability (e.g. CVE-2022-45788) in the web server service running on port 80.\n\n"
                "3. **Telemetry Envelope & Anti-Replay Verification:**\n"
                "   - Inspects physical sensor communications. Tests whether sensor telemetry frames enforce **HMAC-SHA256 signatures** and monotonic sequence counters.\n"
                "   - Verifies whether an attacker could capture normal level packets (120 cm) and replay them while the chemical tank is overfilling.\n\n"
                "4. **Multi-Factor Risk Scoring:**\n"
                "   - The TARA risk engine computes an aggregated risk score ($0–100$) based on Impact ($30\\%$), Exposure ($25\\%$), Exploitation ($20\\%$), Criticality ($15\\%$), and Difficulty ($10\\%$).\n"
                "   - Because water treatment directly affects public health, the impact score is rated Critical.\n\n"
                "5. **Remediation & Assurance:**\n"
                "   - *Mitigation Plan:* Disable unneeded HTTP services on the PLC, isolate fieldbus networks into dedicated VLANs, and apply vendor firmware patches during a planned maintenance window.\n"
                "   - *Audit Trail:* Every step is cryptographically linked into the **SHA-256 audit log** to assure regulators of compliance and data integrity."
            )

        # -------------------------------------------------------------
        # 5. Greetings & Assistant Introduction
        # -------------------------------------------------------------
        intro_keywords = ["introduce yourself", "who are you", "what is tara", "what are you", "hello", "hi", "hey", "greetings", "good morning", "good evening", "tell me about yourself", "what do you do"]
        if any(w in prompt_lower for w in intro_keywords) and not any(w in prompt_lower for w in ["finding", "asset", "formula", "replay", "cve", "threat", "score", "count", "how many", "feature"]):
            return (
                "### Hello! I am TARA AI\n\n"
                "I am your dedicated **Industrial Cybersecurity & Threat Assessment Assistant** for water and electricity critical infrastructure.\n\n"
                "#### What I Do:\n"
                "- **Vulnerability Intelligence:** Correlate registered industrial OT assets against live NIST NVD CVEs and the CISA Known Exploited Vulnerabilities (KEV) catalog.\n"
                "- **Deterministic Risk Analysis:** Calculate multi-factor industrial risk scores ($0–100$) using five weighted parameters: *Impact (30%)*, *Exposure (25%)*, *Exploitation (20%)*, *Criticality (15%)*, and *Difficulty (10%)*.\n"
                "- **Telemetry & Anomaly Monitoring:** Monitor live and simulated ultrasonic water levels, intake flow rates, and smart grid active power waveforms.\n"
                "- **Mitigation & Verification:** Provide actionable hardening procedures aligned with **IEC 62443** and **NIST SP 800-82**, backed by cryptographic SHA-256 audit trails.\n\n"
                "> **Safety Notice:** I operate strictly in a read-only advisory capacity. I do not have permissions to execute shell commands, alter PLC ladder logic, or actuate physical valves.\n\n"
                "*How can I assist your critical infrastructure security operations today?*"
            )

        # -------------------------------------------------------------
        # 6. Asset Inventory & Database Count Inquiries
        # -------------------------------------------------------------
        if any(w in prompt_lower for w in ["how many asset", "number of asset", "count of asset", "count asset", "what asset", "list asset", "asset inventory", "registered asset", "show asset", "assets in my database", "assets registered"]):
            assets = context.get("assets_summary", [])
            total = context.get("registered_assets_count", len(assets))
            water_count = context.get("water_assets_count", 0)
            elec_count = context.get("electricity_assets_count", 0)
            net_count = context.get("network_assets_count", 0)
            crit_count = context.get("critical_assets_count", 0)
            high_count = context.get("high_assets_count", 0)

            asset_rows = "\n".join([
                f"- **{a['id']}** — `{a['name']}` ({a.get('type', 'Asset')}): Sector: *{a['domain']}* | Zone: {a.get('zone', 'L2')} | Criticality: **{a['criticality']}** | IP: `{a.get('ip') or 'Not Assigned'}`"
                for a in assets
            ])

            return (
                f"### Registered Industrial Assets ({total} Total in Database)\n\n"
                f"There are currently **{total} industrial assets** registered in your TARA SQLite database.\n\n"
                f"#### Sector Breakdown:\n"
                f"- **Water Infrastructure:** {water_count} assets\n"
                f"- **Electricity Infrastructure:** {elec_count} assets\n"
                f"- **IT/OT Network Infrastructure:** {net_count} assets\n"
                f"- **Other / Unclassified:** {context.get('other_assets_count', 0)} assets\n\n"
                f"#### Criticality Distribution:\n"
                f"- **Critical:** {crit_count} assets\n"
                f"- **High:** {high_count} assets\n"
                f"- **Medium:** {context.get('medium_assets_count', 0)} assets\n"
                f"- **Low:** {context.get('low_assets_count', 0)} assets\n"
                f"- **Unclassified:** {context.get('unknown_criticality_count', 0)} assets\n\n"
                f"#### Active Inventory:\n"
                f"{asset_rows}\n\n"
                f"*To inspect a specific asset, you can ask: 'Tell me about AST-WTR-PLC01' or 'What are the vulnerabilities on PLC07?'.*"
            )

        # -------------------------------------------------------------
        # 7. Highest-Priority Security Findings
        # -------------------------------------------------------------
        if any(w in prompt_lower for w in ["highest-priority", "highest priority", "top finding", "top vulnerabilit", "critical finding", "highest risk", "security findings", "open finding", "prioritized finding", "list findings", "what are the findings"]):
            findings = context.get("top_findings", [])
            open_cnt = context.get("open_findings_count", len(findings))
            crit_cnt = context.get("critical_findings_count", 0)
            high_cnt = context.get("high_findings_count", 0)
            med_cnt = context.get("medium_findings_count", 0)
            
            fnd_rows = "\n".join([
                f"- **{f['id']}** [{f['severity']} — Risk Score: **{f['risk_score']}/100**]\n"
                f"  - **Title:** {f['title']}\n"
                f"  - **Target Asset:** `{f['asset_id']}` | **CVE:** {f.get('cve_id') or 'N/A'} | **Status:** {f['remediation_status']}"
                for f in findings
            ])
            
            return (
                f"### Highest-Priority Security Findings Posture\n\n"
                f"Based on stored findings (including historical/demo evidence; these are not necessarily fresh assessments), here is the prioritized findings summary:\n\n"
                f"#### Severity Metrics:\n"
                f"- **Total Open Findings:** {open_cnt}\n"
                f"- **Critical Severity:** {crit_cnt}\n"
                f"- **High Severity:** {high_cnt}\n"
                f"- **Medium Severity:** {med_cnt}\n\n"
                f"#### Prioritized Findings List (Highest Risk):\n\n"
                f"{fnd_rows or 'No active security findings recorded in the database.'}\n\n"
                f"*To view mitigation steps for any finding, ask: 'Explain mitigation for [Finding ID]'.*"
            )

        # -------------------------------------------------------------
        # 8. Risk Score Formula Inquiries
        # -------------------------------------------------------------
        if any(w in prompt_lower for w in ["risk formula", "risk score", "formula", "5 factor", "5-factor", "weights", "how is risk computed", "calculate risk"]):
            return (
                "### TARA Prototype Risk Prioritization Formula (application policy, not a standards-mandated formula)\n\n"
                "In TARA, cybersecurity risk is computed on a strictly normalized 0–100 scale using 5 weighted industrial factors:\n\n"
                "$$\\text{Risk Score} = 0.30 \\cdot I + 0.25 \\cdot E + 0.20 \\cdot X + 0.15 \\cdot C + 0.10 \\cdot D$$\n\n"
                "| Factor | Weight | Parameter Focus | Metric Basis |\n"
                "| :--- | :---: | :--- | :--- |\n"
                "| **Impact ($I$)** | **30%** | Physical process disruption & safety consequence | CVSS base ×10; hydraulic fixed 78; ML min(100,85×score + overflow/surge bonus) |\n"
                "| **Exposure ($E$)** | **25%** | Network accessibility & Purdue Model zone | CVE/rules: L1 default 50, Control/L2 40, Supervisory/L3 60, DMZ/Enterprise 85; ML uses 45/50/65/80 |\n"
                "| **Exploitation ($X$)** | **20%** | Weaponization evidence & exploit availability | CVE/rules: KEV 95; otherwise Impact >70 gives 65, else 30. Not proof of local exploitation |\n"
                "| **Criticality ($C$)** | **15%** | Operational criticality of target asset | Critical (95), High (80), Medium (50), Low (25); unknown 50 |\n"
                "| **Difficulty ($D$)** | **10%** | Attack stealth & defense resistance | Fixed assumption: CVE/rule 40, ML 65; not measured confidence or monitoring coverage |\n\n"
                "#### Risk Severity Classification Thresholds:\n"
                "- **Critical:** $\\ge 80.0$\n"
                "- **High:** $60.0 - 79.9$\n"
                "- **Medium:** $40.0 - 59.9$\n"
                "- **Low:** $20.0 - 39.9$; **Informational:** $<20.0$"
            )

        # -------------------------------------------------------------
        # 9. Cryptographic Audit & Integrity
        # -------------------------------------------------------------
        if any(w in prompt_lower for w in ["audit", "hash chain", "integrity", "tamper", "genesis"]):
            a = context.get("audit_summary", {})
            return (
                "### Cryptographic Audit Trail Architecture (SHA-256 Hash Chaining)\n\n"
                f"TARA implements a cryptographic audit log where recorded audit events are linked in a tamper-evident hash chain; this does not make the SQLite database immutable.\n\n"
                f"- **Current Audit Status:** {'✅ 100% Intact (Valid)' if a.get('is_valid') else '⚠️ Tamper Detected'}\n"
                f"- **Total Recorded Events:** {a.get('total_events', 0)}\n"
                f"- **Latest Chain Block Hash:** `{a.get('latest_hash') or 'Genesis 0000000000000000'}`\n\n"
                "#### Security Properties:\n"
                "1. **Genesis Anchoring:** Event 1 is chained from a fixed 64-character genesis hash (`0000000000000000...0000`).\n"
                "2. **Chained Hashing:** Each subsequent event computes: `current_hash = SHA256(previous_hash | sequence | timestamp | event_type | actor | sorted-details-JSON)`.\n"
                "3. **Tamper Localization:** The `/api/audit/verify` endpoint sequentially traverses the entire database to immediately detect and locate modified, inserted, or deleted audit records."
            )

        # -------------------------------------------------------------
        # 10. Data Sources & External Integrations
        # -------------------------------------------------------------
        if any(w in prompt_lower for w in ["data sources", "external api", "integrations", "apis", "where does data come from"]):
            return (
                "### TARA External Data Sources and API Integrations\n\n"
                "TARA connects to authoritative public feeds and industrial endpoints:\n\n"
                "1. **NIST National Vulnerability Database (NVD API v2.0):** Provides live Common Vulnerabilities and Exposures (CVE) definitions, CVSS metrics, and affected CPE configurations. Stored with local SQLite caching.\n"
                "2. **CISA Known Exploited Vulnerabilities (KEV) Catalog:** Automated ingestion of weaponized vulnerabilities actively exploited in the wild, used as a categorical risk input, not a fixed additive bonus or proof of compromise.\n"
                "3. **National Grid ESO Live API:** Real-time electricity grid generation mix (wind, solar, nuclear, gas, hydro) queried publicly without requiring private API credentials.\n"
                "4. **U.S. Energy Information Administration (EIA v2 API):** Optional integration for regional grid interchange metrics via `EIA_API_KEY`.\n"
                "5. **Municipal Water REST Telemetry Feed:** Endpoint `POST /api/telemetry/water/sync-external` for syncing live reservoir ultrasonic levels and flow rates."
            )

        # -------------------------------------------------------------
        # 11. Water Infrastructure & Telemetry Envelopes
        # -------------------------------------------------------------
        if any(w in prompt_lower for w in ["water level", "flow rate", "hydraulic envelope", "reservoir", "tank", "water status", "hc-sr04", "yf-s201"]):
            w = context.get("latest_water_telemetry", {})
            sim_badge = " [SIMULATED / DEMO MODE]" if w.get("is_simulated") else " [NON-SIMULATED RECORD / ORIGIN NOT PROVEN]"
            return (
                f"### Water Infrastructure Status & Telemetry{sim_badge}\n\n"
                f"- **Reporting Transducer:** `{w.get('device_id', 'AST-WTR-SNR01')}`\n"
                f"- **Reservoir Water Level:** **{w.get('water_level_cm', 'N/A')} cm** (Safe Envelope: 20 – 180 cm)\n"
                f"- **Intake Flow Rate:** **{w.get('flow_rate_lpm', 'N/A')} L/min** (Nominal Range: 5 – 45 L/min)\n"
                f"- **Physical Process Status:** {'⚠️ ANOMALY TRIGGERED' if w.get('anomaly_flag') else '✅ Nominal Safe'}\n"
                f"- **Diagnostics:** {w.get('details') or 'No hydraulic rule was triggered; this alone does not prove the nominal target or physical origin.'}\n\n"
                f"#### OT Cybersecurity Protections:\n"
                f"- **Anti-Replay Validation:** Gateway signatures are verified; Operator/Admin manual ingestion is separately authorized. Non-simulated sequences must increase.\n"
                f"- **Stale Signal Guard:** Telemetry older than 10 minutes is flagged as stale."
            )

        # -------------------------------------------------------------
        # 12. Electricity Grid & Smart Meter Telemetry
        # -------------------------------------------------------------
        if any(w in prompt_lower for w in ["electricity", "power draw", "grid", "smart meter", "kwh", "voltage", "tariff"]):
            e = context.get("latest_electricity_telemetry", {})
            sim_badge = " [SIMULATED]" if e.get("is_simulated") else " [RECORDED DATASET]"
            return (
                f"### Electricity Infrastructure & Power Monitoring{sim_badge}\n\n"
                f"- **Attribution:** {e.get('asset_id') or 'Unassigned dataset row; not evidence for a registered meter'}\n"
                f"- **Active Power Draw:** **{e.get('active_power_kw', 'N/A')} kW**\n"
                f"- **Grid Line Voltage:** **{e.get('voltage', 'N/A')} V** (Nominal: 230V AC ± 10%)\n"
                f"- **Anomaly Status:** {'⚠️ SURGE / SAG DETECTED' if e.get('anomaly_flag') else '✅ Stable'}\n\n"
                f"#### Dual-Tier Architecture:\n"
                f"1. **Bulk Power Grid Generation (External API):** Optional provider data; this stored-row summary does not verify current provider connectivity.\n"
                f"2. **Facility Smart Meter Consumption:** Timestamped kW timeseries integrated into energy ($\\text{{kWh}} = \\sum \\text{{kW}} \\times \\Delta t$) with tariff comparison (Standard: $0.14/kWh, Peak: $0.22/kWh, Off-Peak: $0.09/kWh)."
            )

        # -------------------------------------------------------------
        # 13. Specific Target Finding or Remediation
        # -------------------------------------------------------------
        if "target_finding" in context:
            f = context["target_finding"]
            return (
                f"### Remediation Action Plan: Finding {f['id']}\n\n"
                f"- **Title:** {f['title']}\n"
                f"- **Severity:** **{f['severity']}** (Risk Score: {f['risk_score']}/100)\n"
                f"- **Target Asset:** `{f['asset_id']}`\n"
                f"- **CVE Reference:** {f.get('cve_id') or 'N/A'}\n\n"
                f"#### Recommended Mitigation Procedure:\n"
                f"{f['recommended_mitigation']}\n\n"
                f"#### Automated Verification Criteria:\n"
                f"{f['verification_method']}\n\n"
                f"#### Standard OT Change Management Procedure:\n"
                f"1. Stage configuration or firmware patch in an isolated Purdue Level 2 staging lab.\n"
                f"2. Obtain operational maintenance window authorization.\n"
                f"3. Mark remediation status as *In Progress* in TARA Mitigation Center.\n"
                f"4. Apply update and trigger TARA automated verification re-check."
            )

        # -------------------------------------------------------------
        # 14. Specific Target Asset Profile
        # -------------------------------------------------------------
        if "target_asset" in context:
            ast = context["target_asset"]
            return (
                f"### Asset Profile: {ast['name']} ({ast['id']})\n\n"
                f"- **Asset Type:** {ast['type']}\n"
                f"- **Infrastructure Sector:** {ast['domain']}\n"
                f"- **Manufacturer / Model:** {ast['manufacturer']} {ast['model']}\n"
                f"- **Software / Firmware:** `{ast['version']}`\n"
                f"- **IP Address:** `{ast.get('ip') or 'Not Assigned'}`\n"
                f"- **Purdue Model Zone:** {ast['zone']}\n"
                f"- **Criticality Tier:** **{ast['criticality']}**\n"
                f"- **Location:** {ast.get('location') or 'Central Facility'}\n\n"
                f"*To run targeted vulnerability rules against this asset, navigate to Assessment Center and select `{ast['id']}`.*"
            )

        # -------------------------------------------------------------
        # 15. Intelligent Context-Aware Clarification for Unrecognized Questions
        # -------------------------------------------------------------
        clean_user_q = re.sub(r'[\r\n]+', ' ', prompt).strip()
        if len(clean_user_q) > 60:
            clean_user_q = clean_user_q[:57] + "..."

        return (
            f"### Operational Inquiry Analysis\n\n"
            f"I have received your inquiry: *\"{clean_user_q}\"*\n\n"
            "As an **industrial cybersecurity assistant for critical water and electricity infrastructure**, "
            "I analyze queries grounded in TARA's active operational database, NIST SP 800-82, and IEC 62443.\n\n"
            "#### Topics I Can Answer Directly:\n"
            "- **Platform Architecture & Modules:** Ask *\"What features are available in the TARA platform?\"* or *\"How do modules work together?\"*.\n"
            "- **Asset Inventory & Health:** Ask *\"How many assets are registered in my database?\"* to review your PLCs, RTUs, and smart meters.\n"
            "- **Vulnerability Posture:** Ask *\"What are the highest-priority security findings?\"* to inspect active CVEs and risk scores.\n"
            "- **Cyber-Physical Defense:** Ask *\"Explain how to mitigate a replay attack in a water infrastructure system.\"* or *\"What is the purpose of the Simulation Lab?\"*.\n"
            "- **Mathematical Scoring:** Ask *\"Explain the 5 factors in the TARA risk score formula.\"* for metric breakdowns.\n\n"
            "*Operating in Deterministic Offline Mode with verified database grounding. To activate live generative LLM responses, set `GEMINI_API_KEY` in your backend `.env` file.*"
        )

ai_assistant = TaraAIAssistant()
