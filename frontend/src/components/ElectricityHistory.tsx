import React from 'react';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip } from 'recharts';

export const electricitySeries = [
  { key: 'global_active_power', label: 'Active power', unit: 'kW', color: '#f59e0b' },
  { key: 'voltage', label: 'Feeder voltage', unit: 'V', color: '#06b6d4' },
  { key: 'frequency_hz', label: 'Grid frequency', unit: 'Hz', color: '#a78bfa' },
  { key: 'global_intensity', label: 'Feeder current', unit: 'A', color: '#34d399' },
];

export function ElectricityHistory({ readings }: { readings: any[] }) {
  const data = readings.map(row => ({ ...row, time: new Date(row.timestamp).toLocaleTimeString() }));
  return <section aria-label="Persisted electricity history" className="space-y-3">
    <h2 className="text-sm font-bold text-white">Recorded electricity history</h2>
    <p className="text-xs text-slate-400">Stored observations only. Physical Simulations → Electricity → Step +1 records one simulated observation. Refresh only reads history. Scenario simulations are not measurements from a registered physical meter.</p>
    {data.length === 0 ? <p className="text-sm text-slate-400">No electricity telemetry yet. Step an electricity scenario or upload meter telemetry.</p> :
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {electricitySeries.map(series => <div key={series.key} className="p-4 rounded-xl bg-[#0b1220] border border-slate-800">
          <h3 className="text-xs font-semibold text-slate-200 mb-3">{series.label} ({series.unit})</h3>
          {data.some(row => typeof row[series.key] === 'number' && Number.isFinite(row[series.key])) ?
            <div className="h-56"><ResponsiveContainer width="100%" height="100%">
              <LineChart data={data}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="time" stroke="#94a3b8" tick={{ fontSize: 10 }} />
                <YAxis domain={['auto', 'auto']} stroke="#94a3b8" tick={{ fontSize: 10 }} width={55} />
                <Tooltip contentStyle={{ backgroundColor: '#0b1220', borderColor: '#334155', fontSize: 12 }} />
                <Line type="linear" dataKey={series.key} name={`${series.label} (${series.unit})`} stroke={series.color} strokeWidth={2} dot={{ r: 2 }} connectNulls={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer></div> : <p className="text-xs text-slate-400">No recorded {series.label.toLowerCase()} values. Missing measurements are not estimated.</p>}
        </div>)}
      </div>}
  </section>;
}
