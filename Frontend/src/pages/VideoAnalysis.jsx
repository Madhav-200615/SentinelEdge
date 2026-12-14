import React, { useMemo, useRef, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { Loader, RefreshCw, ShieldAlert } from 'lucide-react';
import { useVideoJob } from '../state/VideoJobContext';
import { videoAPI } from '../services/api';
import { formatError } from '../lib/formatError';
import SelectedJobNotice from '../components/SelectedJobNotice';
import VideoUploadPanel from '../features/video-analysis/VideoUploadPanel';
import ProcessingStatusCard from '../features/video-analysis/ProcessingStatusCard';
import VideoPlayerPanel from '../features/video-analysis/VideoPlayerPanel';
import VideoResultsSections from '../features/video-analysis/VideoResultsSections';

const TERMINAL = ['completed', 'failed', 'cancelled', 'interrupted'];
const POLL_MS = 2000;


function HazardMonitorCard({ job, result }) {
  const { selectJob } = useVideoJob();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [err, setErr] = useState('');
  const hz = result?.hazard_zones || {};
  const zones = (hz.zones || hz.by_zone || []).filter((z) => z.enabled !== false);
  const countBy = (s) => zones.filter((z) => (z.scope || z.owner_type) === s).length;
  const events = result?.summary?.hazard_zone_events ?? result?.intrusions?.total_events ?? 0;
  const active = zones.length > 0;
  const identity = hz.identity || {};
  const reprocess = async () => {
    if (!job?.job_id) return;
    setErr(''); setNotice('');
    try {
      setBusy(true);
      const eff = await videoAPI.getEffectiveZones(job.job_id);
      const ez = eff.data?.zones || [];
      const names = ez.map((z) => `${z.name} [${z.scope || z.owner_type}]`).slice(0, 8).join(', ') || 'No enabled applicable zones';
      const ok = window.confirm(`Reprocess video ${job.job_id}?

This creates a NEW analysis job using current applicable enabled zones. The original job/result/evidence is preserved.

Applicable zones (${ez.length}): ${names}${ez.length > 8 ? '...' : ''}

Proceed?`);
      if (!ok) return;
      const res = await videoAPI.reprocessJob(job.job_id, { confirm: true });
      setNotice(`Reprocess job created: ${res.data?.job_id}. Original job preserved.`);
      if (res.data?.job_id) await selectJob(res.data.job_id);
    } catch (e) { setErr(formatError(e, 'Could not reprocess video.')); }
    finally { setBusy(false); }
  };
  return (
    <div className="panel-border rounded-lg p-5 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold flex items-center gap-2"><ShieldAlert className="w-5 h-5 text-warning" />Hazard Zone Monitoring</h2>
          <p className="text-sm text-text-secondary">Selected video: <span className="font-mono text-cyan">{job?.job_id}</span></p>
        </div>
        <button type="button" onClick={reprocess} disabled={busy || !job?.job_id} className="px-3 py-2 rounded-lg border border-border text-sm flex items-center gap-2 disabled:opacity-50 hover:border-cyan/40"><RefreshCw className={`w-4 h-4 ${busy ? 'animate-spin' : ''}`} />Reprocess with Current Zones</button>
      </div>
      <div className={`text-sm font-medium ${active ? 'text-safe' : 'text-text-muted'}`}>{active ? 'Hazard monitoring active' : 'Hazard monitoring inactive — no enabled applicable zones'}</div>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-sm">
        <div className="bg-secondary/40 border border-border rounded p-3"><div className="text-xs text-text-muted">Applicable</div><div className="font-semibold">{zones.length}</div></div>
        <div className="bg-secondary/40 border border-border rounded p-3"><div className="text-xs text-text-muted">Global</div><div className="font-semibold">{countBy('global')}</div></div>
        <div className="bg-secondary/40 border border-border rounded p-3"><div className="text-xs text-text-muted">Site</div><div className="font-semibold">{countBy('site')}</div></div>
        <div className="bg-secondary/40 border border-border rounded p-3"><div className="text-xs text-text-muted">Camera</div><div className="font-semibold">{countBy('camera')}</div></div>
        <div className="bg-secondary/40 border border-border rounded p-3"><div className="text-xs text-text-muted">Intrusion Events</div><div className="font-semibold">{events}</div></div>
      </div>
      <div className="text-xs text-text-muted font-mono">camera: {identity.camera_id || 'unresolved'} · site: {identity.site_id || 'unresolved'}</div>
      <div className="text-xs text-text-muted">Completed job results do not auto-change when zones change. Reprocessing creates a new job and preserves original results/evidence.</div>
      {notice && <div className="text-xs text-safe">{notice}</div>}
      {err && <div className="text-xs text-critical">{err}</div>}
    </div>
  );
}

export default function VideoAnalysis() {
  const { job, result, hydrating, error, uploading, uploadProgress, cancelling, uploadVideo, cancelJob } = useVideoJob();
  const reduceMotion = useReducedMotion();
  const [showUpload, setShowUpload] = useState(false);
  const jobSectionRef = useRef(null);
  const uploadSectionRef = useRef(null);
  const uploadVisible = showUpload || (!job && !hydrating);
  const completed = job?.status === 'completed';
  const pending = job?.status === 'queued' || job?.status === 'running';

  const handleAnalyze = async (file, options) => {
    const created = await uploadVideo(file, options);
    setShowUpload(false);
    window.setTimeout(() => jobSectionRef.current?.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' }), 80);
    return created;
  };

  const handleAnalyzeAnother = () => {
    setShowUpload(true);
    window.setTimeout(() => uploadSectionRef.current?.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' }), 40);
  };

  return (
    <div className="p-6 space-y-8 pb-24">
      <motion.div initial={reduceMotion ? false : { opacity: 0, y: 20 }} animate={reduceMotion ? false : { opacity: 1, y: 0 }}>
        <h1 className="text-3xl font-bold mb-2">Video Safety Analysis Studio</h1>
        <p className="text-text-secondary">Upload recorded videos for real AI-Sentinel PPE detection, tracking, and risk assessment.</p>
      </motion.div>

      <SelectedJobNotice title="Shared selected analysis" />

      {hydrating && !job ? (
        <div className="panel-border rounded-lg p-8 flex items-center justify-center gap-3 text-text-muted">
          <Loader className="w-5 h-5 animate-spin" /> Restoring the selected analysis from backend...
        </div>
      ) : null}

      {uploadVisible ? (
        <div ref={uploadSectionRef} className="scroll-mt-20">
          <VideoUploadPanel
            onAnalyze={handleAnalyze}
            uploading={uploading}
            uploadProgress={uploadProgress}
            error={error}
            hasExistingJob={Boolean(job)}
            onCancel={() => setShowUpload(false)}
          />
        </div>
      ) : null}

      {job ? (
        <div ref={jobSectionRef} className="scroll-mt-20 space-y-8">
          <ProcessingStatusCard
            job={job}
            result={result}
            cancelling={cancelling}
            onCancel={cancelJob}
            onAnalyzeAnother={handleAnalyzeAnother}
            error={!uploadVisible ? error : ''}
          />
          {completed && result ? <HazardMonitorCard job={job} result={result} /> : null}
          {completed && result ? <><VideoPlayerPanel job={job} result={result} /><VideoResultsSections job={job} result={result} /></> : null}
          {completed && !result ? <div className="panel-border rounded-lg p-8 flex items-center justify-center gap-3 text-text-muted"><Loader className="w-5 h-5 animate-spin" /> Loading authoritative analysis result...</div> : null}
          {pending ? <div className="panel-border rounded-lg p-6 text-sm text-text-secondary flex items-center gap-3"><Loader className="w-4 h-4 text-cyan animate-spin" />Processing. Results will appear automatically when the backend marks this job completed.</div> : null}
        </div>
      ) : null}
    </div>
  );
}
