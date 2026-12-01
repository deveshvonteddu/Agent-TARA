import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  AlertTriangle,
  Play,
  Filter,
  ShieldAlert,
  ArrowRight,
  RefreshCw,
  FileText,
  Activity,
  Layers
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';

export const AssessmentsPage: React.FC = () => {
  const [findings, setFindings] = useState<any[]>([]);
  const [assets, setAssets] = useState<any[]>([]);
  const [targetAssetId, setTargetAssetId] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [runMessage, setRunMessage] = useState<string | null>(null);
  const [sevFilter, setSevFilter] = useState('');
  const [catFilter, setCatFilter] = useState('');
  const [selectedFinding, setSelectedFinding] = useState<any>(null);
  const navigate = useNavigate();

  const loadFindings = async () => {
    try {
      setLoading(true);
      const [res, assetList] = await Promise.all([
        api.getFindings({
          severity: sevFilter || undefined,
          category: catFilter || undefined
        }),
        api.getAssets()
      ]);
      setFindings(res);
      setAssets(assetList);
      if (res.length > 0 && !selectedFinding) {
        setSelectedFinding(res[0]);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadFindings();
  }, [sevFilter, catFilter]);

  const handleRunAssessment = async () => {
    try {
      setRunning(true);
      const res = await api.runAssessments(targetAssetId || undefined);
      const targetLabel = targetAssetId ? `Target Asset: ${targetAssetId}` : 'All Infrastructure Assets';
      const skipped = (res.telemetry_checks ?? []).filter((check: { status: string }) => check.status !== 'evaluated');
      const telemetryNote = skipped.map((check: { asset_id: string; status: string; missing_features?: string[] }) => {
        if (check.status === 'missing_features') return `${check.asset_id} missing ${check.missing_features?.join(', ')}`;
        if (check.status === 'model_unavailable') return `${check.asset_id} model unavailable`;
        return `${check.asset_id} has no attributed telemetry`;
      }).join('. ');
      setRunMessage(`Assessment executed (${targetLabel}): ${res.checks_executed} checks run, ${res.new_findings_created} new findings.${telemetryNote ? ` ML skipped. ${telemetryNote}.` : ''}`);
      await loadFindings();
    } catch (err: any) {
      setRunMessage(`Assessment execution error: ${err.message}`);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
            <CheckCircle2 className="text-cyan-400" size={24} />
            <span>Security Assessment Engine</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Deterministic OT cybersecurity rule evaluation, hydraulic boundaries, telemetry integrity, and CVE matching.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={targetAssetId}
            onChange={(e) => setTargetAssetId(e.target.value)}
            className="px-3 py-2 text-xs bg-slate-900 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-cyan-500 font-mono"
          >
            <option value="">Target: Entire Infrastructure (All Assets)</option>
            {assets.map((a) => (
              <option key={a.id} value={a.id}>
                Target: {a.name} ({a.id})
              </option>
            ))}
          </select>

          <button
            onClick={handleRunAssessment}
            disabled={running}
            className="flex items-center space-x-2 px-4 py-2 text-xs font-semibold rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white transition shadow-md shadow-cyan-600/20 disabled:opacity-50"
          >
            <Play size={14} className={running ? 'animate-spin' : ''} />
            <span>{running ? 'Evaluating Rules...' : 'Run Security Assessment'}</span>
          </button>
        </div>
      </div>

      {runMessage && (
        <div className="p-3.5 rounded-xl bg-cyan-950/40 border border-cyan-500/30 text-xs text-cyan-300 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Activity size={16} className="text-cyan-400" />
            <span>{runMessage}</span>
          </div>
          <button onClick={() => setRunMessage(null)} className="text-slate-400 hover:text-white">✕</button>
        </div>
      )}

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl bg-[#0b1220] border border-slate-800/80">
        <div className="flex items-center space-x-3">
          <select
            value={sevFilter}
            onChange={(e) => setSevFilter(e.target.value)}
            className="px-3 py-1.5 text-xs bg-slate-900 border border-slate-800 rounded-lg text-slate-300 focus:outline-none focus:border-cyan-500"
          >
            <option value="">All Severities</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>

          <select
            value={catFilter}
            onChange={(e) => setCatFilter(e.target.value)}
            className="px-3 py-1.5 text-xs bg-slate-900 border border-slate-800 rounded-lg text-slate-300 focus:outline-none focus:border-cyan-500"
          >
            <option value="">All Categories</option>
            <option value="Vulnerability Intelligence">Vulnerability Intelligence</option>
            <option value="Telemetry Anomaly">Telemetry Anomaly</option>
            <option value="Configuration">Configuration Baseline</option>
          </select>
        </div>

        <div className="text-xs text-slate-400">
          Showing <span className="font-bold text-white">{findings.length}</span> security findings
        </div>
      </div>

      {/* Findings Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Findings List */}
        <div className="lg:col-span-2 space-y-3">
          {findings.length === 0 ? (
            <div className="p-8 text-center text-slate-500 bg-[#0b1220] rounded-xl border border-slate-800">
              No findings recorded. Click "Run Security Assessment Suite" above to evaluate current assets.
            </div>
          ) : (
            findings.map((fnd) => {
              const isSelected = selectedFinding?.id === fnd.id;
              return (
                <div
                  key={fnd.id}
                  onClick={() => setSelectedFinding(fnd)}
                  className={`p-4 rounded-xl border cursor-pointer transition ${
                    isSelected
                      ? 'bg-slate-900/90 border-cyan-500/80 shadow-md shadow-cyan-500/10'
                      : 'bg-[#0b1220] border-slate-800/80 hover:border-slate-700'
                  }`}
                >
                  <div className="flex justify-between items-start gap-2 mb-2">
                    <div className="flex items-center space-x-2">
                      <span className="font-mono font-bold text-xs text-cyan-400">{fnd.id}</span>
                      <span className="text-xs font-semibold text-slate-200">{fnd.title}</span>
                    </div>
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                      fnd.severity === 'Critical' ? 'bg-red-500/20 text-red-400 border border-red-500/30' :
                      fnd.severity === 'High' ? 'bg-amber-500/20 text-amber-400 border border-amber-500/30' :
                      'bg-blue-500/20 text-blue-400 border border-blue-500/30'
                    }`}>
                      {fnd.severity} ({fnd.risk_score?.toFixed(1)})
                    </span>
                  </div>

                  <p className="text-xs text-slate-400 line-clamp-2 leading-relaxed">{fnd.description}</p>

                  <div className="flex items-center justify-between text-[11px] text-slate-500 mt-3 pt-2 border-t border-slate-800/50">
                    <div className="flex items-center space-x-2">
                      <span className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-300 text-[10px]">
                        {fnd.category}
                      </span>
                      <span>Asset: {fnd.asset_id || 'System-wide'}</span>
                    </div>
                    <span className={`font-semibold ${
                      fnd.remediation_status === 'Verified resolved' ? 'text-emerald-400' :
                      fnd.remediation_status === 'In progress' ? 'text-cyan-400' : 'text-amber-400'
                    }`}>
                      {fnd.remediation_status}
                    </span>
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Right Finding Detail & Evidence Drawer */}
        <div className="lg:col-span-1">
          {selectedFinding ? (
            <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 sticky top-20 space-y-4 shadow-lg">
              <div className="border-b border-slate-800 pb-3">
                <div className="flex justify-between items-center mb-1">
                  <span className="text-[10px] font-mono text-cyan-400 font-bold">{selectedFinding.id}</span>
                  <span className="text-xs font-bold text-amber-400">
                    Risk Score: {selectedFinding.risk_score?.toFixed(1)} / 100
                  </span>
                </div>
                <h3 className="text-base font-bold text-white">{selectedFinding.title}</h3>
                <div className="text-xs text-slate-400 mt-1">
                  Status: <span className="text-slate-200 font-semibold">{selectedFinding.status}</span> • Remediation: <span className="text-cyan-400 font-semibold">{selectedFinding.remediation_status}</span>
                </div>
              </div>

              <div>
                <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider mb-1">Detection Details</h4>
                <div className="text-xs text-slate-400 space-y-1">
                  <div><strong>Method:</strong> {selectedFinding.detection_method}</div>
                  <div><strong>Source:</strong> {selectedFinding.source}</div>
                  <div><strong>Confidence:</strong> {selectedFinding.confidence}</div>
                </div>
              </div>

              {selectedFinding.evidences?.length > 0 && (
                <div>
                  <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider mb-1">Empirical Evidence</h4>
                  <div className="space-y-2">
                    {selectedFinding.evidences.map((ev: any) => (
                      <div key={ev.id} className="p-2.5 rounded-lg bg-slate-900 border border-slate-800 text-xs">
                        <div className="font-semibold text-cyan-400">{ev.evidence_type}</div>
                        <div className="text-slate-300 mt-0.5">{ev.details}</div>
                        {ev.observed_value && (
                          <div className="text-[11px] text-slate-400 mt-1">
                            Observed: <span className="font-mono text-red-300">{ev.observed_value}</span>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div>
                <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider mb-1">Recommended Mitigation</h4>
                <p className="text-xs text-slate-300 bg-slate-900/60 p-2.5 rounded-lg border border-slate-800/80 leading-relaxed">
                  {selectedFinding.recommended_mitigation}
                </p>
              </div>

              <div className="pt-2">
                <button
                  onClick={() => navigate('/mitigations')}
                  className="w-full flex items-center justify-center space-x-2 px-4 py-2.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-bold transition shadow-md"
                >
                  <span>Open in Mitigation Center</span>
                  <ArrowRight size={14} />
                </button>
              </div>
            </div>
          ) : (
            <div className="p-8 text-center text-slate-500 bg-[#0b1220] rounded-xl border border-slate-800">
              Select a finding on the left to inspect empirical evidence and remediation guidance.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
