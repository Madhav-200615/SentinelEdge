import axios from 'axios';

const API_HOST =
  typeof window !== 'undefined' && window.location?.hostname
    ? window.location.hostname
    : 'localhost';
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || `http://${API_HOST}:8000`;

const api = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: 30000,
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // Redirect to login if not already there
      if (window.location.pathname !== '/login') {
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

export const authAPI = {
  login: (username, password) => api.post('/api/auth/login', { username, password }),
  logout: () => api.post('/api/auth/logout'),
  me: () => api.get('/api/auth/me'),
};

export const healthAPI = {
  health: () => api.get('/api/health'),
  ready: () => api.get('/api/ready'),
};

export const summaryAPI = {
  getSummary: () => api.get('/api/summary'),
};

export const videoAPI = {
  getSources: () => api.get('/api/video/sources'),
  getJobs: (params) => api.get('/api/video/jobs', { params }),
  getJob: (jobId) => api.get(`/api/video/jobs/${jobId}`),
  uploadVideo: (formData, config = {}) => api.post('/api/video/jobs', formData, {
    ...config,
    headers: { ...(config.headers || {}), 'Content-Type': undefined },
  }),
  createFromProject: (data) => api.post('/api/video/jobs/from-project', data),
  getJobResult: (jobId) => api.get(`/api/video/jobs/${jobId}/result`),
  getEffectiveZones: (jobId) => api.get(`/api/video/jobs/${jobId}/effective-zones`),
  reprocessJob: (jobId, data) => api.post(`/api/video/jobs/${jobId}/reprocess`, data),
  getSourceIdentities: () => api.get('/api/video/source-identities'),
  setSourceIdentity: (videoId, data) => api.put(`/api/video/source-identities/${encodeURIComponent(videoId)}`, data),
  cancelJob: (jobId) => api.post(`/api/video/jobs/${jobId}/cancel`),
  deleteJob: (jobId) => api.delete(`/api/video/jobs/${jobId}`),
  getMediaUrl: (jobId) => `${API_BASE_URL}/api/video/jobs/${jobId}/media`,
  getAnnotatedUrl: (jobId) => `${API_BASE_URL}/api/video/jobs/${jobId}/annotated`,
  getEvidenceUrl: (jobId, name) => `${API_BASE_URL}/api/video/jobs/${jobId}/evidence/${name}`,
  getEvidence: (jobId, name) => api.get(`/api/video/jobs/${jobId}/evidence/${encodeURIComponent(name)}`, { responseType: 'blob' }),
};

export const zonesAPI = {
  listAll: () => api.get('/api/video/zones'),
  list: (ownerType, ownerId) => api.get(`/api/video/zones/${ownerType}/${ownerId}`),
  create: (ownerType, ownerId, data) => api.post(`/api/video/zones/${ownerType}/${ownerId}`, data),
  get: (ownerType, ownerId, zoneId) => api.get(`/api/video/zones/${ownerType}/${ownerId}/${zoneId}`),
  update: (ownerType, ownerId, zoneId, data) => api.put(`/api/video/zones/${ownerType}/${ownerId}/${zoneId}`, data),
  delete: (ownerType, ownerId, zoneId) => api.delete(`/api/video/zones/${ownerType}/${ownerId}/${zoneId}`),
};

export const incidentsAPI = {
  list: (params) => api.get('/api/incidents', { params }),
  stats: () => api.get('/api/incidents/stats'),
  get: (incidentId) => api.get(`/api/incidents/${incidentId}`),
  sync: (data = {}) => api.post('/api/incidents/sync', data),
  audit: (incidentId, params) => api.get(`/api/incidents/${incidentId}/audit`, { params }),
  acknowledge: (incidentId, data = {}) => api.post(`/api/incidents/${incidentId}/acknowledge`, data),
  updateStatus: (incidentId, data) => api.post(`/api/incidents/${incidentId}/status`, data),
  addNote: (incidentId, data) => api.post(`/api/incidents/${incidentId}/notes`, data),
  resolve: (incidentId, data = {}) => api.post(`/api/incidents/${incidentId}/resolve`, data),
  dismiss: (incidentId, data = {}) => api.post(`/api/incidents/${incidentId}/dismiss`, data),
  reopen: (incidentId, data = {}) => api.post(`/api/incidents/${incidentId}/reopen`, data),
};

export const workersAPI = {
  list: () => api.get('/api/workers'),
  get: (workerId) => api.get(`/api/workers/${workerId}`),
};

export const reportsAPI = {
  list: (params) => api.get('/api/reports', { params }),
  create: (data) => api.post('/api/reports', data),
  get: (reportId) => api.get(`/api/reports/${reportId}`),
  getContent: (reportId) => api.get(`/api/reports/${reportId}/content`),
  download: (reportId) => `${API_BASE_URL}/api/reports/${reportId}/download`,
  delete: (reportId) => api.delete(`/api/reports/${reportId}`),
};

export const ragAPI = {
  getStatus: () => api.get('/api/rag/status'),
  getHealth: () => api.get('/api/rag/health'),
  ask: (data) => api.post('/api/rag/ask', data),
  searchIncidents: (data) => api.post('/api/rag/incidents/search', data),
  searchDocuments: (data) => api.post('/api/rag/documents/search', data),
  generateReport: (data) => api.post('/api/rag/reports/generate', data),
};

export const eventsAPI = {
  list: (params) => api.get('/api/events', { params }),
};

export const risksAPI = {
  list: (params) => api.get('/api/risks', { params }),
};

export default api;
