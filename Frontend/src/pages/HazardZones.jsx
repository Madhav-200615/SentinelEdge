import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, Pencil, Plus, RefreshCw, Shield, Trash2, X } from 'lucide-react';
import { videoAPI } from '../services/api';
import { useVideoJob } from '../state/VideoJobContext';
import SelectedJobNotice from '../components/SelectedJobNotice';
import ZoneFrameDrawer, { normalizePolygon } from '../components/ZoneFrameDrawer';
import { formatDateTime, formatError } from '../lib/formatError';

const STORAGE_KEY = 'ai-sentinel.hazard-zones.prototype.v1';
const DEFAULT_POLYGON = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]];
const SCOPES = ['global', 'site', 'camera', 'job'];

const emptyForm = () => ({
  name: '',
  scope: 'global',
  site_id: '',
  camera_id: '',
  enabled: true,
  polygon: DEFAULT_POLYGON.map((p) => [...p]),
});

function uid() {
  return `hz_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

function loadZones() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((z) => z && typeof z === 'object' && typeof z.zone_id === 'string');
  } catch {
    return [];
  }
}

function saveZones(zones) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(zones));
}

function validatePolygon(points) {
  const poly = normalizePolygon(points);
  if (!poly || poly.length < 3) throw new Error('Draw a valid polygon with at least 3 points.');
  const area = Math.abs(poly.reduce((sum, p, i) => {
    const n = poly[(i + 1) % poly.length];
    return sum + p[0] * n[1] - n[0] * p[1];
  }, 0) / 2);
  if (area < 0.0005) throw new Error('Zone area is too small. Draw a larger zone.');
  return poly.map(([x, y]) => [Number(x.toFixed(6)), Number(y.toFixed(6))]);
}

function scopeLabel(z) {
  return SCOPES.includes(z?.scope) ? z.scope : 'global';
}

function associationLabel(z) {
  const scope = scopeLabel(z);
  if (scope === 'global') return 'All videos/cameras';
  if (scope === 'site') return z.site_id ? `Site: ${z.site_id}` : 'Site: not set';
  if (scope === 'camera') return z.camera_id ? `Camera: ${z.camera_id}` : 'Camera: not set';
  if (scope === 'job') return z.job_id ? `Job: ${z.job_id}` : 'Job: not set';
  return '—';
}

function StatCard({ label, value, tone = 'text-text-primary' }) {
  return (
    <div className="bg-secondary/40 border border-border rounded-lg p-4">
      <div className="text-xs text-text-muted mb-1">{label}</div>
      <div className={`text-2xl font-bold ${tone}`}>{value}</div>
    </div>
  );
}

function Modal({ title, onClose, children }) {
  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-primary border border-border rounded-xl w-full max-w-3xl max-h-[90vh] overflow-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between p-4 border-b border-border">
          <h3 className="font-semibold">{title}</h3>
          <button onClick={onClose} className="text-text-muted hover:text-text-primary" aria-label="Close"><X className="w-5 h-5" /></button>
        </div>
        <div className="p-4">{children}</div>
      </div>
    </div>
  );
}

export default function HazardZones({ embedded = false }) {
  const { job } = useVideoJob();
  const [zones, setZones] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [modal, setModal] = useState(null); // create | edit | delete
  const [activeZone, setActiveZone] = useState(null);
  const [form, setForm] = useState(emptyForm());
  const [saving, setSaving] = useState(false);
  const [frameUrl, setFrameUrl] = useState('');
  const [frameLoading, setFrameLoading] = useState(false);
  const [frameError, setFrameError] = useState('');
  const frameObjUrl = useRef('');

  const refresh = useCallback(() => {
    setLoading(true);
    setError('');
    setNotice('');
    try {
      const z = loadZones();
      setZones(z);
    } catch (e) {
      setZones([]);
      setError(formatError(e, 'Could not load hazard zones from local storage.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  // Load frame for selected job; used by visual polygon drawing.
  useEffect(() => {
    let cancelled = false;
    const revoke = () => { if (frameObjUrl.current) { URL.revokeObjectURL(frameObjUrl.current); frameObjUrl.current = ''; } };
    const loadFrame = async () => {
      revoke();
      setFrameUrl('');
      setFrameError('');
      if (!job?.job_id) { setFrameLoading(false); return; }
      setFrameLoading(true);
      try {
        const res = await videoAPI.getJobResult(job.job_id).catch(() => null);
        if (cancelled) return;
        const r = res?.data || {};
        const file = r?.evidence?.top_frame_file
          || (r?.summary?.workers || []).map((w) => w?.evidence_file).find(Boolean)
          || (r?.intrusions?.events || []).map((e) => e?.evidence_file).find(Boolean);
        if (file) {
          const imgRes = await videoAPI.getEvidence(job.job_id, file);
          if (cancelled) return;
          const blob = imgRes.data instanceof Blob ? imgRes.data : new Blob([imgRes.data]);
          const url = URL.createObjectURL(blob);
          frameObjUrl.current = url;
          setFrameUrl(url);
          return;
        }
        const mediaUrl = videoAPI.getMediaUrl(job.job_id);
        const video = document.createElement('video');
        video.crossOrigin = 'use-credentials';
        video.muted = true;
        video.preload = 'auto';
        video.src = mediaUrl;
        await new Promise((resolve, reject) => {
          const cleanup = () => { video.onloadedmetadata = null; video.onseeked = null; video.onerror = null; };
          video.onloadedmetadata = () => { try { video.currentTime = Math.min(0.1, Math.max(0, (video.duration || 1) * 0.01)); } catch { cleanup(); reject(new Error('seek failed')); } };
          video.onseeked = () => { cleanup(); resolve(); };
          video.onerror = () => { cleanup(); reject(new Error('video load failed')); };
        });
        if (cancelled) return;
        const canvas = document.createElement('canvas');
        canvas.width = video.videoWidth || 1280;
        canvas.height = video.videoHeight || 720;
        const ctx = canvas.getContext('2d');
        if (!ctx) throw new Error('canvas unavailable');
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
        const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.92));
        if (cancelled) return;
        if (!blob) throw new Error('Could not capture frame');
        const url = URL.createObjectURL(blob);
        frameObjUrl.current = url;
        setFrameUrl(url);
      } catch {
        if (!cancelled) setFrameError('Could not load a frame from the selected video. Select a job with available media/evidence, or save the zone without relying on a missing frame.');
      } finally {
        if (!cancelled) setFrameLoading(false);
      }
    };
    loadFrame();
    return () => { cancelled = true; revoke(); };
  }, [job?.job_id, job?.status, job?.result_available]);

  const enabledCount = useMemo(() => zones.filter((z) => z.enabled !== false).length, [zones]);
  const disabledCount = zones.length - enabledCount;

  const openCreate = () => {
    setError(''); setNotice('');
    setActiveZone(null);
    setForm({ ...emptyForm(), camera_id: job?.source?.camera_id || '', site_id: job?.source?.site_id || '', job_id: job?.job_id || '' });
    setModal('create');
  };
  const openEdit = (z) => {
    setError(''); setNotice('');
    setActiveZone(z);
    setForm({
      name: z.name || '',
      scope: scopeLabel(z),
      site_id: z.site_id || '',
      camera_id: z.camera_id || '',
      job_id: z.job_id || '',
      enabled: z.enabled !== false,
      polygon: normalizePolygon(z.polygon) || DEFAULT_POLYGON.map((p) => [...p]),
    });
    setModal('edit');
  };
  const openDelete = (z) => { setError(''); setNotice(''); setActiveZone(z); setModal('delete'); };
  const closeModal = () => { if (!saving) { setModal(null); setActiveZone(null); } };

  const persist = (next, successMessage) => {
    saveZones(next);
    setZones(next);
    setNotice(successMessage);
    setError('');
    setModal(null);
    setActiveZone(null);
  };

  const onSave = async (e) => {
    e.preventDefault();
    setError(''); setNotice('');
    const name = form.name.trim();
    if (!name) { setError('Zone name is required.'); return; }
    const scope = SCOPES.includes(form.scope) ? form.scope : 'global';
    const site_id = form.site_id.trim();
    const camera_id = form.camera_id.trim();
    const job_id = (form.job_id || '').trim();
    if (scope === 'site' && !site_id) { setError('Site ID is required for site-scoped zones.'); return; }
    if (scope === 'camera' && !camera_id) { setError('Camera ID is required for camera-scoped zones.'); return; }
    if (scope === 'job' && !job_id) { setError('Job ID is required for legacy job-scoped zones.'); return; }
    let polygon;
    try { polygon = validatePolygon(form.polygon); } catch (err) { setError(err.message || 'Invalid polygon.'); return; }

    setSaving(true);
    try {
      const now = new Date().toISOString();
      const base = {
        name,
        scope,
        site_id: scope === 'site' ? site_id : '',
        camera_id: scope === 'camera' ? camera_id : '',
        job_id: scope === 'job' ? job_id : '',
        enabled: Boolean(form.enabled),
        polygon,
        updated_at: now,
      };
      if (modal === 'edit' && activeZone?.zone_id) {
        const next = zones.map((z) => z.zone_id === activeZone.zone_id ? { ...z, ...base } : z);
        persist(next, 'Hazard zone updated.');
      } else {
        const next = [{ zone_id: uid(), created_at: now, ...base }, ...zones];
        persist(next, 'Hazard zone created.');
      }
    } catch (err) {
      setError(formatError(err, 'Could not save hazard zone.'));
    } finally {
      setSaving(false);
    }
  };

  const onDelete = () => {
    if (!activeZone?.zone_id) return;
    setSaving(true);
    setError(''); setNotice('');
    try {
      const next = zones.filter((z) => z.zone_id !== activeZone.zone_id);
      persist(next, 'Hazard zone deleted.');
    } catch (err) {
      setError(formatError(err, 'Could not delete hazard zone.'));
    } finally {
      setSaving(false);
    }
  };

  const onToggleEnabled = (z) => {
    setError(''); setNotice('');
    try {
      const next = zones.map((item) => item.zone_id === z.zone_id ? { ...item, enabled: item.enabled === false, updated_at: new Date().toISOString() } : item);
      saveZones(next);
      setZones(next);
      setNotice(`Hazard zone ${z.enabled === false ? 'enabled' : 'disabled'}.`);
    } catch (err) {
      setError(formatError(err, 'Could not update hazard zone.'));
    }
  };

  return (
    <div className="space-y-6">
      {!embedded && <div><h1 className="text-3xl font-bold mb-2">Hazard Zones</h1><p className="text-text-secondary">Simple hazard zone configuration.</p></div>}
      <SelectedJobNotice title="Selected analysis context" />

      <div className="bg-warning/10 border border-warning/30 rounded-lg p-4 text-sm text-warning">
        Prototype mode — zones are stored locally in this browser and are not applied to backend video processing. This page is for configuration/management only until backend zone persistence is reconnected.
      </div>

      <div className="grid grid-cols-2 xl:grid-cols-3 gap-4">
        <StatCard label="Configured Zones" value={zones.length} />
        <StatCard label="Enabled" value={enabledCount} tone="text-safe" />
        <StatCard label="Disabled" value={disabledCount} tone="text-text-muted" />
      </div>

      <div className="panel-border rounded-lg p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold flex items-center gap-2"><Shield className="w-5 h-5 text-cyan" />Hazard Zone Directory</h2>
            <p className="text-xs text-text-muted mt-1">Create, edit, enable/disable, and delete hazard zone configurations.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button onClick={refresh} className="px-3 py-2 rounded-lg border border-border text-sm flex items-center gap-2 hover:border-cyan/40"><RefreshCw className="w-4 h-4" />Refresh</button>
            <button onClick={openCreate} disabled={saving} className="px-3 py-2 rounded-lg bg-gradient-to-r from-cyan to-deep-cyan text-obsidian text-sm font-semibold disabled:opacity-50 flex items-center gap-2"><Plus className="w-4 h-4" />Create Zone</button>
          </div>
        </div>

        {error && <div className="p-3 rounded border border-critical/30 bg-critical/10 text-critical text-sm">{error}</div>}
        {notice && <div className="p-3 rounded border border-safe/30 bg-safe/10 text-safe text-sm">{notice}</div>}

        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px]">
            <thead className="bg-secondary/60 border-b border-border">
              <tr>
                <th className="text-left p-3 text-xs font-medium text-text-secondary">Zone</th>
                <th className="text-left p-3 text-xs font-medium text-text-secondary">Scope</th>
                <th className="text-left p-3 text-xs font-medium text-text-secondary">Status</th>
                <th className="text-left p-3 text-xs font-medium text-text-secondary">Association</th>
                <th className="text-left p-3 text-xs font-medium text-text-secondary">Updated</th>
                <th className="text-left p-3 text-xs font-medium text-text-secondary">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading ? <tr><td colSpan="6" className="p-8 text-center text-text-muted">Loading zones...</td></tr>
              : zones.length === 0 ? <tr><td colSpan="6" className="p-8 text-center text-text-muted">No hazard zones configured. Create a zone to get started.</td></tr>
              : zones.map((z) => (
                <tr key={z.zone_id} className="border-b border-border hover:bg-secondary/30">
                  <td className="p-3"><div className="font-medium text-sm text-text-primary">{z.name || z.zone_id}</div><div className="text-[11px] text-text-muted font-mono">{z.zone_id}</div></td>
                  <td className="p-3"><span className="px-2 py-0.5 rounded text-[11px] border border-cyan/30 text-cyan bg-cyan/10 uppercase">{scopeLabel(z)}</span></td>
                  <td className="p-3"><span className={`px-2 py-0.5 rounded text-[11px] border ${z.enabled === false ? 'bg-secondary text-text-muted border-border' : 'bg-safe/10 text-safe border-safe/30'}`}>{z.enabled === false ? 'disabled' : 'enabled'}</span></td>
                  <td className="p-3 text-xs text-text-muted">{associationLabel(z)}</td>
                  <td className="p-3 text-xs text-text-muted">{formatDateTime(z.updated_at) || '—'}</td>
                  <td className="p-3">
                    <div className="flex flex-wrap gap-2">
                      <button onClick={() => openEdit(z)} className="p-2 rounded border border-border hover:border-cyan/40" aria-label="Edit zone"><Pencil className="w-4 h-4" /></button>
                      <button onClick={() => onToggleEnabled(z)} className="px-2 py-1 rounded border border-border hover:border-warning/40 text-xs">{z.enabled === false ? 'Enable' : 'Disable'}</button>
                      <button onClick={() => openDelete(z)} className="p-2 rounded border border-border hover:border-critical/40 text-critical" aria-label="Delete zone"><Trash2 className="w-4 h-4" /></button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="panel-border rounded-lg p-4 text-xs text-text-muted flex items-start gap-2">
        <AlertTriangle className="w-4 h-4 mt-0.5 text-warning shrink-0" />
        <div>Saved zones are local prototype configuration only. They are not sent to the backend and do not affect video intrusion detection, annotated videos, or incident generation.</div>
      </div>

      {(modal === 'create' || modal === 'edit') && (
        <Modal title={modal === 'edit' ? 'Edit Hazard Zone' : 'Create Hazard Zone'} onClose={closeModal}>
          <form onSubmit={onSave} className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <label className="block text-sm">Zone Name
                <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="mt-1 w-full px-3 py-2 bg-secondary border border-border rounded-lg" required />
              </label>
              <label className="block text-sm">Scope
                <select value={form.scope} onChange={(e) => setForm({ ...form, scope: e.target.value })} className="mt-1 w-full px-3 py-2 bg-secondary border border-border rounded-lg">
                  <option value="global">Global</option>
                  <option value="site">Site</option>
                  <option value="camera">Camera</option>
                  <option value="job">Legacy Job</option>
                </select>
              </label>
              {form.scope === 'site' && <label className="block text-sm md:col-span-2">Site ID
                <input value={form.site_id} onChange={(e) => setForm({ ...form, site_id: e.target.value })} className="mt-1 w-full px-3 py-2 bg-secondary border border-border rounded-lg" placeholder="site id" required />
              </label>}
              {form.scope === 'camera' && <label className="block text-sm md:col-span-2">Camera ID
                <input value={form.camera_id} onChange={(e) => setForm({ ...form, camera_id: e.target.value })} className="mt-1 w-full px-3 py-2 bg-secondary border border-border rounded-lg" placeholder="camera id" required />
              </label>}
              {form.scope === 'job' && <label className="block text-sm md:col-span-2">Job ID
                <input value={form.job_id || ''} onChange={(e) => setForm({ ...form, job_id: e.target.value })} className="mt-1 w-full px-3 py-2 bg-secondary border border-border rounded-lg" placeholder="selected job id" required />
              </label>}
            </div>

            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.enabled} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} /> Enabled</label>

            <div className="space-y-2">
              <div className="text-sm font-medium">Draw Zone on Selected Video Frame</div>
              <div className="text-xs text-text-muted">Use the selected video frame when available. If no frame loads, you can still draw on the placeholder and save normalized coordinates, but verify the geometry after selecting a valid frame.</div>
              <ZoneFrameDrawer imageUrl={frameUrl} loading={frameLoading} error={frameError} value={form.polygon} disabled={saving} onChange={(poly) => setForm((f) => ({ ...f, polygon: poly }))} />
            </div>

            <div className="text-xs text-text-muted">Coordinates are saved as normalized polygon points (0-1). Validation requires at least 3 points and minimum area.</div>
            {error && <div className="text-sm text-critical">{error}</div>}
            <div className="flex justify-end gap-2">
              <button type="button" onClick={closeModal} className="px-4 py-2 rounded-lg border border-border">Cancel</button>
              <button type="submit" disabled={saving} className="px-4 py-2 rounded-lg bg-cyan text-obsidian font-semibold disabled:opacity-50">{saving ? 'Saving...' : modal === 'edit' ? 'Save Changes' : 'Save Zone'}</button>
            </div>
          </form>
        </Modal>
      )}

      {modal === 'delete' && activeZone && (
        <Modal title="Delete Hazard Zone" onClose={closeModal}>
          <p className="text-sm text-text-secondary mb-4">Delete zone <span className="font-mono text-cyan">{activeZone.name || activeZone.zone_id}</span>? This removes it from local prototype storage.</p>
          {error && <div className="text-sm text-critical mb-3">{error}</div>}
          <div className="flex justify-end gap-2">
            <button onClick={closeModal} className="px-4 py-2 rounded-lg border border-border">Cancel</button>
            <button onClick={onDelete} disabled={saving} className="px-4 py-2 rounded-lg bg-critical text-white font-semibold disabled:opacity-50">{saving ? 'Deleting...' : 'Delete Zone'}</button>
          </div>
        </Modal>
      )}
    </div>
  );
}
