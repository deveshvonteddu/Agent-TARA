import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Server,
  Plus,
  Search,
  Upload,
  CheckCircle2,
  AlertCircle,
  Trash2,
  Play,
  Activity,
  Network,
  MapPin,
  RefreshCw
} from 'lucide-react';
import { api } from '../services/api';

export const AssetsPage: React.FC = () => {
  const [assets, setAssets] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [domainFilter, setDomainFilter] = useState('');
  const [critFilter, setCritFilter] = useState('');
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [importNotice, setImportNotice] = useState<string | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [assessingId, setAssessingId] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);
  const navigate = useNavigate();

  // Form State
  const initialForm = {
    id: '',
    name: '',
    asset_type: 'PLC',
    domain: 'Water',
    manufacturer: '',
    product_model: '',
    software_version: 'v1.0.0',
    ip_address: '',
    location: '',
    description: '',
    network_zone: 'Control Zone (L2)',
    criticality: 'High',
    status: 'Operational'
  };

  const [formData, setFormData] = useState(initialForm);

  const loadAssets = async (overrideFilters?: { search?: string; domain?: string; criticality?: string }) => {
    try {
      setLoading(true);
      const searchVal = overrideFilters?.search !== undefined ? overrideFilters.search : search;
      const domainVal = overrideFilters?.domain !== undefined ? overrideFilters.domain : domainFilter;
      const critVal = overrideFilters?.criticality !== undefined ? overrideFilters.criticality : critFilter;

      const res = await api.getAssets({
        search: searchVal ? searchVal.trim() : undefined,
        domain: domainVal ? domainVal.trim() : undefined,
        criticality: critVal ? critVal.trim() : undefined
      });
      setAssets(res);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAssets();
  }, [domainFilter, critFilter]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    loadAssets();
  };

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateError(null);
    setCreating(true);
    try {
      // Basic IP format validation if entered
      if (formData.ip_address && formData.ip_address.trim()) {
        const ipRegex = /^(?:[0-9]{1,3}\.){3}[0-9]{1,3}$/;
        if (!ipRegex.test(formData.ip_address.trim())) {
          throw new Error('Invalid IP address format. Expected IPv4 notation (e.g., 192.168.1.50).');
        }
      }

      // 1. Send registration payload to backend
      const createdAsset = await api.createAsset(formData);

      // 2. Strict confirmation check: verify backend committed record and generated/persisted ID
      if (!createdAsset || !createdAsset.id) {
        throw new Error('Backend registration failed to confirm persistent asset creation.');
      }

      // 3. Reset form and close modal
      setShowCreateModal(false);
      setFormData(initialForm);

      // 4. Reset filters so newly created asset is guaranteed visible in active inventory
      setSearch('');
      setDomainFilter('');
      setCritFilter('');

      // 5. Display success notification ONLY after verified database commit
      setActionNotice(`Asset '${createdAsset.name}' (${createdAsset.id}) successfully registered and committed to database!`);

      // 6. Reload inventory to display the persisted asset
      await loadAssets({ search: '', domain: '', criticality: '' });
    } catch (err: any) {
      setCreateError(err.message || 'Failed to register asset.');
    } finally {
      setCreating(false);
    }
  };

  const handleCsvUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await api.importAssetsCsv(file);
      setImportNotice(`Imported ${res.imported_count} assets successfully!`);
      loadAssets();
    } catch (err: any) {
      setImportNotice(`CSV Import Error: ${err.message}`);
    }
  };

  const handleDelete = async (id: string, name: string) => {
    if (confirm(`Permanently remove asset '${name}' (${id}) from active inventory?`)) {
      try {
        await api.deleteAsset(id);
        setActionNotice(`Asset '${name}' (${id}) removed from inventory.`);
        loadAssets();
      } catch (err: any) {
        alert(`Deletion failed: ${err.message}`);
      }
    }
  };

  const handleRunAssessmentOnAsset = async (assetId: string, assetName: string) => {
    try {
      setAssessingId(assetId);
      const res = await api.runAssessments(assetId);
      setActionNotice(`Targeted Assessment complete for '${assetName}': ${res.new_findings_created} new finding(s) identified.`);
      await loadAssets();
    } catch (err: any) {
      alert(`Assessment failed: ${err.message}`);
    } finally {
      setAssessingId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center space-x-2.5">
            <Server className="text-cyan-400" size={24} />
            <span>Industrial Asset Inventory</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Registered OT PLCs, sensors, RTUs, smart meters, and critical network infrastructure nodes.
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <label className="flex items-center space-x-1.5 px-3 py-2 text-xs font-semibold rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:text-white cursor-pointer transition">
            <Upload size={14} />
            <span>Import CSV</span>
            <input type="file" accept=".csv" onChange={handleCsvUpload} className="hidden" />
          </label>
          <button
            onClick={() => {
              setCreateError(null);
              setShowCreateModal(true);
            }}
            className="flex items-center space-x-1.5 px-4 py-2 text-xs font-semibold rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white transition shadow-md shadow-cyan-600/20"
          >
            <Plus size={15} />
            <span>Register Asset</span>
          </button>
        </div>
      </div>

      {actionNotice && (
        <div className="p-3.5 rounded-xl bg-cyan-950/40 border border-cyan-500/30 text-xs text-cyan-300 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <CheckCircle2 size={16} className="text-cyan-400" />
            <span>{actionNotice}</span>
          </div>
          <button onClick={() => setActionNotice(null)} className="text-slate-400 hover:text-white">✕</button>
        </div>
      )}

      {importNotice && (
        <div className="p-3.5 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-300 flex items-center justify-between">
          <span>{importNotice}</span>
          <button onClick={() => setImportNotice(null)} className="text-slate-400 hover:text-white">✕</button>
        </div>
      )}

      {/* Filters & Search */}
      <div className="flex flex-col sm:flex-row items-center justify-between gap-3 p-4 rounded-xl bg-[#0b1220] border border-slate-800/80">
        <form onSubmit={handleSearchSubmit} className="flex items-center space-x-2 w-full sm:w-80">
          <div className="relative w-full">
            <Search size={15} className="absolute left-3 top-2.5 text-slate-500" />
            <input
              type="text"
              placeholder="Search by ID, name, IP, model, location..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-900 border border-slate-800 rounded-lg text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-cyan-500"
            />
          </div>
          <button type="submit" className="px-3 py-1.5 text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-200 rounded-lg">
            Search
          </button>
        </form>

        <div className="flex items-center space-x-3 w-full sm:w-auto">
          <select
            value={domainFilter}
            onChange={(e) => setDomainFilter(e.target.value)}
            className="px-3 py-1.5 text-xs bg-slate-900 border border-slate-800 rounded-lg text-slate-300 focus:outline-none focus:border-cyan-500"
          >
            <option value="">All Sectors</option>
            <option value="Water">Water Infrastructure</option>
            <option value="Electricity">Electricity Infrastructure</option>
            <option value="IT/OT Network">IT/OT Network</option>
          </select>

          <select
            value={critFilter}
            onChange={(e) => setCritFilter(e.target.value)}
            className="px-3 py-1.5 text-xs bg-slate-900 border border-slate-800 rounded-lg text-slate-300 focus:outline-none focus:border-cyan-500"
          >
            <option value="">All Criticalities</option>
            <option value="Critical">Critical</option>
            <option value="High">High</option>
            <option value="Medium">Medium</option>
            <option value="Low">Low</option>
          </select>
        </div>
      </div>

      {/* Asset Table */}
      <div className="bg-[#0b1220] border border-slate-800/80 rounded-xl overflow-hidden shadow-md">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-900/90 text-slate-400 uppercase font-semibold border-b border-slate-800">
              <tr>
                <th className="px-4 py-3">Asset ID / Name</th>
                <th className="px-4 py-3">Type & Sector</th>
                <th className="px-4 py-3">Vendor & Model</th>
                <th className="px-4 py-3">IP Address</th>
                <th className="px-4 py-3">Purdue Zone</th>
                <th className="px-4 py-3">Criticality</th>
                <th className="px-4 py-3">Findings</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {assets.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-slate-500">
                    {loading ? 'Loading assets...' : 'No matching assets found. Click "Register Asset" to add one.'}
                  </td>
                </tr>
              ) : (
                assets.map((asset) => (
                  <tr key={asset.id} className="hover:bg-slate-900/40 transition">
                    <td className="px-4 py-3">
                      <div className="font-bold text-slate-200">{asset.name}</div>
                      <div className="font-mono text-[10px] text-cyan-400 flex items-center space-x-1.5">
                        <span>{asset.id}</span>
                        {asset.location && (
                          <span className="text-slate-500 flex items-center space-x-0.5">
                            <MapPin size={10} />
                            <span>{asset.location}</span>
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="text-slate-300 font-medium">{asset.asset_type}</div>
                      <div className="text-[10px] text-slate-500">{asset.domain}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="text-slate-300">{asset.manufacturer}</div>
                      <div className="text-[10px] text-slate-500">{asset.product_model} (v{asset.software_version || '1.0'})</div>
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px]">
                      {asset.ip_address ? (
                        <span className="text-cyan-300 flex items-center space-x-1">
                          <Network size={12} className="text-cyan-500" />
                          <span>{asset.ip_address}</span>
                        </span>
                      ) : (
                        <span className="text-slate-600 italic">Unassigned</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-400 text-[11px]">
                      {asset.network_zone}
                    </td>
                    <td className="px-4 py-3">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        asset.criticality === 'Critical' ? 'bg-red-500/20 text-red-400 border border-red-500/30' :
                        asset.criticality === 'High' ? 'bg-amber-500/20 text-amber-400 border border-amber-500/30' :
                        'bg-blue-500/20 text-blue-400 border border-blue-500/30'
                      }`}>
                        {asset.criticality}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <span className={`font-mono font-bold ${asset.finding_count > 0 ? 'text-amber-400' : 'text-slate-500'}`}>
                        {asset.finding_count || 0}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="flex items-center justify-end space-x-2">
                        <button
                          onClick={() => handleRunAssessmentOnAsset(asset.id, asset.name)}
                          disabled={assessingId === asset.id}
                          title="Run Security Assessment on this asset"
                          className="p-1 rounded text-slate-400 hover:text-cyan-400 hover:bg-cyan-500/10 transition"
                        >
                          <Play size={13} className={assessingId === asset.id ? 'animate-spin text-cyan-400' : ''} />
                        </button>
                        <button
                          onClick={() => handleDelete(asset.id, asset.name)}
                          title="Delete Asset"
                          className="p-1 rounded text-slate-500 hover:text-red-400 hover:bg-red-500/10 transition"
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Register Asset Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4 overflow-y-auto">
          <div className="bg-[#0b1220] border border-slate-800 rounded-xl max-w-xl w-full p-6 shadow-2xl my-8">
            <h2 className="text-base font-bold text-white mb-1">Register New Industrial OT Asset</h2>
            <p className="text-xs text-slate-400 mb-4">
              Add verified water, electricity, or control network hardware to TARA vulnerability tracking.
            </p>

            {createError && (
              <div className="mb-4 p-3 rounded-lg bg-red-950/40 border border-red-500/40 text-xs text-red-300 flex items-center space-x-2">
                <AlertCircle size={16} className="shrink-0 text-red-400" />
                <span>{createError}</span>
              </div>
            )}

            <form onSubmit={handleCreateSubmit} className="space-y-3.5 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-400 mb-1">Asset ID (Optional / Auto-Generated)</label>
                  <input
                    type="text"
                    placeholder="e.g. AST-WTR-PLC02"
                    value={formData.id}
                    onChange={(e) => setFormData({ ...formData, id: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Asset Name *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Reservoir Intake Pump Controller"
                    value={formData.name}
                    onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-400 mb-1">Asset Type *</label>
                  <select
                    value={formData.asset_type}
                    onChange={(e) => setFormData({ ...formData, asset_type: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-cyan-500"
                  >
                    <option value="PLC">PLC (Programmable Logic Controller)</option>
                    <option value="RTU">RTU (Remote Terminal Unit)</option>
                    <option value="Sensor">Sensor (Ultrasonic Level, Pressure)</option>
                    <option value="Flow Sensor">Flow Sensor (Pulse / Hall Effect)</option>
                    <option value="Electricity Meter">Smart Electricity Meter</option>
                    <option value="Inverter">Solar / Grid Inverter</option>
                    <option value="SCADA">SCADA Server / Workstation</option>
                    <option value="Network Device">Industrial Managed Switch / Gateway</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Infrastructure Sector *</label>
                  <select
                    value={formData.domain}
                    onChange={(e) => setFormData({ ...formData, domain: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-cyan-500"
                  >
                    <option value="Water">Water Infrastructure</option>
                    <option value="Electricity">Electricity Infrastructure</option>
                    <option value="IT/OT Network">IT/OT Network</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-400 mb-1">Manufacturer / Vendor *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Schneider Electric / Siemens / Cisco"
                    value={formData.manufacturer}
                    onChange={(e) => setFormData({ ...formData, manufacturer: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Product Model *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Modicon M340 / S7-1200 / IE-4000"
                    value={formData.product_model}
                    onChange={(e) => setFormData({ ...formData, product_model: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-400 mb-1">Software / Firmware Version</label>
                  <input
                    type="text"
                    placeholder="e.g. v3.20"
                    value={formData.software_version}
                    onChange={(e) => setFormData({ ...formData, software_version: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">IP Address (Optional)</label>
                  <input
                    type="text"
                    placeholder="e.g. 192.168.10.45"
                    value={formData.ip_address}
                    onChange={(e) => setFormData({ ...formData, ip_address: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-slate-400 mb-1">Purdue Network Zone (NIST SP 800-82)</label>
                  <select
                    value={formData.network_zone}
                    onChange={(e) => setFormData({ ...formData, network_zone: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-cyan-500"
                  >
                    <option value="Field Device Zone (L1)">Field Device Zone (L1)</option>
                    <option value="Control Zone (L2)">Control Zone (L2)</option>
                    <option value="Supervisory Zone (L3)">Supervisory Zone (L3)</option>
                    <option value="Industrial DMZ (L3.5)">Industrial DMZ (L3.5)</option>
                    <option value="Enterprise Network (L4)">Enterprise Network (L4)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-slate-400 mb-1">Criticality Rating</label>
                  <select
                    value={formData.criticality}
                    onChange={(e) => setFormData({ ...formData, criticality: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 focus:outline-none focus:border-cyan-500"
                  >
                    <option value="Critical">Critical (Immediate Process Disruption)</option>
                    <option value="High">High (Subsystem Redundancy Active)</option>
                    <option value="Medium">Medium (Auxiliary Process)</option>
                    <option value="Low">Low (Informational / Non-Essential)</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-slate-400 mb-1">Physical Location</label>
                <input
                  type="text"
                  placeholder="e.g. Water Treatment Plant - Intake Pump House Room 102"
                  value={formData.location}
                  onChange={(e) => setFormData({ ...formData, location: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div>
                <label className="block text-slate-400 mb-1">Description & Operational Notes</label>
                <textarea
                  rows={2}
                  placeholder="Primary flow regulation PLC controlling intake motorized valve MV-01..."
                  value={formData.description}
                  onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 placeholder:text-slate-600 focus:outline-none focus:border-cyan-500"
                />
              </div>

              <div className="flex justify-end space-x-3 pt-3 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  className="px-5 py-2 rounded-lg bg-cyan-600 hover:bg-cyan-500 text-white font-semibold transition disabled:opacity-50"
                >
                  {creating ? 'Registering...' : 'Save & Register Asset'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
