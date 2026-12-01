import React, { useEffect, useState } from 'react';
import {
  Wrench,
  CheckCircle2,
  Clock,
  ShieldCheck,
  AlertTriangle,
  Play,
  RotateCcw,
  UserCheck,
  Layers,
  ArrowRight
} from 'lucide-react';
import { api } from '../services/api';

export const MitigationPage: React.FC = () => {
  const [actions, setActions] = useState<any[]>([]);
  const [findings, setFindings] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeFinding, setActiveFinding] = useState<any>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const [verifyNotes, setVerifyNotes] = useState('');
  const [approverName, setApproverName] = useState('Lead OT Security Officer');

  const loadData = async () => {
    try {
      setLoading(true);
      const [list, records] = await Promise.all([api.getFindings(), api.getRemediations()]);
      setActions(records);
      setFindings(list);
      if (list.length > 0 && !activeFinding) {
        setActiveFinding(list[0]);
      } else if (activeFinding) {
        const updated = list.find((f: any) => f.id === activeFinding.id);
        if (updated) setActiveFinding(updated);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleApprove = async (findingId: string) => {
    try {
      await api.approveRemediation(findingId, approverName);
      setActionNotice(`Remediation for ${findingId} approved. Awaiting implementation.`);
      await loadData();
    } catch (err: any) {
      alert(`Approval error: ${err.message}`);
    }
  };

  const handleVerify = async (findingId: string) => {
    try {
      const res = await api.verifyRemediation(findingId, approverName, verifyNotes);
      setActionNotice(`Verification Result: ${res.verification_passed ? 'PASSED (Marked Verified resolved)' : 'FAILED (Reopened)'}. Evidence: ${res.evidence}`);
      setVerifyNotes('');
      await loadData();
    } catch (err: any) {
      alert(`Verification error: ${err.message}`);
    }
  };

  const currentAction = actions.find(action => action.finding_id === activeFinding?.id);
  const recordAction = async (operation: () => Promise<any>, message: string) => {
    try {
      await operation();
      setActionNotice(message);
      await loadData();
    } catch (err) {
      setActionNotice(err instanceof Error ? err.message : 'Remediation update failed.');
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="pb-4 border-b border-slate-800">
        <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
          <Wrench className="text-cyan-400" size={24} />
          <span>Mitigation & Verification Center</span>
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Track remediation and recheck asset metadata findings. Other findings require independent verification.
        </p>
      </div>

      {actionNotice && (
        <div className="p-3.5 rounded-xl bg-cyan-950/40 border border-cyan-500/30 text-xs text-cyan-300 flex items-center justify-between">
          <span>{actionNotice}</span>
          <button onClick={() => setActionNotice(null)} className="text-slate-400 hover:text-white">✕</button>
        </div>
      )}

      {/* Workflow Guidance Steps */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
        <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
          <div className="font-bold text-slate-400 text-[10px] uppercase">Step 1</div>
          <div className="font-semibold text-white mt-1">Finding Created & Triaged</div>
          <div className="text-[11px] text-slate-500 mt-0.5">Automated rule or CVE detected.</div>
        </div>

        <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
          <div className="font-bold text-cyan-400 text-[10px] uppercase">Step 2</div>
          <div className="font-semibold text-white mt-1">Operational Approval</div>
          <div className="text-[11px] text-slate-500 mt-0.5">OT plant operator authorizes patch.</div>
        </div>

        <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
          <div className="font-bold text-amber-400 text-[10px] uppercase">Step 3</div>
          <div className="font-semibold text-white mt-1">Execution / Staging</div>
          <div className="text-[11px] text-slate-500 mt-0.5">Firmware or config applied in L2.</div>
        </div>

        <div className="p-3 rounded-xl bg-slate-900 border border-slate-800">
          <div className="font-bold text-emerald-400 text-[10px] uppercase">Step 4</div>
          <div className="font-semibold text-white mt-1">Cryptographic Verification</div>
          <div className="text-[11px] text-slate-500 mt-0.5">Recheck supported findings against inventory data.</div>
        </div>
      </div>

      {/* Main Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Findings Queue */}
        <div className="lg:col-span-2 space-y-3">
          <h2 className="text-sm font-bold text-white mb-2">Remediation Action Queue</h2>
          {findings.map((f) => {
            const isSelected = activeFinding?.id === f.id;
            return (
              <div
                key={f.id}
                onClick={() => setActiveFinding(f)}
                className={`p-4 rounded-xl border cursor-pointer transition ${
                  isSelected
                    ? 'bg-slate-900/90 border-cyan-500/80 shadow-md shadow-cyan-500/10'
                    : 'bg-[#0b1220] border-slate-800/80 hover:border-slate-700'
                }`}
              >
                <div className="flex justify-between items-start mb-2">
                  <div className="flex items-center space-x-2">
                    <span className="font-mono font-bold text-xs text-cyan-400">{f.id}</span>
                    <span className="text-xs font-semibold text-slate-200">{f.title}</span>
                  </div>
                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                    f.remediation_status === 'Verified resolved' ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30' :
                    f.remediation_status === 'In progress' ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/30' :
                    'bg-amber-500/20 text-amber-400 border border-amber-500/30'
                  }`}>
                    {f.remediation_status}
                  </span>
                </div>
                <p className="text-xs text-slate-400 line-clamp-1">{f.recommended_mitigation}</p>
                <div className="flex justify-between text-[11px] text-slate-500 mt-3 pt-2 border-t border-slate-800/50">
                  <span>Category: {f.category}</span>
                  <span className="font-mono text-slate-400">Risk Score: {f.risk_score?.toFixed(1)}</span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Right Active Workflow Action Panel */}
        <div className="lg:col-span-1">
          {activeFinding ? (
            <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 sticky top-20 space-y-4 shadow-lg">
              <div className="border-b border-slate-800 pb-3">
                <span className="text-[10px] font-mono text-cyan-400 font-bold uppercase">Workflow Actions</span>
                <h3 className="text-sm font-bold text-white mt-1">{activeFinding.title}</h3>
                <div className="text-xs text-slate-400 mt-1">
                  Current Status:{' '}
                  <span className="font-bold text-cyan-300">{activeFinding.remediation_status}</span>
                </div>
              </div>

              <div>
                <h4 className="text-xs font-semibold text-slate-300 mb-1">Recommended Mitigation</h4>
                <div className="p-2.5 rounded-lg bg-slate-900 text-xs text-slate-300 border border-slate-800 leading-relaxed">
                  {activeFinding.recommended_mitigation}
                </div>
              </div>

              <div>
                <h4 className="text-xs font-semibold text-slate-300 mb-1">Verification Method</h4>
                <div className="p-2.5 rounded-lg bg-slate-900 text-xs text-slate-400 border border-slate-800">
                  {activeFinding.verification_method}
                </div>
              </div>

              {/* Action Buttons based on state */}
              <div className="pt-2 space-y-2.5">
                {activeFinding.remediation_status === 'New' && (
                  <button
                    onClick={() => handleApprove(activeFinding.id)}
                    className="w-full flex items-center justify-center space-x-2 px-4 py-2.5 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-bold transition shadow-md"
                  >
                    <UserCheck size={15} />
                    <span>Approve Remediation Action</span>
                  </button>
                )}

                {activeFinding.historical_confirmation_unverified && (
                  <p className="text-xs text-amber-300">Historical confirmation lacks retained firmware applicability evidence.</p>
                )}
                {!activeFinding.verification_supported && (
                  <p className="text-xs text-amber-300">Independent verification is unsupported for this finding. Recorded completion is an operator action.</p>
                )}
                {currentAction?.status === 'Awaiting implementation' && (
                  <button className="text-xs text-cyan-300" onClick={() => recordAction(
                    () => api.startRemediation(activeFinding.id, approverName), 'Remediation started.'
                  )}>Start remediation</button>
                )}
                {currentAction?.status === 'In progress' && (
                  <button className="text-xs text-cyan-300" onClick={() => recordAction(
                    () => api.completeRemediation(activeFinding.id), 'Completion recorded without independent verification.'
                  )}>Record completion</button>
                )}
                {activeFinding.verification_supported && activeFinding.assurance_status !== 'Verified' && (
                  <div className="space-y-2 pt-2 border-t border-slate-800">
                    <label className="block text-[11px] text-slate-400">Attestation Notes</label>
                    <input
                      type="text"
                      placeholder="e.g. Patch applied, tested on testbench rack"
                      value={verifyNotes}
                      onChange={(e) => setVerifyNotes(e.target.value)}
                      className="w-full px-3 py-1.5 text-xs bg-slate-900 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-cyan-500"
                    />
                    <button
                      onClick={() => handleVerify(activeFinding.id)}
                      className="w-full flex items-center justify-center space-x-2 px-4 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold transition shadow-md"
                    >
                      <CheckCircle2 size={15} />
                      <span>Execute Verification Re-Check</span>
                    </button>
                  </div>
                )}

                {activeFinding.assurance_status === 'Verified' && (
                  <div className="p-3 rounded-lg bg-emerald-950/30 border border-emerald-500/40 text-center">
                    <CheckCircle2 className="mx-auto text-emerald-400 mb-1" size={22} />
                    <div className="text-xs font-bold text-emerald-300">Remediation Verified & Closed</div>
                    <div className="text-[10px] text-slate-400 mt-0.5">Recorded in tamper-evident audit log.</div>
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="p-8 text-center text-slate-500 bg-[#0b1220] rounded-xl border border-slate-800">
              Select a remediation item to review and approve.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
