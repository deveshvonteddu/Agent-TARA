import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ShieldAlert,
  Server,
  AlertTriangle,
  CheckCircle2,
  Droplets,
  Zap,
  Activity,
  ArrowRight,
  RefreshCw,
  Search,
  Sliders,
  ShieldCheck,
  Radio
} from 'lucide-react';
import { ResponsiveContainer, PieChart, Pie, Cell, Tooltip, AreaChart, Area, XAxis, YAxis, CartesianGrid } from 'recharts';
import { api } from '../services/api';

export const OverviewPage: React.FC = () => {
  const [summary, setSummary] = useState<any>(null);
  const [trends, setTrends] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [assessing, setAssessing] = useState(false);
  const [assessResult, setAssessResult] = useState<string | null>(null);
  const navigate = useNavigate();

  const loadData = async () => {
    try {
      setLoading(true);
      const [sumData, trData] = await Promise.all([
        api.getDashboardSummary(),
        api.getDashboardTrends()
      ]);
      setSummary(sumData);
      setTrends(trData);
    } catch (err: any) {
      console.error('Failed to load dashboard:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleRunAssessment = async () => {
    try {
      setAssessing(true);
      const res = await api.runAssessments();
      setAssessResult(`Executed ${res.checks_executed} checks. Created ${res.new_findings_created} new findings.`);
      await loadData();
    } catch (err: any) {
      setAssessResult(`Assessment error: ${err.message}`);
    } finally {
      setAssessing(false);
    }
  };

  if (loading && !summary) {
    return (
      <div className="flex items-center justify-center min-h-[60vh]">
        <div className="flex flex-col items-center space-y-3">
          <RefreshCw className="animate-spin text-cyan-400" size={32} />
          <span className="text-sm text-slate-400">Loading infrastructure security posture...</span>
        </div>
      </div>
    );
  }

  const sevData = summary?.findings?.by_severity?.filter((s: any) => s.value > 0) || [];

  return (
    <div className="space-y-6">
      {/* Top Banner & Quick Actions */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
            <span>Critical Infrastructure Posture</span>
            <span className="text-xs px-2.5 py-0.5 rounded-full bg-cyan-950/80 border border-cyan-800/80 text-cyan-300 font-mono">
              Live Monitoring
            </span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Real-time vulnerability intelligence, OT telemetry diagnostics, and cryptographic audit assurance.
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <button
            onClick={loadData}
            title="Refresh Metrics"
            className="p-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:text-white hover:border-slate-700 transition"
          >
            <RefreshCw size={16} />
          </button>
          <button
            onClick={handleRunAssessment}
            disabled={assessing}
            className="flex items-center space-x-2 px-4 py-2 text-xs font-semibold rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white transition shadow-md shadow-cyan-600/20 disabled:opacity-50"
          >
            <Activity size={15} className={assessing ? 'animate-spin' : ''} />
            <span>{assessing ? 'Evaluating Rules...' : 'Run Security Assessment'}</span>
          </button>
        </div>
      </div>

      {assessResult && (
        <div className="p-3.5 rounded-xl bg-cyan-950/40 border border-cyan-500/30 text-xs text-cyan-300 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <CheckCircle2 size={16} className="text-cyan-400" />
            <span>{assessResult}</span>
          </div>
          <button onClick={() => setAssessResult(null)} className="text-slate-400 hover:text-white">✕</button>
        </div>
      )}

      {/* Top 4 KPI Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <div className="flex justify-between items-center text-slate-400 mb-2">
            <span className="text-xs font-medium">Registered Assets</span>
            <Server size={18} className="text-cyan-400" />
          </div>
          <div className="text-3xl font-extrabold text-white">{summary?.assets?.total || 0}</div>
          <div className="text-[11px] text-slate-400 mt-1 flex items-center space-x-1">
            <span className="text-emerald-400 font-semibold">{summary?.assets?.operational || 0}</span>
            <span>operational OT nodes</span>
          </div>
        </div>

        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <div className="flex justify-between items-center text-slate-400 mb-2">
            <span className="text-xs font-medium">Open Security Findings</span>
            <ShieldAlert size={18} className="text-amber-400" />
          </div>
          <div className="text-3xl font-extrabold text-white">{summary?.findings?.open || 0}</div>
          <div className="text-[11px] text-slate-400 mt-1 flex items-center space-x-1">
            <span className="text-red-400 font-semibold">{summary?.findings?.critical || 0} Critical</span>
            <span>•</span>
            <span className="text-amber-400 font-semibold">{summary?.findings?.high || 0} High</span>
          </div>
        </div>

        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <div className="flex justify-between items-center text-slate-400 mb-2">
            <span className="text-xs font-medium">CISA KEV Matches</span>
            <AlertTriangle size={18} className="text-red-400" />
          </div>
          <div className="text-3xl font-extrabold text-white">{summary?.vulnerability_intelligence?.cisa_kev_total || 0}</div>
          <div className="text-[11px] text-slate-400 mt-1 font-mono text-cyan-400 truncate">
            {summary?.vulnerability_intelligence?.cisa_status || 'Feed active'}
          </div>
        </div>

        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <div className="flex justify-between items-center text-slate-400 mb-2">
            <span className="text-xs font-medium">Audit Cryptographic Chain</span>
            <ShieldCheck size={18} className={summary?.audit_integrity?.is_valid ? 'text-emerald-400' : 'text-red-400'} />
          </div>
          <div className={`text-2xl font-extrabold ${summary?.audit_integrity?.is_valid ? 'text-emerald-400' : 'text-red-400'}`}>
            {summary?.audit_integrity?.is_valid ? '100% Intact' : 'Tamper Detected'}
          </div>
          <div className="text-[11px] text-slate-400 mt-1 font-mono truncate">
            {summary?.audit_integrity?.total_blocks || 0} SHA-256 blocks verified
          </div>
        </div>
      </div>

      {/* Infrastructure Telemetry Overview: Water & Electricity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Water Telemetry Card */}
        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <div className="flex justify-between items-center pb-3 border-b border-slate-800/60 mb-4">
            <div className="flex items-center space-x-2">
              <Droplets className="text-cyan-400" size={18} />
              <h2 className="text-sm font-bold text-white">Water Infrastructure Monitor</h2>
              <span className={`text-[10px] px-2 py-0.5 rounded font-mono ${
                summary?.water_monitoring?.is_simulated ? 'bg-amber-950/60 text-amber-300 border border-amber-800/50' : 'bg-cyan-950 text-cyan-300'
              }`}>
                {summary?.water_monitoring?.source_label || 'Simulated Demo'}
              </span>
            </div>
            <button
              onClick={() => navigate('/water')}
              className="text-xs text-cyan-400 hover:text-cyan-300 flex items-center space-x-1"
            >
              <span>Details</span>
              <ArrowRight size={13} />
            </button>
          </div>

          <div className="grid grid-cols-3 gap-3 mb-4">
            <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800">
              <div className="text-[11px] text-slate-400">Water Level</div>
              <div className="text-xl font-bold text-cyan-400 mt-0.5">
                {summary?.water_monitoring?.latest_level_cm != null ? `${summary.water_monitoring.latest_level_cm} cm` : 'No data'}
              </div>
              <div className="text-[10px] text-slate-500">Envelope: 20-180 cm</div>
            </div>

            <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800">
              <div className="text-[11px] text-slate-400">Flow Rate</div>
              <div className="text-xl font-bold text-teal-400 mt-0.5">
                {summary?.water_monitoring?.latest_flow_lpm != null ? `${summary.water_monitoring.latest_flow_lpm} L/m` : 'No data'}
              </div>
              <div className="text-[10px] text-slate-500">Envelope: 5-45 L/m</div>
            </div>

            <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800">
              <div className="text-[11px] text-slate-400">Physical Status</div>
              <div className={`text-sm font-bold mt-1 ${summary?.water_monitoring?.has_anomaly ? 'text-red-400' : 'text-emerald-400'}`}>
                {summary?.water_monitoring?.has_anomaly ? 'ANOMALY DETECTED' : 'Nominal Safe'}
              </div>
              <div className="text-[10px] text-slate-500">HMAC Anti-Replay</div>
            </div>
          </div>

          {/* Water Trend Chart */}
          <div className="h-44 w-full">
            {trends?.water_trend?.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trends.water_trend}>
                  <defs>
                    <linearGradient id="waterLevelGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.4}/>
                      <stop offset="95%" stopColor="#06b6d4" stopOpacity={0}/>
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" stroke="#64748b" tick={{ fontSize: 10 }} />
                  <YAxis stroke="#64748b" tick={{ fontSize: 10 }} domain={[0, 250]} />
                  <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: '12px' }} />
                  <Area type="monotone" dataKey="level_cm" name="Level (cm)" stroke="#06b6d4" strokeWidth={2} fillOpacity={1} fill="url(#waterLevelGrad)" />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-slate-500">
                Awaiting water telemetry sequence
              </div>
            )}
          </div>
        </div>

        {/* Electricity Telemetry Card */}
        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <div className="flex justify-between items-center pb-3 border-b border-slate-800/60 mb-4">
            <div className="flex items-center space-x-2">
              <Zap className="text-amber-400" size={18} />
              <h2 className="text-sm font-bold text-white">Electricity Infrastructure & Grid Feed</h2>
              <span className={`text-[10px] px-2 py-0.5 rounded font-mono ${
                summary?.electricity_monitoring?.is_simulated ? 'bg-amber-950/60 text-amber-300 border border-amber-800/50' : 'bg-emerald-950 text-emerald-300'
              }`}>
                {summary?.electricity_monitoring?.source_label || 'Simulated Demo'}
              </span>
            </div>
            <button
              onClick={() => navigate('/electricity')}
              className="text-xs text-amber-400 hover:text-amber-300 flex items-center space-x-1"
            >
              <span>Details</span>
              <ArrowRight size={13} />
            </button>
          </div>

          <div className="grid grid-cols-3 gap-3 mb-4">
            <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800">
              <div className="text-[11px] text-slate-400">Active Power</div>
              <div className="text-xl font-bold text-amber-400 mt-0.5">
                {summary?.electricity_monitoring?.latest_kw != null ? `${summary.electricity_monitoring.latest_kw} kW` : 'No data'}
              </div>
              <div className="text-[10px] text-slate-500">Latest stored observation</div>
            </div>

            <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800">
              <div className="text-[11px] text-slate-400">Z-Score Engine</div>
              <div className="text-xl font-bold text-teal-400 mt-0.5">2.8-Sigma</div>
              <div className="text-[10px] text-slate-500">Outlier Detection</div>
            </div>

            <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800">
              <div className="text-[11px] text-slate-400">Metering Health</div>
              <div className={`text-sm font-bold mt-1 ${summary?.electricity_monitoring?.has_anomaly ? 'text-red-400' : 'text-emerald-400'}`}>
                {summary?.electricity_monitoring?.source_label?.startsWith('Scenario simulation') ? 'Simulation — not assessed' : summary?.electricity_monitoring?.has_anomaly ? 'ANOMALY DETECTED' : 'Normal Grid Load'}
              </div>
              <div className="text-[10px] text-slate-500">Persisted electricity telemetry</div>
            </div>
          </div>

          {/* Electricity Trend Chart */}
          <div className="h-44 w-full">
            {trends?.electricity_trend?.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={trends.electricity_trend}>
                  <defs>
                    <linearGradient id="elecPowerGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.4}/>
                      <stop offset="95%" stopColor="#f59e0b" stopOpacity={0}/>
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="time" stroke="#64748b" tick={{ fontSize: 10 }} />
                  <YAxis stroke="#64748b" tick={{ fontSize: 10 }} />
                  <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: '12px' }} />
                  <Area type="monotone" dataKey="power_kw" name="Power (kW)" stroke="#f59e0b" strokeWidth={2} fillOpacity={1} fill="url(#elecPowerGrad)" />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-xs text-slate-500">
                Awaiting smart meter telemetry
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Findings Breakdown & Quick Navigation */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-1 p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <h2 className="text-sm font-bold text-white mb-2">Findings by Severity</h2>
          <p className="text-xs text-slate-400 mb-4">Assessed via TARA Multi-Factor Risk Formula</p>
          <div className="h-48 w-full flex items-center justify-center">
            {sevData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={sevData} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={50} outerRadius={70} paddingAngle={4}>
                    {sevData.map((entry: any, index: number) => (
                      <Cell key={`cell-${index}`} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: '12px' }} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="text-xs text-slate-500">No open findings</div>
            )}
          </div>
          <div className="grid grid-cols-2 gap-2 mt-2 text-xs">
            {summary?.findings?.by_severity?.map((s: any) => (
              <div key={s.name} className="flex items-center space-x-2">
                <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: s.color }}></span>
                <span className="text-slate-400">{s.name}:</span>
                <span className="font-bold text-white">{s.value}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Quick Operations Actions */}
        <div className="lg:col-span-2 p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md flex flex-col justify-between">
          <div>
            <h2 className="text-sm font-bold text-white mb-1">Operational Workflows</h2>
            <p className="text-xs text-slate-400 mb-4">Execute critical cybersecurity routines across OT segments</p>
            
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <button
                onClick={() => navigate('/assets')}
                className="p-3.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-cyan-500/50 text-left transition group"
              >
                <div className="flex items-center justify-between text-xs font-semibold text-slate-200 group-hover:text-cyan-400">
                  <span>Register Asset & PLCs</span>
                  <ArrowRight size={14} className="group-hover:translate-x-0.5 transition-transform" />
                </div>
                <p className="text-[11px] text-slate-400 mt-1">Add water sensors, RTUs, and substation relays.</p>
              </button>

              <button
                onClick={() => navigate('/intelligence')}
                className="p-3.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-cyan-500/50 text-left transition group"
              >
                <div className="flex items-center justify-between text-xs font-semibold text-slate-200 group-hover:text-cyan-400">
                  <span>Query NVD & CISA Advisories</span>
                  <ArrowRight size={14} className="group-hover:translate-x-0.5 transition-transform" />
                </div>
                <p className="text-[11px] text-slate-400 mt-1">Search live CVE 2.0 API and sync known exploits.</p>
              </button>

              <button
                onClick={() => navigate('/mitigations')}
                className="p-3.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-cyan-500/50 text-left transition group"
              >
                <div className="flex items-center justify-between text-xs font-semibold text-slate-200 group-hover:text-cyan-400">
                  <span>Mitigation & Verification Center</span>
                  <ArrowRight size={14} className="group-hover:translate-x-0.5 transition-transform" />
                </div>
                <p className="text-[11px] text-slate-400 mt-1">Approve actions and re-run verification tests.</p>
              </button>

              <button
                onClick={() => navigate('/reports')}
                className="p-3.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-cyan-500/50 text-left transition group"
              >
                <div className="flex items-center justify-between text-xs font-semibold text-slate-200 group-hover:text-cyan-400">
                  <span>Generate Formal Reports</span>
                  <ArrowRight size={14} className="group-hover:translate-x-0.5 transition-transform" />
                </div>
                <p className="text-[11px] text-slate-400 mt-1">Export Executive PDF and Technical CSV reports.</p>
              </button>
            </div>
          </div>

          <div className="mt-4 pt-3 border-t border-slate-800/80 flex items-center justify-between text-xs text-slate-400">
            <span>Independent Simulator:</span>
            <a
              href="/simulations"
              target="_blank"
              rel="noopener noreferrer"
              className="text-cyan-400 hover:underline flex items-center space-x-1 font-semibold"
            >
                <span>Check Standalone Simulation Lab Availability</span>
              <ArrowRight size={12} />
            </a>
          </div>
        </div>
      </div>
    </div>
  );
};
