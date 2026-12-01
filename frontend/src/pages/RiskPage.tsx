import React, { useEffect, useState } from 'react';
import {
  Sliders,
  Calculator,
  ShieldAlert,
  HelpCircle,
  TrendingUp,
  Layers,
  ArrowRight
} from 'lucide-react';
import { api } from '../services/api';

export const RiskPage: React.FC = () => {
  const [summary, setSummary] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [findings, setFindings] = useState<any[]>([]);
  const [selectedFinding, setSelectedFinding] = useState('');
  const [detail, setDetail] = useState<any>(null);
  const [detailError, setDetailError] = useState('');

  // Interactive Calculator State
  const [calcImpact, setCalcImpact] = useState(80);
  const [calcExposure, setCalcExposure] = useState(60);
  const [calcExploit, setCalcExploit] = useState(90);
  const [calcCrit, setCalcCrit] = useState(85);
  const [calcDiff, setCalcDiff] = useState(40);

  useEffect(() => {
    api.getRiskSummary().then(setSummary).catch(console.error).finally(() => setLoading(false));
    api.getFindings().then(setFindings).catch(() => setDetailError('Could not load saved findings.'));
  }, []);

  useEffect(() => {
    let active = true;
    setDetail(null);
    if (!selectedFinding) return;
    setDetailError('');
    api.getFindingRisk(selectedFinding).then(value => { if (active) setDetail(value); })
      .catch(error => { if (active) setDetailError(error.message); });
    return () => { active = false; };
  }, [selectedFinding]);

  // Compute live formula in frontend
  const liveScore = Math.round(
    (0.30 * calcImpact + 0.25 * calcExposure + 0.20 * calcExploit + 0.15 * calcCrit + 0.10 * calcDiff) * 10
  ) / 10;

  const getSeverity = (score: number) => {
    if (score >= 80) return { label: 'Critical', color: 'text-red-400 bg-red-500/20 border-red-500/30' };
    if (score >= 60) return { label: 'High', color: 'text-amber-400 bg-amber-500/20 border-amber-500/30' };
    if (score >= 40) return { label: 'Medium', color: 'text-yellow-400 bg-yellow-500/20 border-yellow-500/30' };
    if (score >= 20) return { label: 'Low', color: 'text-blue-400 bg-blue-500/20 border-blue-500/30' };
    return { label: 'Informational', color: 'text-slate-400 bg-slate-500/20 border-slate-500/30' };
  };

  const currentSev = getSeverity(liveScore);

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="pb-4 border-b border-slate-800">
        <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
          <Sliders className="text-cyan-400" size={24} />
          <span>Risk Assessment & Mathematical Modeling</span>
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Transparent multi-factor OT risk scoring combining CVSS impact, network exposure, CISA exploitation, and asset criticality.
        </p>
      </div>

      {/* Formula Specification Card */}
      <div className="p-6 rounded-xl bg-[#0b1220] border border-cyan-500/30 shadow-lg">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
          <div>
            <span className="text-[10px] font-mono uppercase tracking-wider text-cyan-400 font-bold">Standard Formula</span>
            <div className="text-base font-extrabold text-white mt-1 font-mono">
              Risk Score = 0.30×Impact + 0.25×Exposure + 0.20×Exploitation + 0.15×Criticality + 0.10×Difficulty
            </div>
          </div>
          <div className="text-xs text-slate-400 font-mono">
            Normalized range: 0.0 — 100.0
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 mt-4 text-xs">
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
            <div className="text-slate-400">Impact (30%)</div>
            <div className="text-[11px] text-slate-500 mt-1">CVSS x 10, fixed hydraulic proxy 78, or ML score x 85</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
            <div className="text-slate-400">Exposure (25%)</div>
            <div className="text-[11px] text-slate-500 mt-1">Purdue Network Zone (L1, L2, L3, DMZ)</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
            <div className="text-slate-400">Exploitation (20%)</div>
            <div className="text-[11px] text-slate-500 mt-1">KEV/severity mapping or ML score/label heuristic; not proof of compromise</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
            <div className="text-slate-400">Criticality (15%)</div>
            <div className="text-[11px] text-slate-500 mt-1">Asset role in water supply or grid stability</div>
          </div>
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
            <div className="text-slate-400">Difficulty (10%)</div>
            <div className="text-[11px] text-slate-500 mt-1">Fixed defaults: CVE/hydraulic 40; ML 65</div>
          </div>
        </div>
      </div>

      {/* Interactive Risk Simulator & Factor Sliders */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <h2 className="text-sm font-bold text-white mb-2 flex items-center space-x-2">
            <Calculator size={16} className="text-cyan-400" />
            <span>Hypothetical Risk Simulator — does not change saved findings</span>
          </h2>
          <p className="text-xs text-slate-400 mb-6">
            Adjust contributing factors to simulate risk classification for hypothetical threat vectors.
          </p>

          <div className="space-y-4 text-xs">
            <div>
              <div className="flex justify-between text-slate-300 mb-1">
                <span>Impact (Weight: 30%)</span>
                <span className="font-mono font-bold text-cyan-400">{calcImpact} / 100</span>
              </div>
              <input
                type="range"
                min="0"
                max="100"
                value={calcImpact}
                onChange={(e) => setCalcImpact(parseInt(e.target.value))}
                className="w-full accent-cyan-400"
              />
            </div>

            <div>
              <div className="flex justify-between text-slate-300 mb-1">
                <span>Exposure (Weight: 25%)</span>
                <span className="font-mono font-bold text-cyan-400">{calcExposure} / 100</span>
              </div>
              <input
                type="range"
                min="0"
                max="100"
                value={calcExposure}
                onChange={(e) => setCalcExposure(parseInt(e.target.value))}
                className="w-full accent-cyan-400"
              />
            </div>

            <div>
              <div className="flex justify-between text-slate-300 mb-1">
                <span>Exploitation Evidence (Weight: 20%)</span>
                <span className="font-mono font-bold text-cyan-400">{calcExploit} / 100</span>
              </div>
              <input
                type="range"
                min="0"
                max="100"
                value={calcExploit}
                onChange={(e) => setCalcExploit(parseInt(e.target.value))}
                className="w-full accent-cyan-400"
              />
            </div>

            <div>
              <div className="flex justify-between text-slate-300 mb-1">
                <span>Asset Criticality (Weight: 15%)</span>
                <span className="font-mono font-bold text-cyan-400">{calcCrit} / 100</span>
              </div>
              <input
                type="range"
                min="0"
                max="100"
                value={calcCrit}
                onChange={(e) => setCalcCrit(parseInt(e.target.value))}
                className="w-full accent-cyan-400"
              />
            </div>

            <div>
              <div className="flex justify-between text-slate-300 mb-1">
                <span>Detection Difficulty (Weight: 10%)</span>
                <span className="font-mono font-bold text-cyan-400">{calcDiff} / 100</span>
              </div>
              <input
                type="range"
                min="0"
                max="100"
                value={calcDiff}
                onChange={(e) => setCalcDiff(parseInt(e.target.value))}
                className="w-full accent-cyan-400"
              />
            </div>
          </div>
        </div>

        {/* Live Calculation Output Card */}
        <div className="lg:col-span-1 p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md flex flex-col justify-between">
          <div>
            <h3 className="text-xs font-bold text-slate-400 uppercase tracking-wider mb-2">Simulated Outcome</h3>
            <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 text-center">
              <div className="text-xs text-slate-400">Composite Risk Score</div>
              <div className="text-4xl font-extrabold text-white my-2">{liveScore.toFixed(1)}</div>
              <span className={`inline-block px-3 py-1 text-xs font-bold rounded-full border ${currentSev.color}`}>
                {currentSev.label.toUpperCase()}
              </span>
            </div>

            <div className="mt-4 space-y-2 text-xs text-slate-400">
              <div className="font-semibold text-slate-300">Factor Contribution:</div>
              <div>• Impact: +{(0.30 * calcImpact).toFixed(1)} pts</div>
              <div>• Exposure: +{(0.25 * calcExposure).toFixed(1)} pts</div>
              <div>• Exploitation: +{(0.20 * calcExploit).toFixed(1)} pts</div>
              <div>• Criticality: +{(0.15 * calcCrit).toFixed(1)} pts</div>
              <div>• Difficulty: +{(0.10 * calcDiff).toFixed(1)} pts</div>
            </div>
          </div>

          <div className="p-3 rounded-lg bg-cyan-950/20 border border-cyan-800/40 text-[11px] text-cyan-300 mt-4">
            <strong>Safety Override Safeguard:</strong> The backend may raise a severity label to High for Critical assets, safety zones, or named ML incidents. The numeric score is unchanged. This hypothetical calculator shows numeric thresholds only.
          </div>
        </div>
      </div>

      <section className="p-5 rounded-xl bg-[#0b1220] border border-slate-800 space-y-3">
        <h2 className="text-sm font-bold text-white">Saved finding factor provenance</h2>
        <select aria-label="Select saved finding" className="w-full bg-slate-900 text-slate-200 text-xs p-2 rounded" value={selectedFinding} onChange={e => setSelectedFinding(e.target.value)}>
          <option value="">Choose an existing finding</option>
          {findings.map(f => <option key={f.id} value={f.id}>{f.id} — {f.title} ({f.risk_score})</option>)}
        </select>
        {detailError && <p role="alert" className="text-xs text-amber-300">{detailError}</p>}
        {detail && <>
          <p className="text-xs text-slate-300">{detail.provenance?.basis}</p>
          {detail.provenance?.current_inventory_context && <p className="text-xs text-slate-400">Current inventory (not an assessment-time snapshot): {detail.provenance.current_inventory_context.network_zone || 'Zone unknown'}; criticality {detail.provenance.current_inventory_context.criticality || 'unknown'}; domain {detail.provenance.current_inventory_context.domain}.</p>}
          {detail.provenance?.current_intelligence_context && <p className="text-xs text-amber-300">Current stored intelligence: CVSS {detail.provenance.current_intelligence_context.cvss_base_score ?? 'unknown'}; KEV flag {String(detail.provenance.current_intelligence_context.kev_flag)}. {detail.provenance.current_intelligence_context.provenance}. {detail.provenance.current_intelligence_context.note}</p>}
          <p className="text-xs text-slate-300">{detail.is_reconstructed ? `Stored score: ${detail.stored_finding_score}; hypothetical fallback: ${detail.total_risk_score}` : `Saved score: ${detail.total_risk_score} / 100 — ${detail.severity_label}`}</p>
          {detail.provenance?.historical_telemetry_attribution_unverified && <p className="text-xs text-amber-300">Historical ML finding: original telemetry attribution cannot be reproduced from retained evidence. This is not a fresh inference.</p>}
          {detail.provenance?.intelligence_note && <p className="text-xs text-amber-300">{detail.provenance.intelligence_note}</p>}
          <table className="w-full text-xs text-left text-slate-300"><thead><tr><th>Factor</th><th>Saved value</th><th>Weight</th><th>Contribution</th><th>Source / assumption</th></tr></thead><tbody>
            {detail.provenance?.factors?.map((f: any) => <tr key={f.factor} className="border-t border-slate-800"><td className="p-2">{f.factor}</td><td>{f.value}</td><td>{f.weight}</td><td>{f.contribution}</td><td className="p-2">{f.source}</td></tr>)}
          </tbody></table>
          <p className="text-xs text-slate-400">{detail.rationale}</p>
        </>}
      </section>
      {/* Top Database Assessed Findings by Risk Score */}
      <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
        <h2 className="text-sm font-bold text-white mb-3">Highest Risk Findings Currently Assessed</h2>
        <div className="space-y-2.5">
          {summary?.top_findings?.map((f: any) => (
            <div key={f.id} className="p-3.5 rounded-lg bg-slate-900/80 border border-slate-800 flex justify-between items-center text-xs">
              <div>
                <div className="flex items-center space-x-2">
                  <span className="font-mono font-bold text-cyan-400">{f.id}</span>
                  <span className="font-semibold text-slate-200">{f.title}</span>
                </div>
                <div className="text-[11px] text-slate-400 mt-0.5">
                  Category: {f.category} • Target: {f.asset_id || 'System-wide'}
                </div>
              </div>
              <div className="flex items-center space-x-3">
                <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                  f.severity === 'Critical' ? 'bg-red-500/20 text-red-400 border border-red-500/30' :
                  f.severity === 'High' ? 'bg-amber-500/20 text-amber-400 border border-amber-500/30' :
                  'bg-blue-500/20 text-blue-400 border border-blue-500/30'
                }`}>
                  {f.severity}
                </span>
                <span className="font-mono font-extrabold text-sm text-white">{f.risk_score?.toFixed(1)}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
