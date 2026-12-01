import React, { useEffect, useState } from 'react';
import {
  Boxes,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Server,
  Database,
  Sliders,
  ExternalLink,
  ShieldAlert,
  Bot
} from 'lucide-react';
import { api } from '../services/api';

export const IntegrationsPage: React.FC = () => {
  const [integrations, setIntegrations] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [loadError, setLoadError] = useState('');
  const [testResults, setTestResults] = useState<{ [key: string]: any }>({});

  const loadData = async () => {
    try {
      setLoading(true);
      setLoadError('');
      const res = await api.getIntegrationsStatus();
      setIntegrations(res);
    } catch (err) {
      setLoadError('Could not refresh integration state. Any retained values are historical, not current connectivity verification.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleTestConnection = async (id: string) => {
    try {
      setTestingId(id);
      const res = await api.testIntegration(id);
      setTestResults((prev) => ({ ...prev, [id]: res }));
      await loadData();
    } catch (err: any) {
      setTestResults((prev) => ({
        ...prev,
        [id]: { success: false, message: `Test failed: ${err.message}` }
      }));
    } finally {
      setTestingId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
            <Boxes className="text-cyan-400" size={24} />
            <span>Data Feeds & Integration Hub</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Real-time status monitoring, API testbench, and configuration state across external intelligence and OT gateways.
          </p>
        </div>

        <button
          onClick={loadData}
          className="flex items-center space-x-1.5 px-3 py-2 text-xs font-semibold rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:text-white transition"
        >
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          <span>Refresh All Feeds</span>
        </button>
      </div>

      {loadError && <p role="alert" className="text-xs text-amber-300">{loadError}</p>}
      {/* Integration Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {integrations.map((item) => {
          const testRes = testResults[item.id];
          const isTesting = testingId === item.id;
          const isHealthy = testRes?.success === true;

          return (
            <div
              key={item.id}
              className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md flex flex-col justify-between space-y-4"
            >
              <div>
                <div className="flex justify-between items-start mb-2">
                  <div>
                    <h3 className="font-bold text-white text-sm">{item.service_name}</h3>
                    <div className="text-[10px] font-mono text-cyan-400 mt-0.5">ID: {item.id}</div>
                  </div>
                  <span className={`px-2.5 py-0.5 rounded text-[10px] font-bold ${
                    isHealthy
                      ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
                      : 'bg-amber-500/20 text-amber-400 border border-amber-500/30'
                  }`}>
                    {item.status === 'Healthy' ? 'Previously verified' : item.status}
                  </span>
                </div>

                <div className="space-y-1.5 text-xs text-slate-400 mt-3 pt-2 border-t border-slate-800/60">
                  <div>
                    <span className="text-slate-500">Config: </span>
                    <span className="font-mono text-slate-300">{item.config_requirements}</span>
                  </div>
                  <p>{item.verification_scope || 'Configured does not mean connected or fresh. Run an explicit check; stored counts can include cached or demonstration data.'}</p>
                  <div>
                    <span className="text-slate-500">Freshness / Records: </span>
                    <span className="text-slate-300">{item.records_retrieved} records • {item.data_freshness}</span>
                  </div>
                  {item.last_successful_sync && (
                    <div className="text-[11px] text-slate-500 font-mono">
                      Last successful check/sync: {new Date(item.last_successful_sync).toLocaleString()}
                    </div>
                  )}
                  {item.last_error && (
                    <div className="text-[11px] text-red-400 font-mono bg-red-950/20 p-2 rounded border border-red-900/30">
                      Error: {item.last_error}
                    </div>
                  )}
                </div>

                {testRes && (
                  <div className={`mt-3 p-2.5 rounded-lg text-xs font-mono border ${
                    testRes.success
                      ? 'bg-emerald-950/30 border-emerald-500/30 text-emerald-300'
                      : 'bg-red-950/30 border-red-500/30 text-red-300'
                  }`}>
                    Last check result: {testRes.message}
                  </div>
                )}
              </div>

              <div className="pt-2 border-t border-slate-800/60 flex justify-between items-center">
                <button
                  onClick={() => handleTestConnection(item.id)}
                  disabled={isTesting}
                  className="px-3.5 py-1.5 text-xs font-semibold rounded-lg bg-slate-800 hover:bg-slate-700 text-cyan-400 border border-slate-700 transition flex items-center space-x-1.5 disabled:opacity-50"
                >
                  <RefreshCw size={13} className={isTesting ? 'animate-spin' : ''} />
                  <span>{isTesting ? 'Checking...' : 'Run Integration Check'}</span>
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
