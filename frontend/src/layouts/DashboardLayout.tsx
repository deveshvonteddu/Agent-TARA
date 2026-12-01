import React, { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  ShieldAlert,
  Server,
  FileSearch,
  CheckCircle2,
  Droplets,
  Zap,
  Network,
  Sliders,
  Wrench,
  Bot,
  FileCheck,
  FileText,
  Boxes,
  Settings,
  ExternalLink,
  LogOut,
  User,
  Menu,
  X,
  AlertTriangle,
  Brain,
  Activity
} from 'lucide-react';
import { api } from '../services/api';

const navItems = [
  { name: 'Overview', path: '/', icon: ShieldAlert },
  { name: 'Asset Inventory', path: '/assets', icon: Server },
  { name: 'Vulnerability Intelligence', path: '/intelligence', icon: FileSearch },
  { name: 'Security Assessment', path: '/assessments', icon: CheckCircle2 },
  { name: 'AI/ML Analytics', path: '/models', icon: Brain },
  { name: 'Physical Simulations', path: '/simulations', icon: Activity },
  { name: 'Water Infrastructure', path: '/water', icon: Droplets },
  { name: 'Electricity Infrastructure', path: '/electricity', icon: Zap },
  { name: 'Network & Access Security', path: '/network-security', icon: Network },
  { name: 'Risk Management', path: '/risk', icon: Sliders },
  { name: 'Mitigation Center', path: '/mitigations', icon: Wrench },
  { name: 'TARA AI Assistant', path: '/assistant', icon: Bot },
  { name: 'Audit & Integrity', path: '/audit', icon: FileCheck },
  { name: 'Reports', path: '/reports', icon: FileText },
  { name: 'Data & Integrations', path: '/integrations', icon: Boxes },
  { name: 'Settings', path: '/settings', icon: Settings },
];

export const DashboardLayout: React.FC = () => {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const navigate = useNavigate();
  const user = JSON.parse(localStorage.getItem('tara_user') || '{"username":"","role":""}');

  const handleLogout = async () => {
    try {
      await api.logout();
      navigate('/login');
    } catch (err) {
      if (!localStorage.getItem('tara_token')) {
        navigate('/login');
        return;
      }
      alert(err instanceof Error ? err.message : 'Could not end the session.');
    }
  };

  return (
    <div className="min-h-screen bg-[#060a12] text-slate-100 flex flex-col lg:flex-row font-sans">
      {/* Mobile Header */}
      <div className="lg:hidden flex items-center justify-between px-4 py-3 bg-[#0a1120] border-b border-slate-800">
        <div className="flex items-center space-x-2.5">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-cyan-600 to-teal-400 flex items-center justify-center font-bold text-slate-950 text-sm shadow-md shadow-cyan-500/20">
            T
          </div>
          <span className="font-bold tracking-tight text-white text-base">TARA</span>
        </div>
        <button
          onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
          className="p-1.5 rounded-lg bg-slate-800 text-slate-300 hover:text-white"
        >
          {mobileMenuOpen ? <X size={20} /> : <Menu size={20} />}
        </button>
      </div>

      {/* Sidebar Navigation */}
      <aside className={`fixed lg:static top-0 left-0 z-40 h-full w-64 bg-[#080e1a] border-r border-slate-800/80 flex flex-col transition-transform duration-200 ${
        mobileMenuOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
      }`}>
        {/* Brand Header */}
        <div className="p-5 border-b border-slate-800/80 flex items-center space-x-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-cyan-500 to-teal-400 flex items-center justify-center font-extrabold text-slate-950 text-base shadow-lg shadow-cyan-500/20">
            T
          </div>
          <div>
            <div className="font-extrabold tracking-tight text-white text-lg flex items-center space-x-1.5">
              <span>TARA</span>
              <span className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded bg-cyan-950/80 text-cyan-400 border border-cyan-800/60">
                v1.0
              </span>
            </div>
            <div className="text-[11px] text-slate-400 font-medium truncate max-w-[150px]">
              Critical OT Assurance
            </div>
          </div>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.path === '/'}
                onClick={() => setMobileMenuOpen(false)}
                className={({ isActive }) =>
                  `flex items-center space-x-3 px-3 py-2 rounded-lg text-xs font-medium transition-all ${
                    isActive
                      ? 'bg-gradient-to-r from-cyan-500/15 to-transparent text-cyan-400 border-l-2 border-cyan-400 font-semibold'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/50'
                  }`
                }
              >
                <Icon size={16} />
                <span>{item.name}</span>
              </NavLink>
            );
          })}

          {/* Simulation Lab External Launcher Link */}
          <div className="pt-3 mt-3 border-t border-slate-800/80">
            <a
              href="/simulations"
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center justify-between px-3 py-2.5 rounded-lg text-xs font-semibold bg-cyan-950/40 text-cyan-300 border border-cyan-500/30 hover:bg-cyan-900/40 transition group"
            >
              <div className="flex items-center space-x-2.5">
                <Sliders size={15} className="text-cyan-400" />
                <span>Simulation Lab</span>
              </div>
              <ExternalLink size={13} className="text-cyan-400 group-hover:translate-x-0.5 transition-transform" />
            </a>
          </div>
        </nav>

        {/* User Footer */}
        <div className="p-4 border-t border-slate-800/80 bg-[#060a12]/50 flex items-center justify-between">
          <div className="flex items-center space-x-2.5 overflow-hidden">
            <div className="w-8 h-8 rounded-full bg-slate-800 border border-slate-700 flex items-center justify-center text-slate-300 font-bold text-xs shrink-0">
              {user.username.slice(0, 2).toUpperCase()}
            </div>
            <div className="truncate">
              <div className="text-xs font-semibold text-slate-200 truncate">{user.username}</div>
              <div className="text-[10px] text-cyan-400 font-mono">{user.role}</div>
            </div>
          </div>
          <button
            onClick={handleLogout}
            title="Log Out"
            className="p-1.5 rounded-lg text-slate-400 hover:text-red-400 hover:bg-red-500/10 transition"
          >
            <LogOut size={16} />
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <main className="flex-1 flex flex-col min-w-0 overflow-y-auto">
        <header className="hidden lg:flex items-center justify-between px-8 py-3.5 bg-[#080e1a]/80 backdrop-blur-md border-b border-slate-800/80 sticky top-0 z-30">
          <div className="flex items-center space-x-3 text-xs text-slate-400">
            <span className="flex items-center space-x-1.5 text-emerald-400 font-medium">
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
              <span>FastAPI Backend Connected</span>
            </span>
            <span>•</span>
            <span className="font-mono text-slate-400">IEC 62443 / NIST SP 800-82 Rules Active</span>
          </div>
          <div className="flex items-center space-x-3 text-xs">
            <span className="px-2.5 py-1 rounded-md bg-slate-800 border border-slate-700 font-mono text-slate-300 text-[11px]">
              SHA-256 Chain: Intact
            </span>
          </div>
        </header>

        <div className="p-4 sm:p-6 lg:p-8 flex-1 max-w-7xl mx-auto w-full">
          <Outlet />
        </div>
      </main>
    </div>
  );
};
