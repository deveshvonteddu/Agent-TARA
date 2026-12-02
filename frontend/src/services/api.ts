const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api';

function getAuthHeader(): HeadersInit {
  const token = localStorage.getItem('tara_token');
  return token ? { 'Authorization': `Bearer ${token}` } : {};
}

function buildQuery(params?: Record<string, any>): string {
  if (!params) return '';
  const searchParams = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (
      val !== undefined &&
      val !== null &&
      val !== '' &&
      val !== 'undefined' &&
      val !== 'null' &&
      val !== 'All' &&
      val !== 'all'
    ) {
      searchParams.append(key, String(val).trim());
    }
  }
  const str = searchParams.toString();
  return str ? `?${str}` : '';
}

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const headers = {
    'Content-Type': 'application/json',
    ...getAuthHeader(),
    ...options.headers,
  };

  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers,
  });

  if (response.status === 401) {
    localStorage.removeItem('tara_token');
    localStorage.removeItem('tara_user');
  }

  if (!response.ok) {
    let errorDetail = 'API request failed';
    try {
      const errJson = await response.json();
      errorDetail = typeof errJson.detail === 'string'
        ? errJson.detail
        : errJson.detail?.message || errJson.message || errorDetail;
    } catch {
      errorDetail = `HTTP ${response.status}: ${response.statusText}`;
    }
    throw new Error(errorDetail);
  }

  return response.json();
}

async function downloadReport(path: string, filename: string) {
  const response = await fetch(`${API_BASE}${path}`, { headers: getAuthHeader() });
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    throw new Error(typeof error?.detail === 'string' ? error.detail : `Download failed (HTTP ${response.status})`);
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const api = {
  pushConfig: () => request<{ enabled: boolean; public_key: string | null; registered_endpoint_hashes?: string[]; configuration_reason?: string }>('/push/subscription?include_subscription_status=true'),
  registerPush: (subscription: PushSubscriptionJSON) => request('/push/subscription', {
    method: 'PUT', body: JSON.stringify(subscription),
  }),
  removePush: (endpoint: string) => request('/push/subscription', {
    method: 'DELETE', body: JSON.stringify({ endpoint }),
  }),
  // Auth
  login: async (username: string, password: string) => {
    return request<any>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password })
    });
  },
  logout: async () => {
    await request('/auth/logout', { method: 'POST' });
    localStorage.removeItem('tara_token');
    localStorage.removeItem('tara_user');
  },
  getCurrentUser: async () => request<any>('/auth/me'),

  // Dashboard
  getDashboardSummary: async () => request<any>('/dashboard/summary'),
  getDashboardTrends: async () => request<any>('/dashboard/trends'),

  // Assets
  getAssets: async (params?: { domain?: string; criticality?: string; search?: string; status_filter?: string }) => {
    return request<any[]>(`/assets${buildQuery(params)}`);
  },
  getAsset: async (id: string) => request<any>(`/assets/${id}`),
  createAsset: async (data: any) => request<any>('/assets', {
    method: 'POST',
    body: JSON.stringify(data)
  }),
  updateAsset: async (id: string, data: any) => request<any>(`/assets/${id}`, {
    method: 'PUT',
    body: JSON.stringify(data)
  }),
  deleteAsset: async (id: string) => request<any>(`/assets/${id}`, { method: 'DELETE' }),
  importAssetsCsv: async (file: File) => {
    const formData = new FormData();
    formData.append('file', file);
    const token = localStorage.getItem('tara_token');
    const res = await fetch(`${API_BASE}/assets/import/csv`, {
      method: 'POST',
      headers: token ? { 'Authorization': `Bearer ${token}` } : {},
      body: formData
    });
    if (!res.ok) throw new Error('CSV Import Failed');
    return res.json();
  },

  // Intelligence
  getCves: async (keyword?: string) => {
    const q = keyword ? `?keyword=${encodeURIComponent(keyword)}` : '';
    return request<any>(`/intelligence/cves${q}`);
  },
  getCveDetail: async (cveId: string) => request<any>(`/intelligence/cves/${cveId}`),
  syncCisaCatalog: async () => request<any>('/intelligence/cisa/sync', { method: 'POST' }),
  getCisaStatus: async () => request<any>('/intelligence/cisa/status'),
  getCisaList: async (keyword?: string) => {
    const q = keyword ? `?keyword=${encodeURIComponent(keyword)}` : '';
    return request<any>(`/intelligence/cisa/list${q}`);
  },

  // Security Assessment & Findings
  runAssessments: async (assetId?: string) => {
    const url = assetId ? `/assessments/run?asset_id=${encodeURIComponent(assetId)}` : '/assessments/run';
    return request<any>(url, { method: 'POST' });
  },
  getFindings: async (params?: { severity?: string; category?: string; status_filter?: string; remediation_status?: string; asset_id?: string }) => {
    return request<any[]>(`/findings${buildQuery(params)}`);
  },
  getFinding: async (id: string) => request<any>(`/findings/${id}`),

  // Risk
  getRiskSummary: async () => request<any>('/risk/summary'),
  getFindingRisk: async (id: string) => request<any>(`/risk/${id}`),

  // Water & Electricity Telemetry
  getWaterTelemetry: async (limit: number = 30) => request<any[]>(`/telemetry/water?limit=${limit}`),
  getLatestWaterTelemetry: async () => request<any>('/telemetry/water/latest'),
  getWaterStatus: async () => request<any>('/telemetry/water/status'),
  syncExternalWater: async () => request<any>('/telemetry/water/sync-external', { method: 'POST' }),
  ingestWaterTelemetry: async (data: any) => request<any>('/telemetry/water', {
    method: 'POST',
    body: JSON.stringify(data)
  }),
  getElectricityTelemetry: async (limit: number = 30) => request<any[]>(`/telemetry/electricity?limit=${limit}`),
  getLiveGridTelemetry: async () => request<any>('/telemetry/electricity/grid-live'),
  getElectricityConsumptionSummary: async () => request<any>('/telemetry/electricity/consumption-summary'),
  uploadElectricityCsv: async (file: File, assetId?: string) => {
    const formData = new FormData();
    formData.append('file', file);
    if (assetId) formData.append('asset_id', assetId);
    const token = localStorage.getItem('tara_token');
    const res = await fetch(`${API_BASE}/datasets/electricity/upload`, {
      method: 'POST',
      headers: token ? { 'Authorization': `Bearer ${token}` } : {},
      body: formData
    });
    if (!res.ok) {
      const error = await res.json().catch(() => null);
      throw new Error(error?.detail || 'Electricity dataset upload failed');
    }
    return res.json();
  },

  // Remediations & Verification
  getRemediations: async () => request<any[]>('/remediations'),
  approveRemediation: async (findingId: string, approvedBy: string) => request<any>(`/remediations/${findingId}/approve`, {
    method: 'POST',
    body: JSON.stringify({ approved_by: approvedBy })
  }),
  startRemediation: async (findingId: string, operator: string) => request<any>(`/remediations/${findingId}/start`, {
    method: 'POST',
    body: JSON.stringify({ operator })
  }),
  completeRemediation: async (id: string) => request<any>(`/remediations/${id}/complete`, { method: 'POST' }),
  verifyRemediation: async (findingId: string, verifiedBy: string, notes?: string) => request<any>(`/remediations/${findingId}/verify`, {
    method: 'POST',
    body: JSON.stringify({ verified_by: verifiedBy, notes: notes || '' })
  }),

  // Cryptographic Audit
  getAuditEvents: async () => request<any[]>('/audit/events?limit=50'),
  verifyAuditIntegrity: async () => request<any>('/audit/verify', { method: 'POST' }),

  // AI Assistant
  getAssistantStatus: async () => request<any>('/assistant/status'),
  chatAssistant: async (prompt: string, context?: { finding_id?: string; asset_id?: string; context_type?: string; history?: any[] }) => {
    return request<any>('/assistant/chat', {
      method: 'POST',
      body: JSON.stringify({ prompt, ...context })
    });
  },

  // Reports
  getReports: async () => request<any[]>('/reports'),
  exportFindings: () => downloadReport('/reports/export/findings-csv', 'TARA_Findings_Export.csv'),
  downloadReport: (id: string) => downloadReport(`/reports/${encodeURIComponent(id)}/download`, `TARA-${id}.pdf`),
  generateReport: async (reportType: string, format: string = 'PDF') => {
    return request<any>('/reports/generate', {
      method: 'POST',
      body: JSON.stringify({ report_type: reportType, format })
    });
  },

  // Integrations & Models
  getIntegrationsStatus: async () => request<any[]>('/integrations/status'),
  testIntegration: async (id: string) => request<any>(`/integrations/${id}/test`, { method: 'POST' }),
  getModels: async () => request<any[]>('/models'),
  getModelRegistryMetadata: async () => request<any>('/models/registry/metadata'),
  predictModel: async (modelId: string, features: number[]) => request<any>(`/models/${modelId}/predict`, {
    method: 'POST',
    body: JSON.stringify({ features })
  }),
  runPredict: async (domain: string, features: number[], modelType?: string) => request<any>('/models/predict', {
    method: 'POST',
    body: JSON.stringify({ domain, features, model_type: modelType || 'ensemble' })
  }),

  // Simulations Engine
  getSimulationScenarios: async () => request<any>('/simulations/scenarios'),
  getSimulationState: async () => request<any>('/simulations/state'),
  selectSimulationScenario: async (scenarioId: string) => request<any>(`/simulations/select/${scenarioId}`, { method: 'POST' }),
  stepSimulation: async () => request<any>('/simulations/step', { method: 'POST' }),
  controlSimulation: async (action: string, value?: any) => request<any>('/simulations/control', {
    method: 'POST',
    body: JSON.stringify({ action, value })
  })
};

