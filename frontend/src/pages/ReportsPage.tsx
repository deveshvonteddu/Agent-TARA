import React, { useEffect, useState } from 'react';
import {
  FileText,
  Download,
  Plus,
  RefreshCw,
  FileSpreadsheet,
  CheckCircle2,
  Clock,
  Shield,
  Layers
} from 'lucide-react';
import { api } from '../services/api';

export const ReportsPage: React.FC = () => {
  const [reports, setReports] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [reportType, setReportType] = useState('Executive');
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadReports = async () => {
    try {
      setLoading(true);
      const res = await api.getReports();
      setReports(res);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadReports();
  }, []);

  const handleGeneratePdf = async () => {
    try {
      setGenerating(true);
      const res = await api.generateReport(reportType, 'PDF');
      setStatusMsg(`Report generated successfully: ${res.filename}`);
      await loadReports();
    } catch (err: any) {
      setStatusMsg(`Error generating report: ${err.message}`);
    } finally {
      setGenerating(false);
    }
  };

  const handleDownload = async (action: () => Promise<void>) => {
    try {
      await action();
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : 'Report download failed.');
    }
  };

  return (
    <div className="space-y-6">
      <p className="text-xs text-slate-400">Downloaded PDFs are historical snapshots. Use current findings to review assurance status.</p>

      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
            <FileText className="text-cyan-400" size={24} />
            <span>Formal Reports & Assessment Exports</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Generate verifiable Executive Summaries, Technical Audit Reports (PDF), and Findings Matrix (CSV).
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <button
            onClick={() => handleDownload(api.exportFindings)}
            className="flex items-center space-x-1.5 px-3 py-2 text-xs font-semibold rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:text-white transition"
          >
            <FileSpreadsheet size={14} className="text-teal-400" />
            <span>Export Findings CSV</span>
          </button>
        </div>
      </div>

      {statusMsg && (
        <div className="p-3.5 rounded-xl bg-cyan-950/40 border border-cyan-500/30 text-xs text-cyan-300 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <CheckCircle2 size={16} />
            <span>{statusMsg}</span>
          </div>
          <button onClick={() => setStatusMsg(null)} className="text-slate-400 hover:text-white">✕</button>
        </div>
      )}

      {/* Generator Card */}
      <div className="p-6 rounded-xl bg-[#0b1220] border border-slate-800/80 shadow-md">
        <h2 className="text-sm font-bold text-white mb-2">Generate New Structured Security Report</h2>
        <p className="text-xs text-slate-400 mb-6">
          Compiled directly from persistent database records, verified CVE matches, and telemetry metrics.
        </p>

        <div className="flex flex-col sm:flex-row items-center gap-4">
          <div className="w-full sm:w-72">
            <label className="block text-[11px] text-slate-400 mb-1">Report Scope & Classification</label>
            <select
              value={reportType}
              onChange={(e) => setReportType(e.target.value)}
              className="w-full px-3 py-2 text-xs bg-slate-900 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-cyan-500"
            >
              <option value="Executive">Executive Posture Summary</option>
              <option value="Technical">Technical OT Vulnerability Audit</option>
              <option value="Water Infrastructure">Water Infrastructure Telemetry Report</option>
              <option value="Electricity Infrastructure">Electricity Metering & Anomaly Report</option>
            </select>
          </div>

          <div className="w-full sm:w-auto sm:self-end">
            <button
              onClick={handleGeneratePdf}
              disabled={generating}
              className="w-full sm:w-auto flex items-center justify-center space-x-2 px-5 py-2 text-xs font-bold rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white transition shadow-md shadow-cyan-600/20 disabled:opacity-50"
            >
              <FileText size={15} className={generating ? 'animate-spin' : ''} />
              <span>{generating ? 'Generating Document...' : 'Compile & Generate PDF'}</span>
            </button>
          </div>
        </div>
      </div>

      {/* Generated Reports Table */}
      <div className="rounded-xl bg-[#0b1220] border border-slate-800/80 overflow-hidden shadow-md">
        <div className="p-4 border-b border-slate-800">
          <h3 className="text-sm font-bold text-white">Generated Reports Archive</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-900/90 text-slate-400 uppercase font-semibold border-b border-slate-800">
              <tr>
                <th className="px-4 py-3">Report ID</th>
                <th className="px-4 py-3">Title & Classification</th>
                <th className="px-4 py-3">Format</th>
                <th className="px-4 py-3">Generated By</th>
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3 text-right">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {reports.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No reports generated yet. Click "Compile & Generate PDF" above.
                  </td>
                </tr>
              ) : (
                reports.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-900/40 transition">
                    <td className="px-4 py-3 font-mono font-bold text-cyan-400">{r.id}</td>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-200">{r.title}</div>
                      <div className="text-[10px] text-slate-400">{r.report_type}</div>
                    </td>
                    <td className="px-4 py-3">
                      <span className="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-slate-800 text-slate-300">
                        {r.format}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-300">{r.generated_by}</td>
                    <td className="px-4 py-3 text-slate-400 font-mono text-[11px]">
                      {new Date(r.generated_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => handleDownload(() => api.downloadReport(r.id))}
                        className="inline-flex items-center space-x-1 px-3 py-1 text-xs font-semibold rounded bg-slate-800 hover:bg-slate-700 text-cyan-400 transition"
                      >
                        <Download size={13} />
                        <span>Download</span>
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
