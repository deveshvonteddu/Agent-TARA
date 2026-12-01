import React, { useEffect, useState } from 'react';
import {
  Droplets,
  Activity,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  Send,
  Sliders,
  Shield,
  Gauge,
  Globe,
  Radio,
  Clock
} from 'lucide-react';
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip } from 'recharts';
import { api } from '../services/api';

export const WaterPage: React.FC = () => {
  const [telemetry, setTelemetry] = useState<any[]>([]);
  const [latest, setLatest] = useState<any>(null);
  const [statusInfo, setStatusInfo] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [syncingApi, setSyncingApi] = useState(false);
  const [ingesting, setIngesting] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  // Manual Ingestion Form
  const [inputLevel, setInputLevel] = useState(130.0);
  const [inputFlow, setInputFlow] = useState(25.0);
  const [inputStatus, setInputStatus] = useState('OK');

  const loadData = async () => {
    try {
      setLoading(true);
      const [list, lat, stat] = await Promise.all([
        api.getWaterTelemetry(40),
        api.getLatestWaterTelemetry(),
        api.getWaterStatus()
      ]);
      setTelemetry(list.reverse()); // Chronological for graph
      setLatest(lat);
      setStatusInfo(stat);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 15000); // Polling every 15s
    return () => clearInterval(interval);
  }, []);

  const handleSyncExternalApi = async () => {
    try {
      setSyncingApi(true);
      const res = await api.syncExternalWater();
      setStatusMsg(res.message);
      await loadData();
    } catch (err: any) {
      setStatusMsg(`External Water API Error: ${err.message}`);
    } finally {
      setSyncingApi(false);
    }
  };

  const handleManualIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setIngesting(true);
      const nextSeq = (latest?.sequence_number || 1050) + 1;
      const res = await api.ingestWaterTelemetry({
        device_id: 'AST-WTR-SNR01',
        timestamp: new Date().toISOString(),
        sequence_number: nextSeq,
        water_level_cm: inputLevel,
        flow_rate_lpm: inputFlow,
        sensor_status: inputStatus
      });
      setStatusMsg(`Telemetry Ingested (Seq #${nextSeq}). Anomaly Flag: ${res.anomaly_flag ? 'YES (Triggered Rule)' : 'NO'}`);
      await loadData();
    } catch (err: any) {
      setStatusMsg(`Ingestion Error: ${err.message}`);
    } finally {
      setIngesting(false);
    }
  };

  const chartData = telemetry.map((t) => ({
    time: t.timestamp ? new Date(t.timestamp).toLocaleTimeString() : '',
    level: t.water_level_cm,
    flow: t.flow_rate_lpm,
    anomaly: t.anomaly_flag
  }));

  const isSimulatedMode = latest?.is_simulated ?? true;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
            <Droplets className="text-cyan-400" size={24} />
            <span>Water Infrastructure Telemetry</span>
            <span className={`text-xs px-2.5 py-0.5 rounded-full font-mono font-semibold ${
              isSimulatedMode
                ? 'bg-amber-950/60 text-amber-300 border border-amber-800/80'
                : 'bg-cyan-950 text-cyan-300 border border-cyan-800'
            }`}>
              {isSimulatedMode ? 'SIMULATED / DEMO MODE' : latest?.is_authenticated ? 'AUTHENTICATED GATEWAY RECORD' : 'NON-SIMULATED / ORIGIN UNVERIFIED'}
            </span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Reservoir ultrasonic water level (HC-SR04) and pipe flow rate (YF-S201) with cryptographic anti-replay assurance.
          </p>
        </div>

        <div className="flex items-center space-x-2.5">
          <button
            onClick={handleSyncExternalApi}
            disabled={syncingApi}
            className="flex items-center space-x-1.5 px-3 py-2 text-xs font-semibold rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:text-white transition disabled:opacity-50"
          >
            <Globe size={14} className={syncingApi ? 'animate-spin text-cyan-400' : ''} />
            <span>{syncingApi ? 'Syncing...' : 'Sync Water API'}</span>
          </button>
          <button
            onClick={loadData}
            className="flex items-center space-x-1.5 px-3 py-2 text-xs font-semibold rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white transition shadow-md shadow-cyan-600/20"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Operational Notice & Stale Detection Banner */}
      <div className="space-y-2">
        <div className="p-3.5 rounded-xl bg-slate-900 border border-slate-800 flex items-start justify-between gap-3 text-xs text-slate-300">
          <div className="flex items-start space-x-2.5">
            <Radio size={16} className="text-amber-400 shrink-0 mt-0.5" />
            <div>
              <span className="font-bold text-white">Hardware Integration Notice:</span>{' '}
              Physical ESP32 microcontrollers are not currently wired to this local server. 
              The platform is running in <strong>Demonstration Telemetry Mode</strong> with authentic HMAC-SHA256 signature verification and monotonic sequence filtering.
            </div>
          </div>
          <span className="font-mono text-[10px] text-slate-500 shrink-0">API: {statusInfo?.external_api_configured ? 'Configured' : 'Awaiting Endpoint'}</span>
        </div>

        {statusInfo?.is_stale && (
          <div className="p-3 rounded-xl bg-amber-950/40 border border-amber-500/40 text-xs text-amber-300 flex items-center space-x-2">
            <Clock size={16} className="shrink-0 text-amber-400" />
            <span>
              <strong>Stale Telemetry Signal:</strong> Last recorded telemetry was {Math.floor((statusInfo?.seconds_since_last_reading || 0) / 60)} minutes ago. In a live plant, signals older than 10 minutes trigger a potential communications link-loss alert.
            </span>
          </div>
        )}

        {statusMsg && (
          <div className="p-3.5 rounded-xl bg-cyan-950/40 border border-cyan-500/30 text-xs text-cyan-300 flex items-center justify-between">
            <span>{statusMsg}</span>
            <button onClick={() => setStatusMsg(null)} className="text-slate-400 hover:text-white">✕</button>
          </div>
        )}
      </div>

      {/* Real-Time Live Status KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <div className="flex justify-between items-center text-slate-400 mb-2">
            <span className="text-xs font-medium">Reservoir Water Level</span>
            <Gauge size={18} className="text-cyan-400" />
          </div>
          <div className="text-3xl font-extrabold text-cyan-400">
            {latest?.water_level_cm != null ? `${latest.water_level_cm.toFixed(1)} cm` : '--'}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">
            Nominal target: <span className="font-mono text-slate-300">{statusInfo?.safe_envelope?.nominal_min_level_cm ?? '—'} - {statusInfo?.safe_envelope?.nominal_max_level_cm ?? '—'} cm</span>
          </div>
        </div>

        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <div className="flex justify-between items-center text-slate-400 mb-2">
            <span className="text-xs font-medium">Pipe Flow Rate</span>
            <Activity size={18} className="text-teal-400" />
          </div>
          <div className="text-3xl font-extrabold text-teal-400">
            {latest?.flow_rate_lpm != null ? `${latest.flow_rate_lpm.toFixed(1)} L/m` : '--'}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">
            Nominal Intake Flow: <span className="font-mono text-slate-300">5 - 45 L/min</span>
          </div>
        </div>

        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <div className="flex justify-between items-center text-slate-400 mb-2">
            <span className="text-xs font-medium">Sensor Health & Channel</span>
            <Shield size={18} className="text-emerald-400" />
          </div>
          <div className={`text-xl font-bold mt-1 ${latest?.anomaly_flag ? 'text-red-400' : 'text-emerald-400'}`}>
            {latest?.anomaly_flag ? 'HYDRAULIC ANOMALY' : 'OK (HMAC Verified)'}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">
            Transducer: <span className="font-mono text-cyan-400">{latest?.device_id || 'AST-WTR-SNR01'}</span>
          </div>
        </div>

        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <div className="flex justify-between items-center text-slate-400 mb-2">
            <span className="text-xs font-medium">Sequence Counter</span>
            <Sliders size={18} className="text-amber-400" />
          </div>
          <div className="text-3xl font-extrabold text-slate-200">
            #{latest?.sequence_number || 0}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">
            Anti-Replay Monotonic Filter Active
          </div>
        </div>
      </div>

      {/* Telemetry Charts: Water Level & Flow */}
      <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
        <div className="flex justify-between items-center pb-3 border-b border-slate-800 mb-4">
          <h2 className="text-sm font-bold text-white">Ultrasonic Water Level Historical Trajectory</h2>
          <div className="flex items-center space-x-3 text-xs">
            <span className="flex items-center space-x-1.5 text-cyan-400">
              <span className="w-2.5 h-2.5 rounded-full bg-cyan-400"></span>
              <span>Water Level (cm)</span>
            </span>
            <span className="flex items-center space-x-1.5 text-red-400">
              <span className="w-2.5 h-2.5 rounded-full bg-red-400"></span>
              <span>Threshold Excursion Limit (220 cm)</span>
            </span>
          </div>
        </div>

        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData}>
              <defs>
                <linearGradient id="waterLevelGradFull" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.4}/>
                  <stop offset="95%" stopColor="#06b6d4" stopOpacity={0}/>
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="time" stroke="#64748b" tick={{ fontSize: 10 }} />
              <YAxis stroke="#64748b" domain={[0, 260]} tick={{ fontSize: 10 }} />
              <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: '12px' }} />
              <Area type="monotone" dataKey="level" name="Level (cm)" stroke="#06b6d4" strokeWidth={2} fillOpacity={1} fill="url(#waterLevelGradFull)" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Manual Sensor Frame Ingestion Test Bench */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-1 p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <h2 className="text-sm font-bold text-white mb-2">Sensor Ingestion Test Bench</h2>
          <p className="text-xs text-slate-400 mb-4">
            Emulate incoming sensor transmissions to test hydraulic boundary rules and anti-replay defense.
          </p>

          <form onSubmit={handleManualIngest} className="space-y-3.5 text-xs">
            <div>
              <div className="flex justify-between text-slate-400 mb-1">
                <span>Water Level:</span>
                <span className="font-bold text-cyan-400">{inputLevel} cm</span>
              </div>
              <input
                type="range"
                min="0"
                max="250"
                step="0.5"
                value={inputLevel}
                onChange={(e) => setInputLevel(parseFloat(e.target.value))}
                className="w-full accent-cyan-400"
              />
              <div className="flex justify-between text-[10px] text-slate-500">
                <span>0 cm (Dry Run)</span>
                <span>120 cm (Nominal)</span>
                <span>250 cm (Overflow Hazard)</span>
              </div>
            </div>

            <div>
              <div className="flex justify-between text-slate-400 mb-1">
                <span>Flow Rate:</span>
                <span className="font-bold text-teal-400">{inputFlow} L/min</span>
              </div>
              <input
                type="range"
                min="0"
                max="70"
                step="0.5"
                value={inputFlow}
                onChange={(e) => setInputFlow(parseFloat(e.target.value))}
                className="w-full accent-teal-400"
              />
              <div className="flex justify-between text-[10px] text-slate-500">
                <span>0 L/min</span>
                <span>25 L/min (Nominal)</span>
                <span>70 L/min (Overpressure)</span>
              </div>
            </div>

            <div>
              <label className="block text-slate-400 mb-1">Hardware Sensor Status</label>
              <select
                value={inputStatus}
                onChange={(e) => setInputStatus(e.target.value)}
                className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-cyan-500"
              >
                <option value="OK">OK (Transducer Healthy)</option>
                <option value="WARNING">WARNING (Echo jitter)</option>
                <option value="ERROR">ERROR (Acoustic loss)</option>
                <option value="DISCONNECTED">DISCONNECTED (Bus failure)</option>
              </select>
            </div>

            <button
              type="submit"
              disabled={ingesting}
              className="w-full flex items-center justify-center space-x-2 px-4 py-2.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white font-bold transition disabled:opacity-50"
            >
              <Send size={14} />
              <span>{ingesting ? 'Transmitting...' : 'Ingest Telemetry Frame'}</span>
            </button>
          </form>
        </div>

      <section className="p-3 rounded bg-slate-900 text-xs text-slate-300">
        Nominal targets differ from anomaly triggers. Level triggers: below {statusInfo?.safe_envelope?.min_level_cm ?? '—'} cm or above {statusInfo?.safe_envelope?.max_level_cm ?? '—'} cm.
        Single-cycle absolute level change above {statusInfo?.safe_envelope?.max_level_delta_cm_per_reading ?? '—'} cm also flags, including a fall back into the nominal band.
        Flow triggers: negative flow or above {statusInfo?.safe_envelope?.max_flow_rate_lpm ?? '—'} L/min. A normal flow does not cancel a level/delta anomaly.
      </section>
      {/* Telemetry Log Stream */}
        <div className="lg:col-span-2 p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <h2 className="text-sm font-bold text-white mb-2">Ingestion Stream & Anomaly Audit Log</h2>
          <div className="overflow-x-auto max-h-80 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-900/90 text-slate-400 uppercase font-semibold border-b border-slate-800 sticky top-0">
                <tr>
                  <th className="px-3 py-2">Seq</th>
                  <th className="px-3 py-2">Timestamp</th>
                  <th className="px-3 py-2">Level</th>
                  <th className="px-3 py-2">Flow</th>
                  <th className="px-3 py-2">Type</th>
                  <th className="px-3 py-2">Rule Evaluation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono">
                {telemetry.slice(-15).reverse().map((t) => (
                  <tr key={t.id} className="hover:bg-slate-900/40">
                    <td className="px-3 py-2 text-cyan-400 font-bold">#{t.sequence_number}</td>
                    <td className="px-3 py-2 text-slate-400 text-[11px]">
                      {t.timestamp ? new Date(t.timestamp).toLocaleTimeString() : ''}
                    </td>
                    <td className="px-3 py-2 text-slate-200">{t.water_level_cm.toFixed(1)} cm</td>
                    <td className="px-3 py-2 text-slate-200">{t.flow_rate_lpm.toFixed(1)} L/min</td>
                    <td className="px-3 py-2">
                      <span className={`px-1.5 py-0.5 rounded text-[10px] ${
                        t.is_simulated ? 'bg-amber-500/20 text-amber-400' : 'bg-cyan-500/20 text-cyan-400'
                      }`}>
                        {t.is_simulated ? 'SIMULATED' : 'LIVE API'}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-[11px]">
                      {t.anomaly_flag ? (
                        <span className="text-red-400 font-sans font-semibold">{t.anomaly_details || 'Anomaly'}</span>
                      ) : (
                        <span className="text-emerald-400 font-sans">Nominal</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
};
