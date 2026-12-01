import { SecurityAlerts } from "./SecurityAlerts";
import React from 'react';
import {
  Settings,
  Shield,
  Key,
  Database,
  ExternalLink,
  BookOpen,
  Info
} from 'lucide-react';

export const SettingsPage: React.FC = () => {
  const officialResources = [
    { name: 'NIST Operational Technology Security Guide (SP 800-82 r3)', url: 'https://csrc.nist.gov/pubs/sp/800/82/r3/final' },
    { name: 'NIST Cybersecurity Framework (CSF 2.0)', url: 'https://www.nist.gov/cyberframework' },
    { name: 'CISA Industrial Control Systems (ICS) Cybersecurity Advisories', url: 'https://www.cisa.gov/news-events/cybersecurity-advisories' },
    { name: 'OWASP Application Security Verification Standard (ASVS)', url: 'https://owasp.org/www-project-application-security-verification-standard/' },
    { name: 'BATADAL Water Infrastructure Research Benchmark', url: 'https://www.batadal.net/' },
    { name: 'UCI Individual Household Electric Power Consumption Dataset', url: 'https://archive.ics.uci.edu/dataset/235/individual+household+electric+power+consumption' }
  ];

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="pb-4 border-b border-slate-800">
        <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
          <Settings className="text-cyan-400" size={24} />
          <span>Platform Settings & Security Documentation</span>
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Cryptographic environment parameters, secret management policies, and official industrial reference guides.
        </p>
      </div>

      <SecurityAlerts />

      {/* Environment Security Overview */}
      <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
        <h2 className="text-sm font-bold text-white mb-2 flex items-center space-x-2">
          <Key size={16} className="text-cyan-400" />
          <span>Backend Environment Variables (Protected Storage)</span>
        </h2>
        <p className="text-xs text-slate-400 mb-4">
          All cryptographic keys and API tokens are retained exclusively in backend environment variables and are never leaked to frontend browser sessions.
        </p>

        <div className="space-y-2 text-xs font-mono">
          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800 flex justify-between items-center">
            <div>
              <span className="text-slate-200 font-bold">NVD_API_KEY</span>
              <div className="text-[11px] text-slate-500 font-sans">NIST National Vulnerability Database API Key</div>
            </div>
            <span className="text-[11px] px-2 py-0.5 rounded bg-slate-800 text-cyan-400 font-sans">Backend-Only Env</span>
          </div>

          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800 flex justify-between items-center">
            <div>
              <span className="text-slate-200 font-bold">TELEMETRY_HMAC_SECRET</span>
              <div className="text-[11px] text-slate-500 font-sans">ESP32 Sensor Frame Authentication Key</div>
            </div>
            <span className="text-[11px] px-2 py-0.5 rounded bg-slate-800 text-cyan-400 font-sans">Active In Production</span>
          </div>

          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800 flex justify-between items-center">
            <div>
              <span className="text-slate-200 font-bold">LLM_API_KEY</span>
              <div className="text-[11px] text-slate-500 font-sans">Configurable AI Assistant Provider Token</div>
            </div>
            <span className="text-[11px] px-2 py-0.5 rounded bg-slate-800 text-slate-400 font-sans">Optional (Fallback Active)</span>
          </div>

          <div className="p-3 rounded-lg bg-slate-900 border border-slate-800 flex justify-between items-center">
            <div>
              <span className="text-slate-200 font-bold">DATABASE_URL</span>
              <div className="text-[11px] text-slate-500 font-sans">Relational Database Engine (SQLite / PostgreSQL)</div>
            </div>
            <span className="text-[11px] px-2 py-0.5 rounded bg-slate-800 text-emerald-400 font-sans">Configured (tara.db)</span>
          </div>
        </div>
      </div>

      {/* Official Security References */}
      <div className="p-5 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
        <h2 className="text-sm font-bold text-white mb-2 flex items-center space-x-2">
          <BookOpen size={16} className="text-cyan-400" />
          <span>Official Industrial Cybersecurity Standards & Resources</span>
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mt-4">
          {officialResources.map((res, idx) => (
            <a
              key={idx}
              href={res.url}
              target="_blank"
              rel="noopener noreferrer"
              className="p-3.5 rounded-lg bg-slate-900 border border-slate-800 hover:border-cyan-500/50 transition group flex justify-between items-center text-xs"
            >
              <span className="font-semibold text-slate-200 group-hover:text-cyan-400 pr-2">{res.name}</span>
              <ExternalLink size={14} className="text-slate-500 group-hover:text-cyan-400 shrink-0" />
            </a>
          ))}
        </div>
      </div>
    </div>
  );
};
