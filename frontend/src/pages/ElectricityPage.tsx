import React, { useEffect, useState } from 'react';
import {
  Zap,
  Upload,
  AlertTriangle,
  Activity,
  CheckCircle2,
  RefreshCw,
  TrendingUp,
  Info,
  DollarSign,
  Globe,
  Radio,
  Clock,
  Layers,
  BatteryCharging
} from 'lucide-react';
import { ResponsiveContainer, AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, BarChart, Bar, Cell } from 'recharts';
import { api } from '../services/api';

export const ElectricityPage: React.FC = () => {
  const [telemetry, setTelemetry] = useState<any[]>([]);
  const [gridData, setGridData] = useState<any>(null);
  const [consumptionSummary, setConsumptionSummary] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [assets, setAssets] = useState<{ id: string; name: string }[]>([]);
  const [assetId, setAssetId] = useState('');
  const [uploadResult, setUploadResult] = useState<any>(null);

  const loadData = async () => {
    try {
      setLoading(true);
      const [telRes, gridRes, consRes] = await Promise.all([
        api.getElectricityTelemetry(40),
        api.getLiveGridTelemetry().catch((e) => ({ success: false, error: e.message })),
        api.getElectricityConsumptionSummary().catch(() => null)
      ]);
      setTelemetry(telRes.reverse());
      setGridData(gridRes);
      setConsumptionSummary(consRes);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    api.getAssets({ domain: 'Electricity' }).then(setAssets).catch(console.error);
    const interval = setInterval(loadData, 30000); // Polling every 30s
    return () => clearInterval(interval);
  }, []);

  const handleCsvUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      setUploading(true);
      const res = await api.uploadElectricityCsv(file, assetId);
      setUploadResult(res);
      await loadData();
    } catch (err: any) {
      alert(`Upload Failed: ${err.message}`);
    } finally {
      setUploading(false);
    }
  };

  const chartData = telemetry.map((t) => ({
    time: t.timestamp ? new Date(t.timestamp).toLocaleTimeString() : '',
    power: t.global_active_power,
    voltage: t.voltage,
    anomaly: t.anomaly_flag
  }));

  const latest = telemetry.length > 0 ? telemetry[telemetry.length - 1] : null;
  const isFacilitySimulated = consumptionSummary?.is_simulated ?? true;

  const fuelColors: Record<string, string> = {
    Wind: '#06b6d4',
    Solar: '#f59e0b',
    Nuclear: '#a855f7',
    Gas: '#f97316',
    Hydro: '#3b82f6',
    Biomass: '#10b981',
    Imports: '#64748b',
    Coal: '#475569',
    Other: '#94a3b8'
  };

  return (
    <div className="space-y-6">
      <p className="p-3 rounded bg-slate-900 text-xs text-amber-300">
        Displayed dataset rows: {telemetry.filter(t => !t.asset_id).length} unassigned and {telemetry.filter(t => !!t.asset_id).length} explicitly assigned.
        Consumption totals aggregate the stored dataset; unassigned demonstration rows do not identify a registered meter.
        Historical ML findings without a retained telemetry reference are not fresh attributed inferences. Uploading assigned telemetry does not retroactively attribute old records.
      </p>
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
            <Zap className="text-amber-400" size={24} />
            <span>Electricity Infrastructure & Grid Intelligence</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Real-time bulk power grid generation API feed, facility energy consumption analysis, and 2.80-sigma load anomaly detection.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            aria-label="Electricity CSV asset"
            value={assetId}
            onChange={(event) => setAssetId(event.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-200"
          >
            <option value="">Unassigned dataset</option>
            {assets.map((asset) => <option key={asset.id} value={asset.id}>{asset.name}</option>)}
          </select>
          <label className="flex items-center space-x-1.5 px-4 py-2 text-xs font-semibold rounded-lg bg-amber-600 hover:bg-amber-500 text-white cursor-pointer transition shadow-md shadow-amber-600/20">
            <Upload size={14} className={uploading ? 'animate-spin' : ''} />
            <span>{uploading ? 'Parsing CSV...' : 'Upload Facility CSV'}</span>
            <input type="file" accept=".csv,.txt" onChange={handleCsvUpload} className="hidden" />
          </label>
          <button
            onClick={loadData}
            title="Refresh All Electricity Data"
            className="p-2 rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:text-white transition"
          >
            <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </div>

      {/* SECTION 1: LIVE BULK POWER GRID API FEED */}
      <div className="p-5 rounded-xl bg-[#0b1220] border border-cyan-900/40 shadow-lg space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-3 border-b border-slate-800">
          <div className="flex items-center space-x-2">
            <Globe className="text-cyan-400" size={20} />
            <h2 className="text-sm font-bold text-white">Live Bulk Regional Power Grid Intelligence (Public Energy API)</h2>
          </div>
          <div className="flex items-center space-x-2">
            <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold ${
              gridData?.success
                ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/40'
                : 'bg-red-500/20 text-red-400 border border-red-500/40'
            }`}>
              {gridData?.connection_status || 'Checking Live API...'}
            </span>
            <span className="text-[10px] text-slate-500 font-mono">
              {gridData?.timestamp ? new Date(gridData.timestamp).toLocaleTimeString() : ''}
            </span>
          </div>
        </div>

        {/* Technical Domain Distinction Banner */}
        <div className="p-3 rounded-lg bg-cyan-950/30 border border-cyan-800/40 text-[11px] text-cyan-300 flex items-start space-x-2.5">
          <Info size={15} className="shrink-0 mt-0.5 text-cyan-400" />
          <div className="leading-relaxed">
            <strong>Engineering Domain Separation:</strong> Bulk power grid generation data reflects transmission grid generation mix across regional power stations. 
            This is distinctly isolated from individual industrial facility or appliance sub-metering feeds.
          </div>
        </div>

        {gridData?.success ? (
          <div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
              <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800">
                <div className="text-[10px] text-slate-400">Upstream API Source</div>
                <div className="text-xs font-bold text-white mt-1 truncate">{gridData.source}</div>
                <div className="text-[10px] text-slate-500">{gridData.is_cached ? 'Cached (5m TTL)' : 'Live Telemetry'}</div>
              </div>

              <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800">
                <div className="text-[10px] text-slate-400">Total Clean / Low-Carbon Mix</div>
                <div className="text-lg font-bold text-emerald-400 mt-0.5">{gridData.clean_energy_percentage ?? '--'}%</div>
                <div className="text-[10px] text-slate-500">Solar + Wind + Nuclear + Hydro</div>
              </div>

              <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800">
                <div className="text-[10px] text-slate-400">Dominant Fuel Source</div>
                <div className="text-lg font-bold text-cyan-400 mt-0.5">
                  {gridData.generation_mix?.[0]?.fuel || 'N/A'} ({gridData.generation_mix?.[0]?.percentage || 0}%)
                </div>
                <div className="text-[10px] text-slate-500">Highest regional output</div>
              </div>

              <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800">
                <div className="text-[10px] text-slate-400">Grid Measurement Units</div>
                <div className="text-xs font-bold text-slate-200 mt-1">{gridData.units}</div>
                <div className="text-[10px] text-slate-500 font-mono">NERC / Grid Standard</div>
              </div>
            </div>

            {/* Generation Mix Breakdown Bar */}
            <div className="space-y-1.5">
              <div className="text-[11px] font-bold text-slate-300 flex justify-between">
                <span>Generation Fuel Mix Breakdown</span>
                <span className="font-mono text-slate-400">100% Total Grid Load</span>
              </div>
              <div className="h-4 w-full rounded-full overflow-hidden flex bg-slate-900 border border-slate-800">
                {gridData.generation_mix?.map((item: any, idx: number) => (
                  <div
                    key={idx}
                    style={{
                      width: `${item.percentage}%`,
                      backgroundColor: fuelColors[item.fuel] || '#64748b'
                    }}
                    title={`${item.fuel}: ${item.percentage}%`}
                    className="h-full transition-all"
                  />
                ))}
              </div>
              <div className="flex flex-wrap gap-3 pt-1 text-[10px]">
                {gridData.generation_mix?.map((item: any, idx: number) => (
                  <div key={idx} className="flex items-center space-x-1.5 text-slate-400">
                    <span
                      className="w-2 h-2 rounded-full shrink-0"
                      style={{ backgroundColor: fuelColors[item.fuel] || '#64748b' }}
                    />
                    <span>{item.fuel}: <strong className="text-slate-200">{item.percentage}%</strong></span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="p-4 rounded-lg bg-slate-900 text-xs text-slate-400">
            Grid API Connection Status: <span className="text-amber-400">{gridData?.connection_status || 'Unavailable'}</span>
          </div>
        )}
      </div>

      {/* SECTION 2: FACILITY SMART METER CONSUMPTION & TARIFFS */}
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2 border-b border-slate-800">
          <div className="flex items-center space-x-2">
            <BatteryCharging className="text-amber-400" size={20} />
            <h2 className="text-base font-bold text-white">Facility / Substation Power Consumption & Tariff Model</h2>
          </div>
          <span className={`px-2.5 py-0.5 rounded-full text-xs font-mono font-semibold ${
            isFacilitySimulated
              ? 'bg-amber-950/60 text-amber-300 border border-amber-800/80'
              : 'bg-emerald-950/60 text-emerald-300 border border-emerald-800/80'
          }`}>
            {isFacilitySimulated ? 'SIMULATED DEMONSTRATION CONSUMPTION' : 'CSV UPLOADED METER FEED'}
          </span>
        </div>

        {uploadResult && (
          <div className="p-4 rounded-xl bg-emerald-950/40 border border-emerald-500/30 text-xs text-emerald-300 space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-bold flex items-center space-x-1.5">
                <CheckCircle2 size={16} />
                <span>Dataset Ingested: {uploadResult.filename}</span>
              </span>
              <button onClick={() => setUploadResult(null)} className="text-slate-400 hover:text-white">✕</button>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px] pt-1">
              <div>Total Rows: <span className="font-bold">{uploadResult.total_rows_parsed}</span></div>
              <div>Ingested Sample: <span className="font-bold">{uploadResult.rows_ingested}</span></div>
              <div>Mean Power: <span className="font-bold">{uploadResult.mean_power} kW</span></div>
              <div>Anomalies Detected: <span className="font-bold text-red-400">{uploadResult.anomalies_detected_in_sample}</span></div>
            </div>
          </div>
        )}

        {/* Tariff & Consumption KPI Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
            <div className="flex justify-between items-center text-slate-400 mb-2">
              <span className="text-xs font-medium">Total Energy Consumed</span>
              <Zap size={18} className="text-amber-400" />
            </div>
            <div className="text-3xl font-extrabold text-amber-400">
              {consumptionSummary?.total_consumption_kwh != null ? `${consumptionSummary.total_consumption_kwh.toFixed(1)} kWh` : '--'}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              Calculated via: <span className="font-mono text-slate-300">Energy = ∫ P(t) dt</span>
            </div>
          </div>

          <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
            <div className="flex justify-between items-center text-slate-400 mb-2">
              <span className="text-xs font-medium">Estimated Tariff Cost</span>
              <DollarSign size={18} className="text-emerald-400" />
            </div>
            <div className="text-3xl font-extrabold text-emerald-400">
              ${consumptionSummary?.financial_estimates?.time_of_use_cost ?? '--'}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              Time-of-Use: <span className="font-mono text-slate-300">Peak ${consumptionSummary?.tariffs?.peak_rate_per_kwh}/kWh</span>
            </div>
          </div>

          <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
            <div className="flex justify-between items-center text-slate-400 mb-2">
              <span className="text-xs font-medium">Peak vs Off-Peak Ratio</span>
              <TrendingUp size={18} className="text-cyan-400" />
            </div>
            <div className="text-2xl font-extrabold text-white">
              {consumptionSummary?.peak_percentage ?? 0}% Peak
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              Peak: <span className="font-mono text-cyan-300">{consumptionSummary?.peak_consumption_kwh ?? 0} kWh</span> (12–18h)
            </div>
          </div>

          <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
            <div className="flex justify-between items-center text-slate-400 mb-2">
              <span className="text-xs font-medium">Active Load & Voltage</span>
              <Activity size={18} className="text-purple-400" />
            </div>
            <div className="text-2xl font-extrabold text-purple-400">
              {latest?.global_active_power != null ? `${latest.global_active_power.toFixed(2)} kW` : '--'}
            </div>
            <div className="text-[11px] text-slate-400 mt-1">
              RMS Voltage: <span className="font-mono text-slate-300">{latest?.voltage?.toFixed(1) || '230.0'} V</span>
            </div>
          </div>
        </div>

        {/* Electricity Power Trend Chart */}
        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <div className="flex justify-between items-center pb-3 border-b border-slate-800 mb-4">
            <h2 className="text-sm font-bold text-white">Active Electric Power Consumption Waveform (kW)</h2>
            <div className="flex items-center space-x-3 text-xs">
              <span className="flex items-center space-x-1.5 text-amber-400">
                <span className="w-2.5 h-2.5 rounded-full bg-amber-400"></span>
                <span>Active Power (kW)</span>
              </span>
              <span className="flex items-center space-x-1.5 text-red-400">
                <span className="w-2.5 h-2.5 rounded-full bg-red-400"></span>
                <span>2.80-Sigma Anomaly Threshold</span>
              </span>
            </div>
          </div>

          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id="elecGradFull" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.4}/>
                    <stop offset="95%" stopColor="#f59e0b" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="time" stroke="#64748b" tick={{ fontSize: 10 }} />
                <YAxis stroke="#64748b" tick={{ fontSize: 10 }} />
                <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: '12px' }} />
                <Area type="monotone" dataKey="power" name="Active Power (kW)" stroke="#f59e0b" strokeWidth={2} fillOpacity={1} fill="url(#elecGradFull)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Telemetry Ingestion Log */}
        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <h2 className="text-sm font-bold text-white mb-2">Recorded Electricity Telemetry Frames</h2>
          <div className="overflow-x-auto max-h-72 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-900/90 text-slate-400 uppercase font-semibold border-b border-slate-800 sticky top-0">
                <tr>
                  <th className="px-3 py-2">ID</th>
                  <th className="px-3 py-2">Timestamp</th>
                  <th className="px-3 py-2">Active Power (kW)</th>
                  <th className="px-3 py-2">Voltage (V)</th>
                  <th className="px-3 py-2">Sub-metering 1/2/3</th>
                  <th className="px-3 py-2">Data Source</th>
                  <th className="px-3 py-2">Anomaly Flag</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60 font-mono">
                {telemetry.slice(-15).reverse().map((t) => (
                  <tr key={t.id} className="hover:bg-slate-900/40">
                    <td className="px-3 py-2 text-cyan-400 font-bold">#{t.id}</td>
                    <td className="px-3 py-2 text-slate-400 text-[11px]">
                      {t.timestamp ? new Date(t.timestamp).toLocaleTimeString() : ''}
                    </td>
                    <td className="px-3 py-2 text-amber-400 font-bold">{t.global_active_power.toFixed(3)} kW</td>
                    <td className="px-3 py-2 text-slate-300">{t.voltage ? `${t.voltage.toFixed(1)} V` : '230.0 V'}</td>
                    <td className="px-3 py-2 text-slate-400 text-[10px]">
                      {t.sub_metering_1}/{t.sub_metering_2}/{t.sub_metering_3}
                    </td>
                    <td className="px-3 py-2">
                      <span className={`px-1.5 py-0.5 rounded text-[10px] ${
                        t.is_simulated ? 'bg-amber-500/20 text-amber-400' : 'bg-emerald-500/20 text-emerald-400'
                      }`}>
                        {t.is_simulated ? 'SIMULATED' : 'CSV INGEST'}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      {t.anomaly_flag ? (
                        <span className="px-1.5 py-0.5 rounded text-[10px] bg-red-500/20 text-red-400 font-sans font-semibold">
                          {t.anomaly_details || 'Outlier'}
                        </span>
                      ) : (
                        <span className="text-emerald-400 font-sans text-[11px]">Nominal</span>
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
