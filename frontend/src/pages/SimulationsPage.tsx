import React, { useState, useEffect, useRef } from 'react';
import {
  Sliders,
  Play,
  Pause,
  RotateCcw,
  FastForward,
  ChevronRight,
  ShieldAlert,
  Droplets,
  Zap,
  Activity,
  CheckCircle,
  AlertTriangle,
  Flame,
  Info,
  ExternalLink
} from 'lucide-react';
import { api } from '../services/api';

export const SimulationsPage: React.FC = () => {
  const [scenarios, setScenarios] = useState<any[]>([]);
  const [activeScenario, setActiveScenario] = useState<any>(null);
  const [activeDomain, setActiveDomain] = useState<'Water' | 'Electricity'>('Water');
  const [filterDomain, setFilterDomain] = useState<'All' | 'Water' | 'Electricity'>('All');
  
  const [simState, setSimState] = useState<any>(null);
  const [isPlaying, setIsPlaying] = useState<boolean>(false);
  const [playbackSpeed, setPlaybackSpeed] = useState<number>(1.0);
  const [stepNumber, setStepNumber] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(true);

  const [error, setError] = useState('');
  const [lab, setLab] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const commandPending = useRef(false);

  const showState = (state: any) => {
    setSimState(state);
    setActiveScenario(state.scenario);
    setActiveDomain(state.domain === 'water' ? 'Water' : 'Electricity');
    setStepNumber(state.step);
    setIsPlaying(state.is_running);
  };

  const loadScenarios = async () => {
    setLoading(true);
    setError('');
    try {
      const [data, state] = await Promise.all([api.getSimulationScenarios(), api.getSimulationState()]);
      setScenarios([...data.water_scenarios, ...data.electricity_scenarios]);
      setLab(data.standalone_lab);
      showState(state);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load simulation.');
    } finally {
      setLoading(false);
    }
  };

  const runCommand = async (operation: () => Promise<any>, stopPlaybackOnError = false) => {
    if (commandPending.current) return;
    commandPending.current = true;
    setBusy(true);
    setError('');
    try {
      showState(await operation());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Simulation command failed.');
      if (stopPlaybackOnError) setIsPlaying(false);
    } finally {
      commandPending.current = false;
      setBusy(false);
    }
  };

  const selectScenario = (id: string) => runCommand(() => api.selectSimulationScenario(id));
  const stepSim = () => runCommand(api.stepSimulation, true);
  const handleControl = (action: string, value?: number) =>
    runCommand(() => api.controlSimulation(action, value));

  useEffect(() => {
    loadScenarios();
  }, []);

  useEffect(() => {
    if (!isPlaying || loading) return;
    const timer = setInterval(stepSim, 1200 / playbackSpeed);
    return () => clearInterval(timer);
  }, [isPlaying, loading, playbackSpeed]);

  const filteredScenarios = scenarios.filter((s) => {
    if (filterDomain === 'All') return true;
    return s.domain.toLowerCase() === filterDomain.toLowerCase();
  });

  const waterState = simState?.state || {};
  const elecState = simState?.state || {};
  const presentation = simState?.presentation || {};

  return (
    <div className="space-y-6">
      {error && <p role="alert" className="text-sm text-amber-300">{error}</p>}
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <div className="flex items-center space-x-3">
            <div className="p-2 bg-cyan-500/10 rounded-lg border border-cyan-500/20 text-cyan-400">
              <Sliders size={22} />
            </div>
            <div>
              <h1 className="text-xl font-bold text-white tracking-tight">Industrial Physical Infrastructure Simulator</h1>
              <p className="text-xs text-slate-400 mt-0.5">
                28 Cyber-Physical Scenarios (15 Municipal Water + 13 Electrical Distribution Grid) with Presentation Playback.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center space-x-3">
          {lab?.available ? <a
            href={lab.url}
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center space-x-1.5 px-3 py-1.5 text-xs font-semibold bg-cyan-950/60 hover:bg-cyan-900/60 text-cyan-300 rounded-lg border border-cyan-700/50 transition"
          >
            <span>Open Standalone Port 8050</span>
            <ExternalLink size={13} />
          </a> : <p className="text-xs text-amber-300 max-w-sm">{lab?.message || 'Standalone lab availability has not been checked.'}</p>}
        </div>
      </div>

      {/* Presentation Controls Toolbar */}
      <div className="bg-[#0b1324] border border-slate-800/80 rounded-xl p-4 shadow-sm flex flex-col md:flex-row items-center justify-between gap-4">
        {/* Playback Controls */}
        <div className="flex items-center space-x-2">
          <button
            disabled={busy || loading}
            onClick={() => {
              if (isPlaying) {
                handleControl('pause');
              } else {
                handleControl('resume');
              }
            }}
            className="px-3.5 py-1.5 bg-gradient-to-r from-cyan-600 to-teal-500 hover:from-cyan-500 hover:to-teal-400 text-slate-950 rounded-lg font-bold text-xs flex items-center space-x-1.5 shadow"
          >
            {isPlaying ? <Pause size={14} /> : <Play size={14} />}
            <span>{isPlaying ? 'Pause' : 'Play Simulation'}</span>
          </button>

          <button
            disabled={busy || loading}
            onClick={() => stepSim()}
            className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg font-semibold text-xs border border-slate-700 flex items-center space-x-1"
          >
            <ChevronRight size={14} />
            <span>Step +1</span>
          </button>

          <button
            disabled={busy || loading}
            onClick={() => handleControl('reset')}
            className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg font-semibold text-xs border border-slate-700 flex items-center space-x-1"
          >
            <RotateCcw size={13} />
            <span>Reset</span>
          </button>

          <button
            onClick={() => setPlaybackSpeed(playbackSpeed === 1.0 ? 2.0 : 1.0)}
            className="px-2.5 py-1.5 bg-slate-800 hover:bg-slate-700 text-cyan-400 rounded-lg font-mono text-xs border border-slate-700 flex items-center space-x-1"
          >
            <FastForward size={13} />
            <span>{playbackSpeed}x</span>
          </button>
        </div>

        {/* Live Presentation Step Indicator */}
        <div className="flex items-center space-x-4 w-full md:w-auto">
          <div className="text-right">
            <span className="text-[10px] text-slate-400 uppercase font-mono tracking-wider">Tick Counter</span>
            <div className="text-sm font-bold font-mono text-white">Tick #{stepNumber}</div>
          </div>
          <div className="h-6 w-px bg-slate-800 hidden sm:block"></div>
          <div className="flex items-center space-x-2">
            <span className={`w-2.5 h-2.5 rounded-full ${
              presentation.status === 'Critical' ? 'bg-red-500 animate-ping' : (
                presentation.status === 'Warning' ? 'bg-amber-400 animate-pulse' : 'bg-emerald-400'
              )
            }`}></span>
            <span className="text-xs font-semibold text-slate-200">{presentation.title || 'Nominal Progress'}</span>
          </div>
        </div>
      </div>

      {/* Presentation Narrative Caption Card */}
      {presentation.caption && (
        <div className="p-4 rounded-xl bg-gradient-to-r from-slate-900 via-[#0d172c] to-slate-900 border border-cyan-500/30 flex items-start space-x-3 shadow-md">
          <div className="p-2 bg-cyan-500/20 rounded-lg text-cyan-400 shrink-0 mt-0.5">
            <Activity size={18} />
          </div>
          <div className="flex-1">
            <div className="flex items-center space-x-2 text-xs font-bold uppercase tracking-wider text-cyan-400">
              <span>Presentation Timeline Narrative</span>
              <span>•</span>
              <span className="text-slate-400 font-normal">Step {stepNumber}</span>
            </div>
            <p className="text-xs text-slate-200 mt-1 leading-relaxed font-medium">
              {presentation.caption}
            </p>
          </div>
        </div>
      )}

      {/* Main Grid: Scenarios List (Left) + Interactive SVG Visualizer & Telemetry (Right) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Scenarios Selection Sidebar */}
        <div className="lg:col-span-4 bg-[#0b1324] border border-slate-800/80 rounded-xl p-4 shadow-sm flex flex-col h-[700px]">
          <div className="flex items-center justify-between pb-3 border-b border-slate-800">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-300">
              Scenarios ({filteredScenarios.length})
            </h2>
            <div className="flex space-x-1 text-xs">
              {(['All', 'Water', 'Electricity'] as const).map((dom) => (
                <button
                  key={dom}
                  onClick={() => setFilterDomain(dom)}
                  className={`px-2 py-0.5 rounded text-[11px] font-semibold transition ${
                    filterDomain === dom ? 'bg-cyan-600 text-slate-950' : 'bg-slate-800 text-slate-300 hover:text-white'
                  }`}
                >
                  {dom}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-1.5 overflow-y-auto flex-1 mt-3 pr-1">
            {filteredScenarios.map((s) => {
              const isSelected = activeScenario && activeScenario.id === s.id;
              const isWater = s.domain.toLowerCase() === 'water';
              return (
                <button
                  key={s.id}
                  disabled={busy || loading}
                  onClick={() => selectScenario(s.id)}
                  className={`w-full text-left p-3 rounded-lg border transition ${
                    isSelected
                      ? 'bg-cyan-950/40 border-cyan-500/60 text-white shadow-sm'
                      : 'bg-slate-950/40 border-slate-800/80 text-slate-300 hover:bg-slate-800/40'
                  }`}
                >
                  <div className="flex items-center justify-between text-xs font-semibold">
                    <span className="truncate pr-2">{s.name}</span>
                    <span className={`px-1.5 py-0.5 rounded text-[9px] font-mono shrink-0 ${
                      isWater ? 'bg-cyan-950 text-cyan-300 border border-cyan-800' : 'bg-amber-950 text-amber-300 border border-amber-800'
                    }`}>
                      {s.domain}
                    </span>
                  </div>
                  <div className="flex items-center justify-between mt-1 text-[11px] text-slate-400">
                    <span className="truncate max-w-[180px]">{s.category}</span>
                    <span className={`font-mono font-bold ${
                      s.risk_score >= 80 ? 'text-red-400' : (s.risk_score >= 60 ? 'text-orange-400' : 'text-emerald-400')
                    }`}>
                      Risk {s.risk_score}
                    </span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Interactive Visualizer & Actuators */}
        <div className="lg:col-span-8 space-y-6">
          {/* Interactive SVG Diagram Container */}
          <div className="bg-[#0b1324] border border-slate-800/80 rounded-xl p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div>
                <span className="text-xs font-semibold text-cyan-400 uppercase tracking-wider">
                  {activeDomain} Industrial Topology Schematic
                </span>
                <h3 className="text-base font-bold text-white mt-0.5">
                  {activeScenario?.name || 'Nominal Infrastructure Schematic'}
                </h3>
              </div>

              {/* Direct Actuators */}
              <div className="flex items-center space-x-2">
                {activeDomain === 'Water' ? (
                  <>
                    <button
                      disabled={busy || loading}
                      onClick={() => handleControl(waterState.pump_throttled ? 'restore_pump' : 'throttle_pump', waterState.pump_throttled ? undefined : 600)}
                      className="px-2.5 py-1 text-xs rounded bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
                    >
                      {waterState.pump_throttled ? 'Restore PU1' : 'Throttle PU1'}
                    </button>
                    <button
                      disabled={busy || loading}
                      onClick={() => handleControl(waterState.valve_status === 'CLOSED' ? 'open_valve' : 'close_valve')}
                      className="px-2.5 py-1 text-xs rounded bg-red-950 hover:bg-red-900 text-red-300 border border-red-800 font-semibold"
                    >
                      {waterState.valve_status === 'CLOSED' ? 'Open Valve V2' : 'Close Valve V2'}
                    </button>
                  </>
                ) : (
                  <>
                    <button
                      disabled={busy || loading}
                      onClick={() => handleControl('trip_breaker')}
                      className="px-2.5 py-1 text-xs rounded bg-red-950 hover:bg-red-900 text-red-300 border border-red-800 font-semibold"
                    >
                      Trip Breaker 52-1
                    </button>
                    <button
                      disabled={busy || loading}
                      onClick={() => handleControl('close_breaker')}
                      className="px-2.5 py-1 text-xs rounded bg-emerald-950 hover:bg-emerald-900 text-emerald-300 border border-emerald-800 font-semibold"
                    >
                      Close Breaker
                    </button>
                  </>
                )}
              </div>
            </div>

            {/* SVG Schematic Canvas */}
            <div className="w-full h-80 bg-slate-950/90 rounded-xl border border-slate-800 p-4 flex items-center justify-center relative overflow-hidden">
              {activeDomain === 'Water' ? (
                /* Water Distribution SVG */
                <svg className="w-full h-full" viewBox="0 0 700 240">
                  <defs>
                    <linearGradient id="waterGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#06b6d4" stopOpacity="0.8" />
                      <stop offset="100%" stopColor="#0891b2" stopOpacity="0.3" />
                    </linearGradient>
                    <pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
                      <path d="M 20 0 L 0 0 0 20" fill="none" stroke="#1e293b" strokeWidth="0.5" />
                    </pattern>
                  </defs>
                  <rect width="100%" height="100%" fill="url(#grid)" />

                  {/* Water Tank */}
                  {(() => {
                    const level = waterState.water_level_m || 3.2;
                    const fillH = Math.min(130, Math.max(15, (level / 7.0) * 140));
                    const isHazard = level > 5.5 || level < 1.0;
                    return (
                      <>
                        <rect x="250" y="40" width="180" height="150" rx="10" fill="#0f172a" stroke="#475569" strokeWidth="3" />
                        <rect x="253" y={187 - fillH} width="174" height={fillH} rx="6" fill={isHazard ? '#ef4444' : 'url(#waterGrad)'} />
                        <text x="340" y="115" textAnchor="middle" fill="#f8fafc" fontSize="13" fontWeight="bold">Reservoir Tank T-1</text>
                        <text x="340" y="135" textAnchor="middle" fill="#38bdf8" fontSize="12" fontFamily="monospace" fontWeight="bold">
                          {level.toFixed(2)} m
                        </text>
                        {/* Ultrasonic Sensor Cone */}
                        <polygon points="325,40 355,40 370,80 310,80" fill="#38bdf8" fillOpacity="0.15" />
                        <circle cx="340" cy="40" r="7" fill="#38bdf8" />
                        <text x="340" y="32" textAnchor="middle" fill="#94a3b8" fontSize="9">Sensor T-2</text>
                      </>
                    );
                  })()}

                  {/* Inlet Pipe with Flow Animation */}
                  <line x1="40" y1="75" x2="250" y2="75" stroke="#0ea5e9" strokeWidth="8" strokeDasharray="8 6" className={isPlaying ? 'animate-pulse' : ''} />
                  <text x="70" y="65" fill="#94a3b8" fontSize="10">Raw Intake (115 L/s)</text>

                  {/* Intake Pump PU-1 */}
                  <circle cx="140" cy="75" r="22" fill="#1e293b" stroke="#38bdf8" strokeWidth="2.5" />
                  <text x="140" y="80" textAnchor="middle" fill="#38bdf8" fontSize="11" fontWeight="bold">PU-1</text>
                  <text x="140" y="112" textAnchor="middle" fill="#64748b" fontSize="9">{waterState.pump_rpm || 1450} RPM</text>

                  {/* Outlet Pipe */}
                  <line x1="430" y1="165" x2="660" y2="165" stroke="#0ea5e9" strokeWidth="8" strokeDasharray="8 6" />

                  {/* Discharge Valve V-2 */}
                  <polygon
                    points="520,153 544,177 520,177 544,153"
                    fill={waterState.valve_status === 'CLOSED' ? '#ef4444' : '#10b981'}
                    stroke="#f8fafc"
                    strokeWidth="1.5"
                  />
                  <text x="532" y="145" textAnchor="middle" fill="#cbd5e1" fontSize="10" fontWeight="bold">V-2 ({waterState.valve_status || 'OPEN'})</text>

                  {/* Chlorine Chemical Injection */}
                  <line x1="340" y1="210" x2="340" y2="190" stroke="#a855f7" strokeWidth="4" />
                  <rect x="315" y="210" width="50" height="20" rx="4" fill="#581c87" stroke="#c084fc" strokeWidth="1" />
                  <text x="340" y="224" textAnchor="middle" fill="#f3e8ff" fontSize="9" fontWeight="bold">NaOCl Cl₂</text>
                </svg>
              ) : (
                /* Electricity Substation SVG */
                <svg className="w-full h-full" viewBox="0 0 700 240">
                  <rect width="100%" height="100%" fill="#070d19" />

                  {/* 11kV Substation Busbar */}
                  <line x1="80" y1="60" x2="620" y2="60" stroke="#f59e0b" strokeWidth="9" />
                  <text x="350" y="48" textAnchor="middle" fill="#fbbf24" fontSize="13" fontWeight="bold">
                    Primary 11kV Substation Busbar (50.00 Hz)
                  </text>

                  {/* Main Transformer TR-01 */}
                  <line x1="220" y1="65" x2="220" y2="110" stroke="#f59e0b" strokeWidth="5" />
                  <circle cx="220" cy="130" r="24" fill="none" stroke="#38bdf8" strokeWidth="3.5" />
                  <circle cx="220" cy="160" r="24" fill="none" stroke="#38bdf8" strokeWidth="3.5" />
                  <text x="220" y="148" textAnchor="middle" fill="#f8fafc" fontSize="11" fontWeight="bold">TR-01</text>
                  <text x="220" y="200" textAnchor="middle" fill="#94a3b8" fontSize="10">{elecState.substation_temp_c || 46.5}°C</text>

                  {/* Vacuum Circuit Breaker 52-1 */}
                  <line x1="400" y1="65" x2="400" y2="115" stroke="#f59e0b" strokeWidth="5" />
                  <rect
                    x="375"
                    y="115"
                    width="50"
                    height="45"
                    rx="8"
                    fill="#1e293b"
                    stroke={elecState.breaker_status === 'TRIPPED' ? '#ef4444' : '#10b981'}
                    strokeWidth="2.5"
                  />
                  <text
                    x="400"
                    y="142"
                    textAnchor="middle"
                    fill={elecState.breaker_status === 'TRIPPED' ? '#ef4444' : '#10b981'}
                    fontSize="11"
                    fontWeight="bold"
                  >
                    {elecState.breaker_status || 'CLOSED'}
                  </text>
                  <text x="400" y="175" textAnchor="middle" fill="#94a3b8" fontSize="10">CB 52-1</text>

                  {/* AMI Smart Meter */}
                  <line x1="540" y1="65" x2="540" y2="120" stroke="#f59e0b" strokeWidth="5" />
                  <rect x="515" y="120" width="50" height="35" rx="6" fill="#0f172a" stroke="#06b6d4" strokeWidth="2" />
                  <text x="540" y="142" textAnchor="middle" fill="#06b6d4" fontSize="10" fontFamily="monospace" fontWeight="bold">AMI</text>
                  <text x="540" y="170" textAnchor="middle" fill="#64748b" fontSize="9">Smart Meter</text>

                  {/* Real-time Electrical Parameters Overlay */}
                  <rect x="250" y="205" width="200" height="26" rx="6" fill="#0f172a" stroke="#334155" strokeWidth="1" />
                  <text x="350" y="222" textAnchor="middle" fill="#38bdf8" fontSize="11" fontFamily="monospace" fontWeight="bold">
                    V: {elecState.voltage_v || 230.2}V | P: {elecState.active_power_kw || 52.4}kW
                  </text>
                </svg>
              )}
            </div>

            {/* Live Telemetry KPI Cards */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2">
              <div className="bg-slate-900/60 p-3 rounded-lg border border-slate-800">
                <span className="text-[11px] text-slate-400">
                  {activeDomain === 'Water' ? 'Water Level' : 'Feeder Voltage'}
                </span>
                <div className="text-xl font-bold text-white mt-0.5">
                  {activeDomain === 'Water'
                    ? `${(waterState.water_level_m || 3.2).toFixed(2)} m`
                    : `${(elecState.voltage_v || 230.2).toFixed(1)} V`}
                </div>
              </div>

              <div className="bg-slate-900/60 p-3 rounded-lg border border-slate-800">
                <span className="text-[11px] text-slate-400">
                  {activeDomain === 'Water' ? 'Flow Rate' : 'Active Power'}
                </span>
                <div className="text-xl font-bold text-cyan-400 mt-0.5">
                  {activeDomain === 'Water'
                    ? `${(waterState.flow_rate_lps || 25.0).toFixed(1)} L/s`
                    : `${(elecState.active_power_kw || 52.4).toFixed(1)} kW`}
                </div>
              </div>

              <div className="bg-slate-900/60 p-3 rounded-lg border border-slate-800">
                <span className="text-[11px] text-slate-400">
                  {activeDomain === 'Water' ? 'Residual Chlorine' : 'Grid Frequency'}
                </span>
                <div className="text-xl font-bold text-purple-400 mt-0.5">
                  {activeDomain === 'Water'
                    ? `${(waterState.free_chlorine_mg_l || 1.25).toFixed(2)} mg/L`
                    : `${(elecState.frequency_hz || 50.0).toFixed(2)} Hz`}
                </div>
              </div>

              <div className="bg-slate-900/60 p-3 rounded-lg border border-slate-800">
                <span className="text-[11px] text-slate-400">Risk Severity</span>
                <div className={`text-xl font-bold mt-0.5 ${
                  activeScenario?.severity === 'Critical' ? 'text-red-400' : (
                    activeScenario?.severity === 'High' ? 'text-orange-400' : 'text-emerald-400'
                  )
                }`}>
                  {activeScenario?.severity || 'Nominal'}
                </div>
              </div>
            </div>

            {/* Scenario Description & Operational Actions */}
            <div className="p-4 rounded-xl bg-slate-900/40 border border-slate-800 space-y-2">
              <div className="text-xs font-bold uppercase tracking-wider text-slate-400">
                Scenario Technical Description
              </div>
              <p className="text-xs text-slate-300 leading-relaxed">
                {activeScenario?.description}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
