import React, { useEffect, useMemo, useRef, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { Activity, AlertTriangle, Clock3, FileVideo, Layers, ScanLine, ShieldAlert, Users } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useVideoJob } from '../state/VideoJobContext';
import ScrollProgress from '../components/ui/ScrollProgress';
import Reveal from '../components/ui/Reveal';
import VideoUploadPanel from '../features/video-analysis/VideoUploadPanel';
import ProcessingStatusCard from '../features/video-analysis/ProcessingStatusCard';
import VideoPlayerPanel from '../features/video-analysis/VideoPlayerPanel';
import SelectedJobNotice from '../components/SelectedJobNotice';
import { formatDateTime, formatDuration } from '../lib/formatError';

const easing = [0.22, 1, 0.36, 1];

function MetricCard({ icon: Icon, label, value, hint, tone = 'text-cyan' }) {
  return (
    <div className="panel-border rounded-lg p-5 bg-gradient-to-b from-secondary/60 to-transparent">
      <div className="flex items-center justify-between mb-3">
        <Icon className={`w-5 h-5 ${tone}`} />
        <span className="text-[11px] uppercase tracking-wide text-text-muted">Live</span>
      </div>
      <div className="text-2xl font-bold font-mono text-text-primary">{value}</div>
      <div className="text-sm text-text-secondary mt-1">{label}</div>
      {hint ? <div className="text-xs text-text-muted mt-2">{hint}</div> : null}
    </div>
  );
}

function statusTone(status) {
  const map = { completed: 'text-safe', running: 'text-cyan', queued: 'text-warning', failed: 'text-critical', cancelled: 'text-text-muted', interrupted: 'text-warning' };
  return map[status] || 'text-text-secondary';
}

export default function Overview() {
  const { job, result, jobs, hydrating, error, uploading, uploadProgress, cancelling, uploadVideo, cancelJob } = useVideoJob();
  const reduceMotion = useReducedMotion();
  const [showUpload, setShowUpload] = useState(false);
  const jobSectionRef = useRef(null);
  const uploadSectionRef = useRef(null);

  const uploadVisible = showUpload || (!job && !hydrating);
  const completed = job?.status === 'completed';
  const pending = job?.status === 'queued' || job?.status === 'running';
  const failed = job && ['failed', 'cancelled', 'interrupted'].includes(job.status);
  const summary = result?.summary || {};

  const metrics = useMemo(() => {
    if (!result || !completed) return [];
    const workers = summary.unique_tracks ?? summary.workers?.length ?? 0;
    const frames = summary.frames_processed ?? 0;
    const ppeObs = (summary.ppe_summary || []).reduce((acc, i) => acc + (Number(i.detected_observations) || 0) + (Number(i.missing_observations) || 0), 0);
    const hazardEvents = summary.hazard_zone_events ?? result.intrusions?.total_events ?? 0;
    const duration = result.processing_seconds ?? summary.processing_seconds ?? job?.processing_seconds;
    return [
      { icon: Users, label: 'Distinct Tracked Workers', value: workers, hint: 'Per-job ByteTrack IDs', tone: 'text-cyan' },
      { icon: ScanLine, label: 'Evaluated Frames', value: frames, hint: summary.sampled ? `Stride ${summary.frame_stride} · ${summary.frames_decoded ?? 0} decoded` : `${summary.frames_decoded ?? frames} decoded`, tone: 'text-info' },
      { icon: Layers, label: 'PPE Observations', value: ppeObs, hint: 'Detected + missing class observations', tone: 'text-safe' },
      { icon: ShieldAlert, label: 'Hazard-Zone Events', value: hazardEvents, hint: `${result.hazard_zones?.enabled_count ?? 0} enabled zone(s)`, tone: 'text-warning' },
      { icon: Clock3, label: 'Analysis Duration', value: duration != null ? `${duration}s` : '—', hint: result.video?.duration_seconds ? `Source ${formatDuration(result.video.duration_seconds)}` : 'Backend processing time', tone: 'text-cyan' },
    ];
  }, [result, completed, summary, job]);

  const hazard = useMemo(() => {
    const hz = result?.hazard_zones || {};
    const zones = hz.zones || hz.by_zone || [];
    const enabled = zones.filter((z) => z.enabled !== false);
    const countBy = (scope) => enabled.filter((z) => (z.scope || z.owner_type) === scope).length;
    return {
      active: completed && enabled.length > 0,
      total: enabled.length,
      global: countBy('global'),
      site: countBy('site'),
      camera: countBy('camera'),
      events: summary.hazard_zone_events ?? result?.intrusions?.total_events ?? 0,
      identity: hz.identity || {},
    };
  }, [result, completed, summary]);

  const recentActivity = useMemo(() => {
    if (!result || !completed) return [];
    const items = [];
    (result.intrusions?.events || []).slice(0, 5).forEach((ev) => {
      items.push({
        id: ev.event_id,
        title: `Hazard intrusion · ${ev.zone_name || ev.zone_id}`,
        detail: `Track ${ev.track_id} · frames ${ev.start_frame}–${ev.end_frame}${ev.start_time_seconds != null ? ` · ${ev.start_time_seconds}s` : ''}`,
        to: '/app/safety-operations',
        tone: 'text-warning',
      });
    });
    (result.summary?.workers || []).slice().sort((a,b)=>(b.max_risk_score||0)-(a.max_risk_score||0)).slice(0,4).forEach((w, idx) => {
      items.push({
        id: `worker-${w.track_id}`,
        title: `Worker ${idx + 1} (Track ${w.track_id})`,
        detail: `Max ${w.max_risk_level} ${w.max_risk_score} · ${w.appearances} appearances`,
        to: '/app/workers',
        tone: 'text-cyan',
      });
    });
    return items.slice(0, 8);
  }, [result, completed]);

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
      <ScrollProgress />
      <motion.div initial={reduceMotion ? false : { opacity: 0, y: 18 }} animate={reduceMotion ? false : { opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: easing }} className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-xs uppercase tracking-[0.2em] text-cyan/80 mb-2">AI-Sentinel Command Center</div>
          <h1 className="text-3xl font-bold mb-2">Operational Overview</h1>
          <p className="text-text-secondary max-w-3xl">Supervisor view for the selected industrial analysis. All metrics and evidence below are tied to the currently selected backend job.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {job ? <span className="px-3 py-1.5 rounded-lg border border-border bg-secondary text-xs text-text-secondary">Selected <span className="font-mono text-cyan">{job.job_id}</span></span> : null}
          {job && !showUpload ? <button type="button" onClick={handleAnalyzeAnother} className="px-3 py-2 rounded-lg border border-border hover:border-cyan/50 text-sm">Upload New Video</button> : null}
        </div>
      </motion.div>

      <SelectedJobNotice title="Shared selected analysis" />

      {hydrating && !job ? (
        <div className="panel-border rounded-lg p-8 flex items-center justify-center gap-3 text-text-muted"><Activity className="w-5 h-5 animate-pulse text-cyan" /> Restoring selected analysis from backend...</div>
      ) : null}

      {uploadVisible ? (
        <div ref={uploadSectionRef} className="scroll-mt-20">
          <VideoUploadPanel onAnalyze={handleAnalyze} uploading={uploading} uploadProgress={uploadProgress} error={error} hasExistingJob={Boolean(job)} onCancel={() => setShowUpload(false)} />
        </div>
      ) : null}

      {job ? (
        <div ref={jobSectionRef} className="scroll-mt-20 space-y-8">
          <ProcessingStatusCard job={job} result={result} cancelling={cancelling} onCancel={cancelJob} onAnalyzeAnother={handleAnalyzeAnother} error={!uploadVisible ? error : ''} />

          <Reveal className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-4" amount={0.12}>
            <div className="panel-border rounded-lg p-5 md:col-span-2 xl:col-span-1">
              <div className="text-xs uppercase tracking-wide text-text-muted mb-2">Analysis Status</div>
              <div className={`text-xl font-semibold capitalize ${statusTone(job.status)}`}>{job.status}</div>
              <div className="text-xs text-text-muted mt-3 space-y-1 font-mono">
                <div>Job: {job.job_id}</div>
                <div>Created: {formatDateTime(job.created_at) || '—'}</div>
                <div>Finished: {formatDateTime(job.finished_at) || '—'}</div>
                <div>Duration: {job.processing_seconds != null ? `${job.processing_seconds}s` : '—'}</div>
              </div>
            </div>
            {completed && result ? metrics.map((m) => <MetricCard key={m.label} {...m} />) : (
              <div className="panel-border rounded-lg p-5 md:col-span-2 xl:col-span-4 flex items-center text-text-muted">
                {pending ? 'Operational metrics will appear when the backend completes this job.' : failed ? 'No completed analysis metrics available for this job state.' : 'Select a completed analysis to view operational metrics.'}
              </div>
            )}
          </Reveal>

          {completed && result ? <VideoPlayerPanel job={job} result={result} /> : null}

          {completed && result ? (
            <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
              <Reveal className="panel-border rounded-lg p-6 xl:col-span-2" amount={0.12}>
                <div className="flex items-center justify-between gap-3 mb-4">
                  <div>
                    <h2 className="text-lg font-semibold">Recent Analysis Activity</h2>
                    <p className="text-sm text-text-secondary">Actual events derived from the selected job result.</p>
                  </div>
                  <span className="text-xs text-text-muted font-mono">{job.job_id}</span>
                </div>
                {recentActivity.length ? (
                  <div className="space-y-3">
                    {recentActivity.map((item) => (
                      <Link key={item.id} to={item.to} className="block p-4 bg-secondary/60 rounded-lg border border-border hover:border-cyan/30 transition-colors">
                        <div className={`text-sm font-medium ${item.tone}`}>{item.title}</div>
                        <div className="text-xs text-text-muted mt-1 font-mono">{item.detail}</div>
                      </Link>
                    ))}
                  </div>
                ) : (
                  <div className="text-sm text-text-muted p-4 bg-secondary/40 rounded-lg border border-border">No hazard intrusion or worker-track activity available in this result.</div>
                )}
              </Reveal>

              <Reveal className="panel-border rounded-lg p-6" amount={0.12}>
                <h2 className="text-lg font-semibold mb-4">Analysis Context</h2>
                <div className="space-y-3 text-sm">
                  <div className="flex justify-between gap-3"><span className="text-text-muted">Source</span><span className="text-right break-all">{job.source?.filename || job.source?.source_id || '—'}</span></div>
                  <div className="flex justify-between gap-3"><span className="text-text-muted">Video</span><span className="text-right font-mono">{result.video?.width && result.video?.height ? `${result.video.width}×${result.video.height}` : '—'}</span></div>
                  <div className="flex justify-between gap-3"><span className="text-text-muted">Frames evaluated</span><span className="font-mono">{summary.frames_processed ?? '—'}</span></div>
                  <div className="border-t border-border pt-3 mt-3">
                    <div className="text-xs uppercase tracking-wide text-text-muted mb-2">Hazard Monitoring</div>
                    <div className={`text-sm font-medium ${hazard.active ? 'text-safe' : 'text-text-muted'}`}>{hazard.active ? 'Active' : 'Inactive - no enabled applicable zones'}</div>
                    <div className="text-xs text-text-muted mt-1">Applicable zones: {hazard.total} (Global {hazard.global}, Site {hazard.site}, Camera {hazard.camera})</div>
                    <div className="text-xs text-text-muted">Intrusion events: {hazard.events}</div>
                    <div className="text-[11px] text-text-muted mt-1 font-mono">camera: {hazard.identity.camera_id || 'unresolved'} · site: {hazard.identity.site_id || 'unresolved'}</div>
                  </div>
                  <div className="flex justify-between gap-3"><span className="text-text-muted">Tracks</span><span className="font-mono">{summary.unique_tracks ?? '—'}</span></div>
                  <div className="flex justify-between gap-3"><span className="text-text-muted">Risk model</span><span className="text-right text-xs">{result.risk_model?.name || '—'}</span></div>
                </div>
                <div className="mt-4 pt-4 border-t border-border text-xs text-text-muted">
                  {result.risk_model?.note || 'Risk model details reported by backend.'}
                </div>
              </Reveal>
            </div>
          ) : null}

          {completed && !result ? <div className="panel-border rounded-lg p-8 flex items-center justify-center gap-3 text-text-muted"><Activity className="w-5 h-5 animate-pulse text-cyan" /> Loading authoritative analysis result...</div> : null}
          {pending ? <Reveal className="panel-border rounded-lg p-6 text-sm text-text-secondary flex items-center gap-3" amount={0.1}><Activity className="w-4 h-4 text-cyan animate-pulse" /> Processing. Annotated evidence and metrics will appear automatically when the backend completes this job.</Reveal> : null}
          {failed && !showUpload ? <div className="text-sm text-text-muted">Use Upload New Video to submit another file, or inspect the backend-reported error above.</div> : null}
        </div>
      ) : null}

      <Reveal className="panel-border rounded-lg p-5" amount={0.05}>
        <div className="flex items-start gap-3">
          <AlertTriangle className="w-5 h-5 text-warning mt-0.5" />
          <div>
            <div className="text-sm font-medium">Data scope</div>
            <p className="text-sm text-text-secondary mt-1">This Command Center shows the selected video analysis only. Canonical RE-003 incidents/workers are available on their dedicated pages and are not conflated with per-job track IDs.</p>
          </div>
        </div>
      </Reveal>
    </div>
  );
}
