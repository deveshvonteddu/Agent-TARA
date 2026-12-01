import React, { useState, useEffect } from 'react';
import {
  Brain,
  Cpu,
  BarChart3,
  Sliders,
  CheckCircle,
  AlertTriangle,
  RefreshCw,
  Search,
  Activity,
  Layers,
  ArrowRight,
  ShieldAlert,
  Info
} from 'lucide-react';
import { api } from '../services/api';
import { featureLabel } from '../services/featureLabels';

export const MLAnalyticsPage: React.FC = () => {
  const [models, setModels] = useState<any[]>([]);
  const [selectedModel, setSelectedModel] = useState<any>(null);
  const [loading, setLoading] = useState(true);

  // Playground state
  const [playgroundDomain, setPlaygroundDomain] = useState<'water' | 'electricity'>('water');
  const [waterLevel, setWaterLevel] = useState<number>(3.2);
  const [waterFlow, setWaterFlow] = useState<number>(25.0);
  const [waterPressure, setWaterPressure] = useState<number>(3.8);
  const [chlorine, setChlorine] = useState<number>(1.2);

  const [elecPower, setElecPower] = useState<number>(52.0);
  const [elecVoltage, setElecVoltage] = useState<number>(230.0);
  const [elecCurrent, setElecCurrent] = useState<number>(230.0);
  const [elecFreq, setElecFreq] = useState<number>(50.0);
  const [elecThd, setElecThd] = useState<number>(1.8);

  const [inferenceResult, setInferenceResult] = useState<any>(null);
  const [inferring, setInferring] = useState<boolean>(false);
  const [inferenceError, setInferenceError] = useState('');
  const metrics = selectedModel?.metrics_json ? JSON.parse(selectedModel.metrics_json) : {};
  const formatMetric = (value: unknown) => typeof value === 'number' ? value.toFixed(3) : '—';

  useEffect(() => {
    loadModels();
  }, []);

  const loadModels = async () => {
    setLoading(true);
    try {
      const modelsData = await api.getModels();
      setModels(modelsData || []);
      if (modelsData && modelsData.length > 0) {
        setSelectedModel(modelsData[0]);
      }
    } catch (err) {
      console.error('Failed to load ML models:', err);
    } finally {
      setLoading(false);
    }
  };

  const runPlaygroundInference = async () => {
    setInferring(true);
    setInferenceError('');
    setInferenceResult(null);
    try {
      let features: number[] = [];
      if (playgroundDomain === 'water') {
        features = [waterLevel, 3.2, 4.0, 3.5, 3.0, 4.5, 3.8, waterFlow, 100, 100, 100, 100, 100, 100, 100, 100, 100, 100, 35, waterPressure, 3.8, 4.0, 3.6, 4.2, 0.45, chlorine];
      } else {
        features = [elecPower, elecPower * 0.25, elecVoltage, elecCurrent, 0.94, elecFreq, elecThd, 46.5];
      }

      const res = await api.runPredict(playgroundDomain, features, 'detector_and_classifier');
      setInferenceResult(res);
    } catch (err) {
      setInferenceError(err instanceof Error ? err.message : 'Inference failed');
    } finally {
      setInferring(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <div className="flex items-center space-x-3">
            <div className="p-2 bg-cyan-500/10 rounded-lg border border-cyan-500/20 text-cyan-400">
              <Brain size={22} />
            </div>
            <div>
              <h1 className="text-xl font-bold text-white tracking-tight">AI/ML Model Registry & Telemetry Analytics</h1>
              <p className="text-xs text-slate-400 mt-0.5">
                Research models trained on synthetic water and electricity telemetry.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center space-x-3">
          <button
            onClick={loadModels}
            className="flex items-center space-x-1.5 px-3 py-1.5 text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg border border-slate-700 transition"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            <span>Reload Artifacts</span>
          </button>
        </div>
      </div>

      {/* Main Two-Column Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Column: Registered Models Table & Metrics */}
        <div className="lg:col-span-7 space-y-6">
          <div className="bg-[#0b1324] border border-slate-800/80 rounded-xl shadow-sm overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
              <h2 className="text-sm font-bold text-white flex items-center space-x-2">
                <Layers size={16} className="text-cyan-400" />
                <span>Model Registry</span>
              </h2>
              <span className="text-xs text-slate-400">{models.length} Models Loaded</span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-900/60 text-slate-400 font-semibold border-b border-slate-800/80">
                  <tr>
                    <th className="px-4 py-3">Model Name</th>
                    <th className="px-3 py-3">Domain</th>
                    <th className="px-3 py-3">Algorithm</th>
                    <th className="px-3 py-3">Status</th>
                    <th className="px-3 py-3">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/60">
                  {models.map((m) => {
                    const isSelected = selectedModel && selectedModel.id === m.id;
                    return (
                      <tr
                        key={m.id}
                        onClick={() => setSelectedModel(m)}
                        className={`cursor-pointer transition ${
                          isSelected ? 'bg-cyan-950/30 text-white font-medium' : 'hover:bg-slate-800/30 text-slate-300'
                        }`}
                      >
                        <td className="px-4 py-3">
                          <div className="font-medium text-slate-200">{m.name}</div>
                          <div className="text-[10px] text-slate-500 font-mono">{m.id}</div>
                        </td>
                        <td className="px-3 py-3">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-semibold ${
                            m.domain === 'Water' ? 'bg-cyan-950/80 text-cyan-300' : 'bg-amber-950/80 text-amber-300'
                          }`}>
                            {m.domain}
                          </span>
                        </td>
                        <td className="px-3 py-3 text-slate-400 truncate max-w-[140px]">{m.algorithm}</td>
                        <td className="px-3 py-3">
                          <span className="flex items-center space-x-1 text-emerald-400">
                            <CheckCircle size={12} />
                            <span>{m.status}</span>
                          </span>
                        </td>
                        <td className="px-3 py-3">
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedModel(m);
                            }}
                            className="px-2 py-1 text-[11px] rounded bg-slate-800 hover:bg-slate-700 text-slate-200"
                          >
                            Details
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Selected Model Performance Breakdown */}
          {selectedModel && (
            <div className="bg-[#0b1324] border border-slate-800/80 rounded-xl p-5 shadow-sm space-y-4">
              <div className="flex items-center justify-between pb-3 border-b border-slate-800">
                <div>
                  <h3 className="text-sm font-bold text-white">{selectedModel.name}</h3>
                  <div className="text-xs text-slate-400 mt-0.5">
                    Dataset: <span className="text-slate-300">{selectedModel.training_dataset}</span>
                  </div>
                </div>
                <span className="px-2 py-1 rounded bg-slate-800 text-xs font-mono text-cyan-400">
                  {selectedModel.version}
                </span>
              </div>

              {/* Metrics Display */}
              <div>
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2">
                  Held-Out Chronological Test Metrics
                </h4>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {Object.entries(metrics.f1_score == null
                    ? { Accuracy: metrics.accuracy, 'Macro F1': metrics.macro_f1, 'Weighted F1': metrics.weighted_f1 }
                    : { Precision: metrics.precision, Recall: metrics.recall, F1: metrics.f1_score, 'ROC-AUC': metrics.roc_auc }
                  ).map(([label, value]) => (
                    <div key={label} className="bg-slate-900/60 p-3 rounded-lg border border-slate-800/80">
                      <div className="text-[11px] text-slate-400">{label}</div>
                      <div className="text-lg font-bold text-white mt-0.5">{formatMetric(value)}</div>
                    </div>
                  ))}
                </div>
                {metrics.unseen_test_classes?.length > 0 && (
                  <p className="text-xs text-amber-300 mt-3">
                    Test classes absent from training: {metrics.unseen_test_classes.join(', ')}
                  </p>
                )}
              </div>

              {/* Model Transparency & Limitations */}
              <div className="p-3 bg-slate-900/40 rounded-lg border border-slate-800 text-xs text-slate-300">
                <div className="font-semibold text-slate-200 mb-1 flex items-center space-x-1.5">
                  <Info size={14} className="text-cyan-400" />
                  <span>Engineering Limitations & Calibrations</span>
                </div>
                <p className="text-slate-400 leading-relaxed">{selectedModel.limitations}</p>
              </div>
            </div>
          )}
        </div>

        {/* Right Column: Live Real-Time Inference Playground */}
        <div className="lg:col-span-5 space-y-6">
          <div className="bg-[#0b1324] border border-slate-800/80 rounded-xl p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <h2 className="text-sm font-bold text-white flex items-center space-x-2">
                <Sliders size={16} className="text-cyan-400" />
                <span>Live Inference Playground</span>
              </h2>
              <div className="flex bg-slate-900 p-0.5 rounded-lg border border-slate-800 text-xs">
                <button
                  onClick={() => {
                    setPlaygroundDomain('water');
                    setInferenceResult(null);
                  }}
                  className={`px-3 py-1 rounded font-semibold transition ${
                    playgroundDomain === 'water' ? 'bg-cyan-600 text-slate-950' : 'text-slate-400 hover:text-white'
                  }`}
                >
                  Water
                </button>
                <button
                  onClick={() => {
                    setPlaygroundDomain('electricity');
                    setInferenceResult(null);
                  }}
                  className={`px-3 py-1 rounded font-semibold transition ${
                    playgroundDomain === 'electricity' ? 'bg-amber-600 text-slate-950' : 'text-slate-400 hover:text-white'
                  }`}
                >
                  Electricity
                </button>
              </div>
            </div>

            {/* Inputs by Domain */}
            {playgroundDomain === 'water' ? (
              <div className="space-y-3 text-xs">
                <div>
                  <div className="flex justify-between text-slate-300 mb-1 font-medium">
                    <span>Tank Level (m):</span>
                    <span className="font-mono text-cyan-400">{waterLevel.toFixed(2)} m</span>
                  </div>
                  <input
                    type="range"
                    min="0.5"
                    max="7.0"
                    step="0.1"
                    value={waterLevel}
                    onChange={(e) => setWaterLevel(parseFloat(e.target.value))}
                    className="w-full accent-cyan-500 cursor-pointer"
                  />
                  <div className="flex justify-between text-[10px] text-slate-500">
                    <span>0.5m (Drain)</span>
                    <span>3.2m (Nominal)</span>
                    <span>6.0m (Overflow)</span>
                  </div>
                </div>

                <div>
                  <div className="flex justify-between text-slate-300 mb-1 font-medium">
                    <span>Discharge Flow Rate (L/s):</span>
                    <span className="font-mono text-cyan-400">{waterFlow.toFixed(1)} L/s</span>
                  </div>
                  <input
                    type="range"
                    min="0.0"
                    max="180.0"
                    step="1.0"
                    value={waterFlow}
                    onChange={(e) => setWaterFlow(parseFloat(e.target.value))}
                    className="w-full accent-cyan-500 cursor-pointer"
                  />
                </div>

                <div>
                  <div className="flex justify-between text-slate-300 mb-1 font-medium">
                    <span>Junction Pressure (bar):</span>
                    <span className="font-mono text-cyan-400">{waterPressure.toFixed(2)} bar</span>
                  </div>
                  <input
                    type="range"
                    min="0.5"
                    max="7.0"
                    step="0.1"
                    value={waterPressure}
                    onChange={(e) => setWaterPressure(parseFloat(e.target.value))}
                    className="w-full accent-cyan-500 cursor-pointer"
                  />
                </div>

                <div>
                  <div className="flex justify-between text-slate-300 mb-1 font-medium">
                    <span>Free Chlorine Residual (mg/L):</span>
                    <span className="font-mono text-cyan-400">{chlorine.toFixed(2)} mg/L</span>
                  </div>
                  <input
                    type="range"
                    min="0.2"
                    max="5.0"
                    step="0.1"
                    value={chlorine}
                    onChange={(e) => setChlorine(parseFloat(e.target.value))}
                    className="w-full accent-cyan-500 cursor-pointer"
                  />
                </div>
              </div>
            ) : (
              <div className="space-y-3 text-xs">
                <div>
                  <div className="flex justify-between text-slate-300 mb-1 font-medium">
                    <span>Bus Voltage (V RMS):</span>
                    <span className="font-mono text-amber-400">{elecVoltage.toFixed(1)} V</span>
                  </div>
                  <input
                    type="range"
                    min="160"
                    max="290"
                    step="1"
                    value={elecVoltage}
                    onChange={(e) => setElecVoltage(parseFloat(e.target.value))}
                    className="w-full accent-amber-500 cursor-pointer"
                  />
                  <div className="flex justify-between text-[10px] text-slate-500">
                    <span>175V (Sag)</span>
                    <span>230V (Nominal)</span>
                    <span>275V (Surge)</span>
                  </div>
                </div>

                <div>
                  <div className="flex justify-between text-slate-300 mb-1 font-medium">
                    <span>Active Power (kW):</span>
                    <span className="font-mono text-amber-400">{elecPower.toFixed(1)} kW</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="160"
                    step="1"
                    value={elecPower}
                    onChange={(e) => setElecPower(parseFloat(e.target.value))}
                    className="w-full accent-amber-500 cursor-pointer"
                  />
                </div>

                <div>
                  <div className="flex justify-between text-slate-300 mb-1 font-medium">
                    <span>Grid Frequency (Hz):</span>
                    <span className="font-mono text-amber-400">{elecFreq.toFixed(2)} Hz</span>
                  </div>
                  <input
                    type="range"
                    min="48.0"
                    max="52.0"
                    step="0.05"
                    value={elecFreq}
                    onChange={(e) => setElecFreq(parseFloat(e.target.value))}
                    className="w-full accent-amber-500 cursor-pointer"
                  />
                </div>

                <div>
                  <div className="flex justify-between text-slate-300 mb-1 font-medium">
                    <span>Total Harmonic Distortion THD (%):</span>
                    <span className="font-mono text-amber-400">{elecThd.toFixed(1)} %</span>
                  </div>
                  <input
                    type="range"
                    min="0.5"
                    max="20.0"
                    step="0.5"
                    value={elecThd}
                    onChange={(e) => setElecThd(parseFloat(e.target.value))}
                    className="w-full accent-amber-500 cursor-pointer"
                  />
                </div>
              </div>
            )}

            <button
              onClick={runPlaygroundInference}
              disabled={inferring}
              className="w-full py-2.5 px-4 rounded-lg bg-gradient-to-r from-cyan-600 to-teal-500 hover:from-cyan-500 hover:to-teal-400 font-bold text-slate-950 text-xs shadow-md shadow-cyan-500/20 transition flex items-center justify-center space-x-2"
            >
              <Activity size={16} className={inferring ? 'animate-spin' : ''} />
              <span>{inferring ? 'Evaluating Telemetry...' : 'Run Detector and Classifier'}</span>
            </button>

            <p className="text-xs text-slate-400">
              The playground fills the remaining channels with demonstration values. Isolation Forest controls the alert.
              XGBoost reports its classification separately.
              Scores are not probabilities of compromise or the five-factor TARA finding risk.
              Feature labels describe synthetic dataset channels; PU/T/J identifiers are not verified names of registered equipment.
            </p>
            {inferenceError && <p role="alert" className="text-xs text-red-300">{inferenceError}</p>}

            {/* Inference Results Card */}
            {inferenceResult && (
              <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 space-y-3 mt-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-2">
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                      inferenceResult.is_anomaly
                        ? 'bg-red-950 text-red-300 border border-red-800'
                        : 'bg-emerald-950 text-emerald-300 border border-emerald-800'
                    }`}>
                      {inferenceResult.is_anomaly ? 'ANOMALY FLAGGED' : 'NO ANOMALY FLAGGED'}
                    </span>
                    <span className="text-xs text-slate-400">{inferenceResult.diagnostic_label}</span>
                  </div>
                  <div className="text-right">
                    <span className="text-[10px] text-slate-400">Normalized anomaly score (0–100)</span>
                    <div className="text-lg font-black text-cyan-400">{inferenceResult.ml_risk_score}</div>
                  </div>
                </div>

                <div className="text-xs text-slate-200 leading-relaxed">
                  {inferenceResult.explanation}
                </div>
                <p className="text-xs text-slate-400">
                  {inferenceResult.classification?.model} classified this sample as {inferenceResult.classification?.label}.
                </p>

                {inferenceResult.top_contributing_features && inferenceResult.top_contributing_features.length > 0 && (
                  <div>
                    <div className="text-[10px] uppercase font-bold text-slate-400 mb-1">
                      Top Contributing Feature Deviations:
                    </div>
                    <div className="space-y-1">
                      {inferenceResult.top_contributing_features.map((f: any, idx: number) => (
                        <div key={idx} className="flex justify-between text-[11px] bg-slate-950/60 px-2 py-1 rounded">
                          <span className="font-mono text-slate-300">{featureLabel(f.feature)}</span>
                          <span className="text-amber-400 font-bold">+{f.deviation_sigma} σ</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="p-2.5 rounded bg-slate-950/80 border border-slate-800 text-[11px] text-slate-300">
                  <span className="text-cyan-400 font-bold">Recommended Mitigation: </span>
                  {inferenceResult.recommended_mitigation}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
