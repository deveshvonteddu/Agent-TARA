import React, { useEffect, useState } from 'react';
import {
  Network,
  ShieldCheck,
  Lock,
  Layers,
  CheckCircle2,
  AlertTriangle,
  Server,
  ArrowRight
} from 'lucide-react';
import { api } from '../services/api';
import { purdueLevel } from '../services/inventory';

export const NetworkSecurityPage: React.FC = () => {
  const [assets, setAssets] = useState<any[]>([]);
  const [inventoryError, setInventoryError] = useState('Loading inventory.');
  const refreshInventory = () => {
    setInventoryError('Loading inventory.');
    return api.getAssets().then(data => { setAssets(data); setInventoryError(''); })
      .catch(() => setInventoryError('Inventory unavailable; counts are not verified.'));
  };

  useEffect(() => {
    refreshInventory();
  }, []);

  const purdueZones = [
    { level: 'Level 4', name: 'Enterprise Network', desc: 'Corporate IT, business logistics, external internet access', color: 'border-blue-500/40 bg-blue-950/20 text-blue-400' },
    { level: 'Level 3.5', name: 'Industrial DMZ (IDMZ)', desc: 'Firewalls, jump hosts, data historian proxies, patching relays', color: 'border-purple-500/40 bg-purple-950/20 text-purple-400' },
    { level: 'Level 3', name: 'Site Operations & SCADA', desc: 'Engineering workstations, plant historian, HMI supervisory consoles', color: 'border-cyan-500/40 bg-cyan-950/20 text-cyan-400' },
    { level: 'Level 2', name: 'Area Supervisory Control', desc: 'PLC controllers, RTUs, safety instrumented systems (SIS)', color: 'border-teal-500/40 bg-teal-950/20 text-teal-400' },
    { level: 'Level 1 / 0', name: 'Field Devices & Physical Process', desc: 'Sensors (HC-SR04, flowmeter YF-S201), actuators, pumps, smart meters', color: 'border-emerald-500/40 bg-emerald-950/20 text-emerald-400' }
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="pb-4 border-b border-slate-800">
        <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
          <Network className="text-cyan-400" size={24} />
          <span>Network & Access Security (Purdue Model)</span>
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          NIST SP 800-82 & IEC 62443 industrial control systems network segmentation and role-based access control.
        </p>
      </div>

      {/* Purdue Model Visualizer */}
      <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
        <h2 className="text-sm font-bold text-white mb-2">Purdue Model OT Network Zoning Architecture</h2>
        <button type="button" onClick={refreshInventory} className="text-xs text-cyan-300 mb-2">Refresh inventory</button>
        {inventoryError && <p role="status" className="text-xs text-amber-300">{inventoryError}</p>}
        <p className="text-xs text-slate-400 mb-6">
          Inventory zone assignments, not proof of firewall enforcement or verified network segmentation. L0/L1 and L4/L5 are grouped; unknown zones remain unclassified.
        </p>

        <div className="space-y-3">
          {purdueZones.map((zone) => {
            const matchedAssets = assets.filter((a) => purdueLevel(a.network_zone) === zone.level);
            return (
              <div key={zone.level} className={`p-4 rounded-xl border ${zone.color} transition hover:bg-slate-900/60`}>
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-2">
                  <div className="flex items-center space-x-2.5">
                    <span className="font-mono font-bold text-xs px-2 py-0.5 rounded bg-slate-950/80 border border-slate-700">
                      {zone.level}
                    </span>
                    <h3 className="font-bold text-sm text-white">{zone.name}</h3>
                  </div>
                  <span className="text-xs font-semibold text-slate-300">
                    {inventoryError ? 'Count unavailable' : `${matchedAssets.length} Assets Registered`}
                  </span>
                </div>
                <p className="text-xs text-slate-400 mb-2">{zone.desc}</p>

                {matchedAssets.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-2 border-t border-slate-800/50">
                    {matchedAssets.map((a) => (
                      <span key={a.id} className="px-2 py-0.5 rounded bg-slate-900 text-[10px] font-mono text-slate-300 border border-slate-800">
                        {a.id} ({a.name})
                      </span>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
        {!inventoryError && <p className="text-xs text-slate-400 mt-3">Inventory total: {assets.length}. Unclassified: {assets.filter(a => purdueLevel(a.network_zone) === 'Unclassified').length}. Counts describe configured inventory only.</p>}
      </div>

      {/* Access Control & Protocol Policy */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Protocol Security Checklist */}
        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <h2 className="text-sm font-bold text-white mb-3 flex items-center space-x-2">
            <Lock size={16} className="text-cyan-400" />
            <span>Industrial Protocol Hardening Checklist</span>
          </h2>
          <div className="space-y-3 text-xs">
            <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800 flex justify-between items-center">
              <div>
                <div className="font-semibold text-white">Modbus TCP Port 502 Inspection</div>
                <div className="text-slate-400 text-[11px]">Enforce deep packet inspection; restrict write coils to authorized engineering IPs.</div>
              </div>
              <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-bold text-[10px]">RECOMMENDATION</span>
            </div>

            <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800 flex justify-between items-center">
              <div>
                <div className="font-semibold text-white">HMAC-SHA256 Telemetry Ingestion</div>
                <div className="text-slate-400 text-[11px]">Signed gateway frames are verified; authorized Operator/Admin manual ingestion is a separate supported path.</div>
              </div>
              <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 font-bold text-[10px]">SUPPORTED</span>
            </div>

            <div className="p-3 rounded-lg bg-slate-900/80 border border-slate-800 flex justify-between items-center">
              <div>
                <div className="font-semibold text-white">Anti-Replay Timestamp Validation</div>
                <div className="text-slate-400 text-[11px]">Non-simulated water ingress checks sequence monotonicity and the backend-configured timestamp tolerance.</div>
              </div>
              <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-400 font-bold text-[10px]">ACTIVE</span>
            </div>
          </div>
        </div>

        {/* Role-Based Access Control (RBAC) Matrix */}
        <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
          <h2 className="text-sm font-bold text-white mb-3 flex items-center space-x-2">
            <ShieldCheck size={16} className="text-teal-400" />
            <span>Role-Based Access Control (RBAC) Matrix</span>
          </h2>
          <div className="space-y-2 text-xs">
            <div className="p-2.5 rounded-lg bg-slate-900/80 border border-slate-800 flex justify-between items-center">
              <div>
                <span className="font-bold text-cyan-400">Administrator</span>
                <div className="text-slate-400 text-[11px]">Asset administration, assessments, reports, audit verification and supported operational actions.</div>
              </div>
              <span className="text-emerald-400 font-mono text-xs">Full Permissions</span>
            </div>

            <div className="p-2.5 rounded-lg bg-slate-900/80 border border-slate-800 flex justify-between items-center">
              <div>
                <span className="font-bold text-teal-400">Security Analyst</span>
                <div className="text-slate-400 text-[11px]">Execute assessments, query CVEs, evaluate risk, generate reports.</div>
              </div>
              <span className="text-slate-300 font-mono text-xs">Analyst Scope</span>
            </div>

            <div className="p-2.5 rounded-lg bg-slate-900/80 border border-slate-800 flex justify-between items-center">
              <div>
                <span className="font-bold text-amber-400">OT Operator</span>
                <div className="text-slate-400 text-[11px]">Monitor/ingest telemetry and manage remediation workflows. Independent verification is limited to supported evidence rechecks.</div>
              </div>
              <span className="text-slate-300 font-mono text-xs">Operational Scope</span>
            </div>

            <div className="p-2.5 rounded-lg bg-slate-900/80 border border-slate-800 flex justify-between items-center">
              <div>
                <span className="font-bold text-slate-400">Read-Only Viewer</span>
                <div className="text-slate-400 text-[11px]">View dashboards and verified audit logs without modification rights.</div>
              </div>
              <span className="text-slate-500 font-mono text-xs">Read-Only</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
