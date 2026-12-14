import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, ChevronRight, RefreshCw, X } from 'lucide-react';
import { incidentsAPI } from '../services/api';
import SelectedJobNotice from '../components/SelectedJobNotice';
import { formatDateTime, formatError } from '../lib/formatError';

const STATUS_OPTIONS = ['all', 'new', 'acknowledged', 'investigating', 'resolved', 'dismissed'];
const LEVEL_OPTIONS = ['all', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'];

function badge(level) {
  const v = String(level || '').toUpperCase();
  if (v === 'CRITICAL') return 'bg-critical/10 text-critical border-critical/30';
  if (v === 'HIGH') return 'bg-warning/10 text-warning border-warning/30';
  if (v === 'MEDIUM') return 'bg-info/10 text-info border-info/30';
  if (v === 'LOW') return 'bg-safe/10 text-safe border-safe/30';
  return 'bg-secondary text-text-secondary border-border';
}

function StatCard({ label, value, tone = 'text-text-primary' }) {
  return <div className="bg-secondary/40 border border-border rounded-lg p-4"><div className="text-xs text-text-muted mb-1">{label}</div><div className={`text-2xl font-bold ${tone}`}>{value}</div></div>;
}

function allowedActions(status) {
  const s = String(status || '').toLowerCase();
  if (s === 'new') return ['acknowledged', 'investigating', 'dismissed'];
  if (s === 'acknowledged') return ['investigating', 'resolved', 'dismissed'];
  if (s === 'investigating') return ['resolved', 'dismissed'];
  if (s === 'resolved' || s === 'dismissed') return ['reopened'];
  return [];
}

export default function Incidents({ embedded = false, refreshKey = 0 }) {
  const [incidents, setIncidents] = useState([]);
  const [total, setTotal] = useState(0);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [status, setStatus] = useState('all');
  const [riskLevel, setRiskLevel] = useState('all');
  const [search, setSearch] = useState('');
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [audit, setAudit] = useState([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirmAction, setConfirmAction] = useState(null);

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const params = { limit: 100 };
      if (status !== 'all') params.status = status;
      if (riskLevel !== 'all') params.risk_level = riskLevel;
      const [listRes, statsRes] = await Promise.all([incidentsAPI.list(params), incidentsAPI.stats().catch(() => null)]);
      setIncidents(listRes.data.incidents || []);
      setTotal(listRes.data.total ?? listRes.data.count ?? 0);
      if (statsRes) setStats(statsRes.data);
    } catch (e) { setError(formatError(e, 'Could not load incidents.')); }
    finally { setLoading(false); }
  }, [status, riskLevel]);

  useEffect(() => { load(); }, [load, refreshKey]);

  const loadDetail = useCallback(async (id) => {
    if (!id) { setDetail(null); setAudit([]); return; }
    setDetailLoading(true);
    try {
      const [dRes, aRes] = await Promise.all([incidentsAPI.get(id), incidentsAPI.audit(id, { limit: 100 }).catch(() => ({ data: { entries: [] } }))]);
      setDetail(dRes.data);
      setAudit(aRes.data.entries || aRes.data.audit || []);
    } catch (e) { setError(formatError(e, 'Could not load incident detail.')); }
    finally { setDetailLoading(false); }
  }, []);

  useEffect(() => { loadDetail(selectedId); }, [selectedId, loadDetail]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return incidents;
    return incidents.filter((inc) => [inc.incident_id, inc.status, inc.risk?.level, inc.source?.worker_id, inc.source?.frame_id, inc.source?.run].some((v) => String(v ?? '').toLowerCase().includes(q)));
  }, [incidents, search]);

  const runAction = async (fn, successMsg) => {
    if (!selectedId) return;
    setBusy(true); setError(''); setNotice('');
    try { await fn(); setNotice(successMsg); await load(); await loadDetail(selectedId); }
    catch (e) { setError(formatError(e, 'Incident action failed.')); }
    finally { setBusy(false); setConfirmAction(null); }
  };

  const sync = async () => {
    if (!window.confirm('Run incident synchronization from RE-003 canonical data? This uses the existing backend sync endpoint.')) return;
    setBusy(true); setError(''); setNotice('');
    try { const res = await incidentsAPI.sync({}); setNotice(`Sync complete: scanned ${res.data.scanned}, eligible ${res.data.eligible}, inserted ${res.data.inserted}, existing ${res.data.existing}.`); await load(); }
    catch (e) { setError(formatError(e, 'Could not sync incidents.')); }
    finally { setBusy(false); }
  };

  const submitNote = async (e) => {
    e.preventDefault();
    if (!note.trim() || !selectedId) return;
    await runAction(() => incidentsAPI.addNote(selectedId, { note: note.trim() }), 'Note added.');
    setNote('');
  };

  const transition = async (target) => {
    if (target === 'acknowledged') return runAction(() => incidentsAPI.acknowledge(selectedId, {}), 'Incident acknowledged.');
    if (target === 'resolved') return runAction(() => incidentsAPI.resolve(selectedId, { reason: 'Resolved from dashboard' }), 'Incident resolved.');
    if (target === 'dismissed') return runAction(() => incidentsAPI.dismiss(selectedId, { reason: 'Dismissed from dashboard' }), 'Incident dismissed.');
    if (target === 'reopened') return runAction(() => incidentsAPI.reopen(selectedId, { reason: 'Reopened from dashboard' }), 'Incident reopened.');
    if (target === 'investigating') return runAction(() => incidentsAPI.updateStatus(selectedId, { status: 'investigating' }), 'Incident moved to investigating.');
  };

  const byStatus = stats?.by_status || {};
  const byRisk = stats?.by_risk_level || stats?.risk_distribution || {};

  return (
    <div className="space-y-6">
      {!embedded && <div><h1 className="text-3xl font-bold mb-2">Incident Management</h1><p className="text-text-secondary">Persistent incident records from canonical backend data.</p></div>}
      <SelectedJobNotice title="Selected analysis context" />

      <div className="grid grid-cols-2 xl:grid-cols-6 gap-4">
        <StatCard label="Total" value={stats?.total ?? total} />
        <StatCard label="New" value={byStatus.new ?? '—'} tone="text-warning" />
        <StatCard label="Acknowledged" value={byStatus.acknowledged ?? '—'} />
        <StatCard label="Investigating" value={byStatus.investigating ?? '—'} tone="text-info" />
        <StatCard label="Resolved" value={byStatus.resolved ?? '—'} tone="text-safe" />
        <StatCard label="Critical" value={byRisk.CRITICAL ?? '—'} tone="text-critical" />
      </div>

      <div className="panel-border rounded-lg p-5 space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div><h2 className="text-lg font-semibold flex items-center gap-2"><AlertTriangle className="w-5 h-5 text-warning" />Incident Directory</h2><p className="text-xs text-text-muted mt-1">Canonical RE-003 incidents are distinct from selected-video intrusion events.</p></div>
          <div className="flex flex-wrap gap-2">
            <button onClick={load} className="px-3 py-2 rounded-lg border border-border text-sm flex items-center gap-2 hover:border-cyan/40"><RefreshCw className="w-4 h-4" />Refresh</button>
            <button onClick={sync} disabled={busy} className="px-3 py-2 rounded-lg border border-cyan/40 text-cyan text-sm disabled:opacity-50">Sync from RE-003</button>
          </div>
        </div>

        {error && <div className="p-3 rounded-lg border border-critical/30 bg-critical/10 text-critical text-sm">{error}</div>}
        {notice && <div className="p-3 rounded-lg border border-safe/30 bg-safe/10 text-safe text-sm">{notice}</div>}

        <div className="flex flex-wrap gap-2 items-center">
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search incident ID, status, worker..." className="bg-secondary border border-border rounded px-3 py-1.5 text-sm min-w-[220px]" />
          <select value={status} onChange={(e) => setStatus(e.target.value)} className="bg-secondary border border-border rounded px-2 py-1.5 text-sm">{STATUS_OPTIONS.map((s) => <option key={s} value={s}>{s === 'all' ? 'All statuses' : s}</option>)}</select>
          <select value={riskLevel} onChange={(e) => setRiskLevel(e.target.value)} className="bg-secondary border border-border rounded px-2 py-1.5 text-sm">{LEVEL_OPTIONS.map((l) => <option key={l} value={l}>{l === 'all' ? 'All severities' : l}</option>)}</select>
          <div className="ml-auto text-xs text-text-muted">Showing {filtered.length} of {total}</div>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_440px] gap-6">
          <div className="overflow-x-auto border border-border rounded-lg">
            <table className="w-full min-w-[680px]">
              <thead className="bg-secondary/60 border-b border-border"><tr><th className="text-left p-3 text-xs text-text-secondary">Incident</th><th className="text-left p-3 text-xs text-text-secondary">Severity</th><th className="text-left p-3 text-xs text-text-secondary">Status</th><th className="text-left p-3 text-xs text-text-secondary">Source</th><th className="p-3"></th></tr></thead>
              <tbody>
                {loading ? <tr><td colSpan="5" className="p-8 text-center text-text-muted">Loading incidents...</td></tr>
                : filtered.length === 0 ? <tr><td colSpan="5" className="p-8 text-center text-text-muted">No incidents found. If the incident DB is empty, use Sync from RE-003.</td></tr>
                : filtered.map((inc) => (
                  <tr key={inc.incident_id} onClick={() => setSelectedId(inc.incident_id)} className={`border-b border-border cursor-pointer hover:bg-secondary/40 ${selectedId === inc.incident_id ? 'bg-cyan/5' : ''}`}>
                    <td className="p-3"><div className="font-mono text-xs text-cyan">{inc.incident_id}</div><div className="text-[11px] text-text-muted">{formatDateTime(inc.created_at) || '—'}</div></td>
                    <td className="p-3"><span className={`px-2 py-0.5 rounded text-[11px] border ${badge(inc.risk?.level)}`}>{inc.risk?.level || '—'}</span></td>
                    <td className="p-3 text-xs">{inc.status}</td>
                    <td className="p-3 text-xs text-text-muted font-mono">W{inc.source?.worker_id ?? '—'} / F{inc.source?.frame_id ?? '—'}</td>
                    <td className="p-3 text-text-muted"><ChevronRight className="w-4 h-4" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="panel-border rounded-lg p-4 space-y-4 min-h-[240px]">
            <div className="flex items-center justify-between"><h3 className="font-semibold">Incident Detail</h3>{selectedId && <button onClick={() => { setSelectedId(null); setDetail(null); setAudit([]); }} className="text-text-muted hover:text-text-primary"><X className="w-4 h-4" /></button>}</div>
            {!selectedId && <div className="text-sm text-text-muted">Select an incident to view details, lifecycle actions, notes, and audit history.</div>}
            {selectedId && detailLoading && <div className="text-sm text-text-muted">Loading detail...</div>}
            {detail && !detailLoading && (
              <>
                <div className="space-y-1 text-sm">
                  <div className="font-mono text-cyan">{detail.incident_id}</div>
                  <div className="flex flex-wrap gap-2 items-center"><span className={`px-2 py-0.5 rounded text-xs border ${badge(detail.risk?.level)}`}>{detail.risk?.level || '—'}</span><span className="text-text-muted text-xs">{detail.status}</span></div>
                  <div className="text-xs text-text-muted">Source: {detail.source?.run || '—'} · worker {detail.source?.worker_id ?? '—'} · frame {detail.source?.frame_id ?? '—'}</div>
                  <div className="text-xs text-text-muted">Created: {formatDateTime(detail.created_at) || '—'} · Updated: {formatDateTime(detail.updated_at) || '—'}</div>
                </div>
                <div className="bg-secondary/40 border border-border rounded p-3 text-xs space-y-2">
                  <div><div className="font-medium mb-1">Reasons</div><div className="text-text-secondary">{(detail.risk?.reasons || []).map((r) => typeof r === 'string' ? r : (r?.message || r?.rule_id || JSON.stringify(r))).join('; ') || '—'}</div></div>
                  <div><div className="font-medium mb-1">Evidence</div><div className="text-text-muted">{(detail.risk?.evidence || []).join(', ') || '—'}</div></div>
                </div>
                <div>
                  <div className="text-xs font-medium text-text-muted mb-2">Lifecycle Actions</div>
                  <div className="flex flex-wrap gap-2">
                    {allowedActions(detail.status).map((a) => <button key={a} disabled={busy} onClick={() => setConfirmAction(a)} className="px-2 py-1 text-xs rounded border border-border hover:border-cyan/40 disabled:opacity-50">{a}</button>)}
                    {allowedActions(detail.status).length === 0 && <span className="text-xs text-text-muted">No actions available.</span>}
                  </div>
                </div>
                {confirmAction && (
                  <div className="border border-warning/30 bg-warning/10 rounded p-3 text-xs space-y-2">
                    <div>Confirm action: <span className="font-semibold">{confirmAction}</span> for {detail.incident_id}?</div>
                    <div className="flex gap-2"><button disabled={busy} onClick={() => transition(confirmAction)} className="px-2 py-1 rounded bg-warning text-obsidian font-semibold disabled:opacity-50">Confirm</button><button onClick={() => setConfirmAction(null)} className="px-2 py-1 rounded border border-border">Cancel</button></div>
                  </div>
                )}
                <form onSubmit={submitNote} className="space-y-2">
                  <label className="text-xs font-medium text-text-muted">Add Note</label>
                  <textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add supervisor note..." rows={3} className="w-full px-3 py-2 bg-secondary border border-border rounded-lg text-sm" />
                  <button type="submit" disabled={busy || !note.trim()} className="px-3 py-1.5 text-xs rounded bg-cyan text-obsidian font-semibold disabled:opacity-50">Add Note</button>
                </form>
                <div>
                  <div className="text-sm font-medium mb-2">Audit History</div>
                  <div className="space-y-2 max-h-56 overflow-auto pr-1">
                    {audit.length === 0 ? <div className="text-xs text-text-muted">No audit entries returned.</div> : audit.map((a, i) => (
                      <div key={a.audit_id || `${a.action}-${a.created_at}-${i}`} className="text-xs border border-border rounded p-2 bg-secondary/30">
                        <div className="font-mono text-cyan">{a.action}</div>
                        <div className="text-text-muted">{a.prev_status || '—'} → {a.new_status || '—'} · {formatDateTime(a.created_at) || '—'}</div>
                        {a.actor && <div className="text-text-muted">Actor: {typeof a.actor === 'object' ? (a.actor.id || a.actor.type || JSON.stringify(a.actor)) : a.actor}</div>}
                        {a.note && <div className="text-text-secondary mt-1">{a.note}</div>}
                        {a.reason && <div className="text-text-muted">Reason: {a.reason}</div>}
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
