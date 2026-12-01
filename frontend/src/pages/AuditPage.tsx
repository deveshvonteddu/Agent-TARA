import React, { useEffect, useState } from 'react';
import {
  FileCheck,
  ShieldCheck,
  AlertTriangle,
  RefreshCw,
  Hash,
  Link2,
  Clock,
  User,
  Info
} from 'lucide-react';
import { api } from '../services/api';

export const AuditPage: React.FC = () => {
  const [events, setEvents] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [verifyResult, setVerifyResult] = useState<any>(null);

  const loadData = async () => {
    try {
      setLoading(true);
      const list = await api.getAuditEvents();
      setEvents(list);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleVerify = async () => {
    try {
      setVerifying(true);
      const res = await api.verifyAuditIntegrity();
      setVerifyResult(res);
    } catch (err: any) {
      setVerifyResult({ is_valid: false, message: `Verification failed: ${err.message}` });
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
            <FileCheck className="text-cyan-400" size={24} />
            <span>Cryptographic Audit & Chain Integrity</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Tamper-evident SHA-256 hash chaining across all security actions, assessments, and operational signoffs.
          </p>
        </div>

        <button
          onClick={handleVerify}
          disabled={verifying}
          className="flex items-center space-x-2 px-4 py-2 text-xs font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white transition shadow-md shadow-emerald-600/20 disabled:opacity-50"
        >
          <ShieldCheck size={15} className={verifying ? 'animate-spin' : ''} />
          <span>{verifying ? 'Recalculating Hashes...' : 'Verify Cryptographic Integrity'}</span>
        </button>
      </div>

      {/* Honest Cryptographic Explanation Alert */}
      <div className="p-4 rounded-xl bg-slate-900 border border-slate-800 flex items-start space-x-3 text-xs text-slate-300">
        <Info size={18} className="text-cyan-400 shrink-0 mt-0.5" />
        <div className="leading-relaxed">
          <span className="font-bold text-white">Cryptographic Assurance & Limitations Disclosure:</span>
          {' '}A SHA-256 hash chain mathematically guarantees that any post-facto alteration, deletion, or reordering of logged events will be exposed upon traversal verification. However, an internal hash chain is not fully tamperproof if an adversary obtains root database access and recalculates the entire chain from the modified index forward without external notary checkpoints.
        </div>
      </div>

      {verifyResult && (
        <div className={`p-4 rounded-xl border text-xs flex items-center justify-between ${
          verifyResult.is_valid
            ? 'bg-emerald-950/40 border-emerald-500/40 text-emerald-300'
            : 'bg-red-950/40 border-red-500/40 text-red-300'
        }`}>
          <div className="flex items-center space-x-2">
            {verifyResult.is_valid ? <ShieldCheck size={18} /> : <AlertTriangle size={18} />}
            <span className="font-semibold">{verifyResult.message}</span>
          </div>
          <button onClick={() => setVerifyResult(null)} className="text-slate-400 hover:text-white">✕</button>
        </div>
      )}

      {/* Chain Stream */}
      <div className="space-y-4">
        <h2 className="text-sm font-bold text-white">Chronological Hash-Chained Audit Trail</h2>
        {events.length === 0 ? (
          <div className="p-8 text-center text-slate-500 bg-[#0b1220] rounded-xl border border-slate-800">
            No audit records found.
          </div>
        ) : (
          events.map((ev, idx) => (
            <div
              key={ev.id}
              className="p-4 rounded-xl bg-[#0b1220] border border-slate-800 hover:border-slate-700 transition space-y-2 text-xs"
            >
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 pb-2 border-b border-slate-800/60">
                <div className="flex items-center space-x-2">
                  <span className="font-mono font-bold text-cyan-400 text-xs px-2 py-0.5 rounded bg-slate-900 border border-slate-800">
                    Block #{ev.sequence}
                  </span>
                  <span className="font-bold text-white">{ev.event_type}</span>
                </div>
                <div className="flex items-center space-x-3 text-[11px] text-slate-400">
                  <span className="flex items-center space-x-1">
                    <User size={12} className="text-slate-500" />
                    <span>Actor: {ev.actor}</span>
                  </span>
                  <span>•</span>
                  <span>{new Date(ev.timestamp).toLocaleString()}</span>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-2 font-mono text-[11px] pt-1">
                <div className="p-2 rounded bg-slate-950/80 border border-slate-800/80 truncate">
                  <span className="text-slate-500">Prev Hash: </span>
                  <span className="text-slate-400 truncate">{ev.previous_hash}</span>
                </div>
                <div className="p-2 rounded bg-slate-950/80 border border-slate-800/80 truncate">
                  <span className="text-cyan-500">Block Hash: </span>
                  <span className="text-cyan-300 font-bold truncate">{ev.event_hash}</span>
                </div>
              </div>

              <div className="p-2 rounded bg-slate-900/60 text-[11px] font-mono text-slate-300 overflow-x-auto">
                <span className="text-slate-500 font-sans font-semibold">Payload: </span>
                <span>{ev.details_json}</span>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
