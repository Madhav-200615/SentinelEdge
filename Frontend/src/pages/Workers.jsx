import React, { useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { AlertTriangle, Camera, ChevronRight, Clock3, Download, FileText, ShieldAlert, User, Users } from 'lucide-react';
import { reportsAPI, videoAPI } from '../services/api';
import { useVideoJob } from '../state/VideoJobContext';
import SelectedJobNotice from '../components/SelectedJobNotice';
import { formatError } from '../lib/formatError';

const PPE_ITEMS = [
  { key: 'helmet', label: 'Hardhat / Helmet' },
  { key: 'safety_vest', label: 'Safety Vest' },
  { key: 'gloves', label: 'Gloves' },
  { key: 'safety_glasses', label: 'Safety Glasses' },
  { key: 'shoes', label: 'Safety Shoes' },
];

function riskBadge(level) {
  const v = String(level || '').toUpperCase();
  if (v === 'CRITICAL') return 'bg-critical/10 text-critical border-critical/30';
  if (v === 'HIGH') return 'bg-warning/10 text-warning border-warning/30';
  if (v === 'MEDIUM') return 'bg-info/10 text-info border-info/30';
  if (v === 'LOW') return 'bg-safe/10 text-safe border-safe/30';
  return 'bg-secondary text-text-secondary border-border';
}

function observationStatus(worker, itemKey) {
  const appearances = Number(worker?.appearances);
  const missing = worker?.ppe_missing_counts?.[itemKey];
  if (!Number.isFinite(appearances) || appearances <= 0 || missing == null || !Number.isFinite(Number(missing))) {
    return { state: 'Unknown', detail: 'No observation count returned by backend.', tone: 'text-text-muted', bar: 'bg-border', detected: null, missing: null, total: appearances || null };
  }
  const m = Math.max(0, Number(missing));
  const d = Math.max(0, appearances - m);
  if (d > 0) {
    return { state: 'Detected in observations', detail: `Detected in ${d}/${appearances} sampled observations; not detected in ${m}/${appearances}.`, tone: 'text-safe', bar: 'bg-safe', detected: d, missing: m, total: appearances };
  }
  return { state: 'Not detected', detail: `Not detected in ${appearances}/${appearances} sampled observations. This indicates detection absence, not confirmed non-wear.`, tone: 'text-warning', bar: 'bg-warning', detected: 0, missing: appearances, total: appearances };
}

function formatFrameTime(frame, fps) {
  if (frame == null || !Number.isFinite(Number(frame))) return null;
  const f = Number(frame);
  if (!Number.isFinite(Number(fps)) || Number(fps) <= 0) return `Frame ${f}`;
  const seconds = f / Number(fps);
  return `Frame ${f} (~${seconds.toFixed(2)}s, derived from frame/fps)`;
}

export default function Workers() {
  const { job, result, resultLoading } = useVideoJob();
  const [selectedTrackId, setSelectedTrackId] = useState(null);
  const [reportBusy, setReportBusy] = useState(false);
  const [reportMsg, setReportMsg] = useState('');
  const [reportErr, setReportErr] = useState('');

  const workers = useMemo(() => {
    const list = result?.summary?.workers || [];
    return [...list]
      .sort((a, b) => Number(a.track_id) - Number(b.track_id))
      .map((w, idx) => ({ ...w, label: `Worker ${idx + 1}`, index: idx + 1 }));
  }, [result]);

  useEffect(() => {
    if (!workers.length) { setSelectedTrackId(null); return; }
    if (!workers.some((w) => w.track_id === selectedTrackId)) setSelectedTrackId(workers[0].track_id);
  }, [workers, selectedTrackId]);

  const selected = workers.find((w) => w.track_id === selectedTrackId) || null;
  const fps = result?.video?.fps;
  const intrusions = useMemo(() => {
    const events = result?.intrusions?.events || [];
    if (!selected) return [];
    return events.filter((e) => Number(e.track_id) === Number(selected.track_id));
  }, [result, selected]);

  const evidenceFiles = useMemo(() => {
    if (!selected || !job) return [];
    const files = [];
    if (selected.evidence_file) files.push({ name: selected.evidence_file, label: `Worst frame evidence (frame ${selected.worst_frame ?? 'n/a'})` });
    intrusions.forEach((ev) => {
      if (ev.evidence_file) files.push({ name: ev.evidence_file, label: `Intrusion ${ev.event_id || ''} evidence`.trim() });
    });
    const seen = new Set();
    return files.filter((f) => { if (seen.has(f.name)) return false; seen.add(f.name); return true; });
  }, [selected, intrusions, job]);

  const generateWorkerReport = async () => {
    if (!job || !selected) return;
    setReportBusy(true); setReportErr(''); setReportMsg('');
    try {
      const payload = {
        title: `Worker Report - ${selected.label} (Track ${selected.track_id}) - ${job.job_id}`,
        format: 'json',
        worker_id: Number(selected.track_id),
        video_job_id: job.job_id,
      };
      const res = await reportsAPI.create(payload);
      setReportMsg(`Report created: ${res.data?.report_id || 'success'}.`);
    } catch (e) {
      setReportErr(formatError(e, 'Could not generate worker report.'));
    } finally {
      setReportBusy(false);
    }
  };

  return (
    <div className="p-6 space-y-6">
      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
        <h1 className="text-3xl font-bold mb-2">Worker Intelligence</h1>
        <p className="text-text-secondary">Per-job tracking records from the selected analysis. Labels are deterministic within this selected job only and are not permanent identities.</p>
      </motion.div>

      <SelectedJobNotice title="Shared selected analysis" />
      {result && <div className="mb-4 text-xs text-text-muted">Hazard zones: {(result?.hazard_zones?.zones||result?.hazard_zones?.by_zone||[]).filter(z=>z.enabled!==false).length>0 ? `Active (${(result?.hazard_zones?.zones||result?.hazard_zones?.by_zone||[]).filter(z=>z.enabled!==false).length} applicable)` : 'Inactive - no enabled applicable zones'} · Intrusion events: {result?.summary?.hazard_zone_events ?? result?.intrusions?.total_events ?? 0}</div>}

      {!job && <div className="panel-border rounded-lg p-8 text-center text-text-muted">Select or upload an analysis job to view worker tracking records.</div>}
      {job && job.status !== 'completed' && <div className="panel-border rounded-lg p-8 text-center text-text-muted">Selected job <span className="font-mono text-cyan">{job.job_id}</span> is {job.status}. Worker intelligence appears when processing completes.</div>}
      {job?.status === 'completed' && resultLoading && !result && <div className="panel-border rounded-lg p-8 text-center text-text-muted">Loading analysis result...</div>}

      {job?.status === 'completed' && result && (
        <div className="grid grid-cols-1 xl:grid-cols-[360px_minmax(0,1fr)] gap-6">
          <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="panel-border rounded-lg overflow-hidden">
            <div className="p-4 border-b border-border flex items-center justify-between">
              <div>
                <div className="text-sm font-medium flex items-center gap-2"><Users className="w-4 h-4 text-cyan" /> Worker Directory</div>
                <div className="text-xs text-text-muted mt-1">{workers.length} distinct tracked worker{workers.length === 1 ? '' : 's'} (by track_id)</div>
              </div>
              <span className="text-[11px] font-mono text-text-muted">{job.job_id}</span>
            </div>
            <div className="max-h-[70vh] overflow-auto">
              {workers.length === 0 ? (
                <div className="p-8 text-center text-text-muted text-sm">No tracked workers were detected in this selected analysis.</div>
              ) : workers.map((w) => {
                const active = w.track_id === selectedTrackId;
                return (
                  <button key={w.track_id} type="button" onClick={() => setSelectedTrackId(w.track_id)} className={`w-full text-left p-4 border-b border-border transition-colors ${active ? 'bg-cyan/10 border-l-2 border-l-cyan' : 'hover:bg-secondary/50'}`}>
                    <div className="flex items-center justify-between gap-3">
                      <div>
                        <div className="font-medium text-text-primary">{w.label}</div>
                        <div className="text-xs text-text-muted font-mono">Track #{w.track_id}</div>
                      </div>
                      <ChevronRight className={`w-4 h-4 ${active ? 'text-cyan' : 'text-text-muted'}`} />
                    </div>
                    <div className="mt-2 flex flex-wrap gap-2 text-[11px]">
                      <span className={`px-2 py-0.5 rounded border ${riskBadge(w.max_risk_level)}`}>{w.max_risk_level || 'N/A'} {w.max_risk_score ?? ''}</span>
                      <span className="px-2 py-0.5 rounded border border-border bg-secondary text-text-secondary">{w.appearances ?? 0} appearances</span>
                    </div>
                  </button>
                );
              })}
            </div>
          </motion.div>

          <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="panel-border rounded-lg p-6 space-y-6">
            {!selected ? (
              <div className="text-text-muted text-sm">Select a worker from the directory.</div>
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <div className="text-xs uppercase tracking-wide text-text-muted">Worker Identification (selected job only)</div>
                    <h2 className="text-2xl font-semibold mt-1">{selected.label}</h2>
                    <div className="text-sm text-text-secondary mt-1">Actual tracking ID: <span className="font-mono text-cyan">#{selected.track_id}</span> · Job <span className="font-mono text-cyan">{job.job_id}</span></div>
                    <div className="text-xs text-text-muted mt-2">This label is deterministic within the selected job. It is not a permanent employee identity and is not reconciled across videos.</div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" onClick={generateWorkerReport} disabled={reportBusy} className="px-3 py-2 rounded-lg bg-gradient-to-r from-cyan to-deep-cyan text-obsidian text-sm font-semibold disabled:opacity-60 flex items-center gap-2"><FileText className="w-4 h-4" />{reportBusy ? 'Generating...' : 'Generate Worker Report'}</button>
                  </div>
                </div>

                {(reportMsg || reportErr) && (
                  <div className={`p-3 rounded-lg text-sm border ${reportErr ? 'bg-critical/10 border-critical/30 text-critical' : 'bg-safe/10 border-safe/30 text-safe'}`}>{reportErr || reportMsg}</div>
                )}

                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  <div className="bg-secondary/50 border border-border rounded-lg p-3"><div className="text-xs text-text-muted">Appearances</div><div className="text-xl font-mono font-semibold">{selected.appearances ?? '—'}</div></div>
                  <div className="bg-secondary/50 border border-border rounded-lg p-3"><div className="text-xs text-text-muted">Max Risk</div><div className="text-xl font-mono font-semibold">{selected.max_risk_score ?? '—'}</div></div>
                  <div className="bg-secondary/50 border border-border rounded-lg p-3"><div className="text-xs text-text-muted">Avg Risk</div><div className="text-xl font-mono font-semibold">{selected.avg_risk_score ?? '—'}</div></div>
                  <div className="bg-secondary/50 border border-border rounded-lg p-3"><div className="text-xs text-text-muted">Max Level</div><div className={`inline-block mt-1 px-2 py-0.5 rounded border text-xs ${riskBadge(selected.max_risk_level)}`}>{selected.max_risk_level || 'N/A'}</div></div>
                </div>

                <div>
                  <h3 className="text-sm font-semibold mb-3 flex items-center gap-2"><ShieldAlert className="w-4 h-4 text-cyan" /> PPE Observations (actual evaluated categories)</h3>
                  <div className="space-y-3">
                    {PPE_ITEMS.map((item) => {
                      const st = observationStatus(selected, item.key);
                      const pct = st.total ? Math.round((st.detected / st.total) * 100) : 0;
                      return (
                        <div key={item.key} className="bg-secondary/40 border border-border rounded-lg p-3">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="text-sm font-medium">{item.label}</div>
                            <div className={`text-xs ${st.tone}`}>{st.state}</div>
                          </div>
                          <div className="mt-2 h-1.5 bg-primary rounded-full overflow-hidden"><div className={`${st.bar} h-full`} style={{ width: `${pct}%` }} /></div>
                          <div className="mt-1 text-[11px] text-text-muted">{st.detail}</div>
                        </div>
                      );
                    })}
                  </div>
                  <p className="mt-3 text-xs text-text-muted">PPE counts come from the selected job live heuristic result (`summary.workers[].ppe_missing_counts` and `appearances`). No per-worker confidence timeline is exposed by the current backend result.</p>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="bg-secondary/40 border border-border rounded-lg p-4">
                    <h3 className="text-sm font-semibold mb-2 flex items-center gap-2"><Clock3 className="w-4 h-4 text-cyan" /> Frames / Timestamps</h3>
                    <div className="text-sm text-text-secondary space-y-1">
                      <div>Worst frame: <span className="font-mono">{selected.worst_frame ?? '—'}</span></div>
                      <div>Worst frame time: <span className="font-mono">{formatFrameTime(selected.worst_frame, fps) || '—'}</span></div>
                      <div>Appearances: <span className="font-mono">{selected.appearances ?? '—'}</span> sampled observations</div>
                      {result?.summary?.frame_stride ? <div>Frame stride: <span className="font-mono">{result.summary.frame_stride}</span></div> : null}
                    </div>
                  </div>
                  <div className="bg-secondary/40 border border-border rounded-lg p-4">
                    <h3 className="text-sm font-semibold mb-2 flex items-center gap-2"><AlertTriangle className="w-4 h-4 text-warning" /> Hazard / Incident Associations</h3>
                    {intrusions.length ? (
                      <div className="space-y-2 max-h-48 overflow-auto pr-1">
                        {intrusions.map((ev) => (
                          <div key={ev.event_id || `${ev.zone_id}-${ev.start_frame}`} className="text-xs border border-border rounded p-2 bg-primary/30">
                            <div className="text-text-primary font-mono">{ev.event_id || 'Intrusion event'}</div>
                            <div className="text-text-muted">{ev.zone_name || ev.zone_id} · frames {ev.start_frame}–{ev.end_frame}{ev.start_time_seconds != null ? ` · ${ev.start_time_seconds}s–${ev.end_time_seconds}s` : ''}</div>
                          </div>
                        ))}
                      </div>
                    ) : <div className="text-sm text-text-muted">No hazard-zone intrusion events associated with this track in the selected job result.</div>}
                    <div className="mt-2 text-[11px] text-text-muted">Canonical incident DB records are not track-associated to this live video job; no fabricated association shown.</div>
                  </div>
                </div>

                <div>
                  <h3 className="text-sm font-semibold mb-3 flex items-center gap-2"><Camera className="w-4 h-4 text-cyan" /> Evidence Gallery</h3>
                  {evidenceFiles.length ? (
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                      {evidenceFiles.map((f) => (
                        <a key={f.name} href={videoAPI.getEvidenceUrl(job.job_id, f.name)} target="_blank" rel="noreferrer" className="block rounded-lg overflow-hidden border border-border bg-black hover:border-cyan/50">
                          <img src={videoAPI.getEvidenceUrl(job.job_id, f.name)} alt={f.label} loading="lazy" className="w-full aspect-video object-contain" />
                          <div className="p-2 border-t border-border">
                            <div className="text-[11px] text-text-secondary truncate">{f.label}</div>
                            <div className="text-[10px] text-text-muted font-mono truncate">{f.name}</div>
                          </div>
                        </a>
                      ))}
                    </div>
                  ) : <div className="text-sm text-text-muted bg-secondary/40 border border-border rounded-lg p-4">No evidence images available for this worker in the selected job result.</div>}
                </div>

                <div className="text-xs text-text-muted border-t border-border pt-4 flex items-start gap-2">
                  <User className="w-4 h-4 mt-0.5 text-cyan" />
                  <span>Reporting payload preserves actual `video_job_id` ({job.job_id}) and `worker_id`/tracking ID ({selected.track_id}). Report generation uses existing backend endpoints and does not fabricate historical records.</span>
                </div>
              </>
            )}
          </motion.div>
        </div>
      )}
    </div>
  );
}
