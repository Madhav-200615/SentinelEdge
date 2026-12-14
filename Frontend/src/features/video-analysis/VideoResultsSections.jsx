import React from 'react';
import {
  Activity,
  AlertTriangle,
  Camera,
  CheckCircle2,
  Clock3,
  Cpu,
  Crosshair,
  Gauge,
  Layers,
  ScanLine,
  ShieldAlert,
  Users,
} from 'lucide-react';
import Reveal, { StaggerGroup, StaggerItem } from '../../components/ui/Reveal';
import { videoAPI } from '../../services/api';
import { formatDateTime, formatDuration } from '../../lib/formatError';

const RISK_STYLES = {
  LOW: 'bg-safe/10 text-safe border-safe/30',
  MEDIUM: 'bg-warning/10 text-warning border-warning/30',
  HIGH: 'bg-critical/10 text-critical border-critical/30',
  CRITICAL: 'bg-critical/15 text-critical border-critical/40',
};

function riskClass(level) {
  return RISK_STYLES[String(level || '').toUpperCase()] || 'bg-secondary text-text-secondary border-border';
}

function Metric({ icon: Icon, label, value, hint, accent = 'text-cyan' }) {
  return (
    <div className="panel-border rounded-lg p-5">
      <Icon className={`w-6 h-6 ${accent} mb-3`} />
      <div className="text-2xl font-bold font-mono">{value}</div>
      <div className="text-sm text-text-secondary">{label}</div>
      {hint ? <div className="mt-1 text-xs text-text-muted">{hint}</div> : null}
    </div>
  );
}

function SectionHeading({ icon: Icon, title, subtitle }) {
  return (
    <div className="flex items-start gap-3 mb-4">
      <div className="w-9 h-9 rounded-lg bg-secondary border border-border flex items-center justify-center flex-shrink-0">
        <Icon className="w-4 h-4 text-cyan" />
      </div>
      <div>
        <h3 className="text-lg font-semibold">{title}</h3>
        {subtitle ? <p className="text-sm text-text-secondary">{subtitle}</p> : null}
      </div>
    </div>
  );
}

export default function VideoResultsSections({ job, result }) {
  if (!result) return null;
  const summary = result.summary || {};
  const video = result.video || {};
  const components = result.components || {};
  const hazard = result.hazard_zones || {};
  const intrusions = result.intrusions || {};
  const evidence = result.evidence || {};
  const workers = Array.isArray(summary.workers) ? summary.workers : [];
  const riskDistribution = summary.risk_distribution || {};
  const riskTotal = Object.values(riskDistribution).reduce((sum, value) => sum + (Number(value) || 0), 0);
  const processingSeconds = result.processing_seconds ?? summary.processing_seconds ?? job?.processing_seconds;
  const ppeSummary = Array.isArray(summary.ppe_summary) ? summary.ppe_summary : [];
  const events = Array.isArray(intrusions.events) ? intrusions.events : [];
  const byZone = Array.isArray(hazard.by_zone) ? hazard.by_zone : [];
  const poseStatus = components.pose_estimation || 'unavailable';
  const poseAvailable = !String(poseStatus).toLowerCase().startsWith('unavailable');
  const evidenceNames = new Set();
  if (evidence.top_frame_file) evidenceNames.add(evidence.top_frame_file);
  events.forEach((event) => {
    if (event.evidence_file) evidenceNames.add(event.evidence_file);
  });
  workers.forEach((worker) => {
    if (worker.evidence_file) evidenceNames.add(worker.evidence_file);
  });
  const evidenceList = Array.from(evidenceNames);

  return (
    <div className="space-y-8">
      <Reveal className="space-y-4" amount={0.1}>
        <SectionHeading
          icon={ScanLine}
          title="Detection Summary"
          subtitle="Authoritative values returned by the backend for this exact uploaded job."
        />
        <StaggerGroup className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3">
          <StaggerItem>
            <Metric icon={ScanLine} label="Frames Processed" value={summary.frames_processed ?? 0} />
          </StaggerItem>
          <StaggerItem>
            <Metric icon={Users} label="Unique Worker Tracks" value={summary.unique_tracks ?? 0} accent="text-info" />
          </StaggerItem>
          <StaggerItem>
            <Metric icon={ShieldAlert} label="Max Risk Score" value={summary.max_risk_score ?? 0} accent="text-warning" />
          </StaggerItem>
          <StaggerItem>
            <Metric icon={Activity} label="Hazard-Zone Events" value={summary.hazard_zone_events ?? 0} accent="text-critical" />
          </StaggerItem>
          <StaggerItem>
            <Metric
              icon={Clock3}
              label="Processing Time"
              value={processingSeconds != null ? `${processingSeconds}s` : '—'}
              hint={video.duration_seconds ? `Source ${formatDuration(video.duration_seconds)}` : null}
            />
          </StaggerItem>
          <StaggerItem>
            <Metric
              icon={Gauge}
              label="Video Format"
              value={video.width && video.height ? `${video.width}×${video.height}` : '—'}
              hint={video.fps ? `${video.fps} fps` : null}
              accent="text-safe"
            />
          </StaggerItem>
        </StaggerGroup>
        {summary.sampled ? (
          <div className="text-xs text-text-muted">
            Frame sampling was enabled (stride {summary.frame_stride}). {summary.frames_decoded ?? 0} frames were
            decoded and {summary.frames_processed ?? 0} sampled frames were evaluated.
          </div>
        ) : null}
      </Reveal>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <Reveal className="panel-border rounded-lg p-6" amount={0.12}>
          <SectionHeading
            icon={Users}
            title="Worker Detection & Tracking"
            subtitle={components.worker_tracking || 'Tracking status is reported by the backend.'}
          />
          {workers.length ? (
            <div className="space-y-2 max-h-[26rem] overflow-auto pr-1">
              {workers.map((worker) => (
                <div key={worker.track_id} className="p-3 bg-secondary rounded-lg border border-border">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <div className="text-sm font-mono text-cyan">Track {worker.track_id}</div>
                      <div className="text-xs text-text-muted">
                        {worker.appearances} sampled frame observations
                        {worker.worst_frame != null ? ` · worst frame ${worker.worst_frame}` : ''}
                      </div>
                    </div>
                    <span className={`px-2 py-1 rounded text-xs border ${riskClass(worker.max_risk_level)}`}>
                      {worker.max_risk_level} · {worker.max_risk_score}
                    </span>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-text-muted">
                    <span>avg risk {worker.avg_risk_score}</span>
                    {Object.entries(worker.ppe_missing_counts || {}).map(([item, count]) => (
                      <span key={item}>
                        {item.replaceAll('_', ' ')} missing: {count}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-sm text-text-muted text-center py-8">No worker tracks were detected.</div>
          )}
          <p className="mt-3 text-xs text-text-muted border-t border-border pt-3">
            Track IDs are per-job observations, not verified personal identities. Person-detection confidence is not
            exposed by the current live engine result payload.
          </p>
        </Reveal>

        <Reveal className="panel-border rounded-lg p-6" amount={0.12}>
          <SectionHeading
            icon={Layers}
            title="PPE Detection by Class"
            subtitle="Aggregated from the real per-worker PPE evaluations in this job."
          />
          {ppeSummary.length ? (
            <div className="space-y-2">
              {ppeSummary.map((item) => {
                const total = (item.detected_observations || 0) + (item.missing_observations || 0);
                const detectedPct = total ? Math.round(((item.detected_observations || 0) / total) * 100) : 0;
                return (
                  <div key={item.item} className="p-3 bg-secondary rounded-lg border border-border">
                    <div className="flex items-center justify-between gap-3 text-sm">
                      <span className="font-medium">{item.label || item.item}</span>
                      <span className="font-mono text-xs text-text-secondary">
                        {item.detected_observations ?? 0} detected · {item.missing_observations ?? 0} missing
                      </span>
                    </div>
                    <div className="mt-2 h-1.5 bg-primary rounded-full overflow-hidden">
                      <div className="h-full bg-safe" style={{ width: `${detectedPct}%` }} />
                    </div>
                    <div className="mt-1 flex flex-wrap gap-x-3 text-[11px] text-text-muted">
                      <span>{detectedPct}% of observations detected</span>
                      {item.max_confidence != null ? <span>max confidence {item.max_confidence}</span> : null}
                      {item.avg_confidence != null ? <span>avg confidence {item.avg_confidence}</span> : null}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="text-sm text-text-muted text-center py-8">No PPE observations were returned.</div>
          )}
          <p className="mt-3 text-xs text-text-muted border-t border-border pt-3">
            Confidence values are the model's actual PPE crop confidences. They are not person-detection confidences.
          </p>
        </Reveal>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <Reveal className="panel-border rounded-lg p-6" amount={0.12}>
          <SectionHeading icon={Gauge} title="Risk Distribution" subtitle="Worker observations by live PPE heuristic." />
          <div className="space-y-3">
            {['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'].map((level) => {
              const count = riskDistribution[level] ?? 0;
              const pct = riskTotal ? Math.round((count / riskTotal) * 100) : 0;
              const color = { LOW: 'bg-safe', MEDIUM: 'bg-warning', HIGH: 'bg-critical', CRITICAL: 'bg-critical' }[level];
              return (
                <div key={level}>
                  <div className="flex justify-between text-sm mb-1">
                    <span className="text-text-secondary">{level}</span>
                    <span className="font-mono">
                      {count} {riskTotal ? `· ${pct}%` : ''}
                    </span>
                  </div>
                  <div className="h-2 bg-secondary rounded-full overflow-hidden">
                    <div className={`h-full ${color}`} style={{ width: `${Math.min(100, pct)}%` }} />
                  </div>
                </div>
              );
            })}
          </div>
          <div className="mt-4 text-xs text-text-muted border-t border-border pt-3">
            <div className="text-text-secondary mb-1">{result.risk_model?.name || 'Risk model'}</div>
            {result.risk_model?.note || result.risk_model?.rule || 'Risk model details are reported by the backend.'}
          </div>
        </Reveal>

        <Reveal className="panel-border rounded-lg p-6" amount={0.12}>
          <SectionHeading icon={Cpu} title="Pose & Advanced Analysis" subtitle="Only integrated capabilities are reported as available." />
          <div className="space-y-2">
            {Object.entries(components).map(([key, value]) => {
              const text = String(value);
              const available = !text.toLowerCase().startsWith('unavailable');
              return (
                <div key={key} className="flex items-start justify-between gap-3 p-3 bg-secondary rounded-lg border border-border">
                  <div>
                    <div className="text-sm font-medium">{key.replaceAll('_', ' ')}</div>
                    <div className="text-xs text-text-muted mt-1">{text}</div>
                  </div>
                  <span
                    className={`px-2 py-1 rounded text-xs border flex-shrink-0 ${
                      available ? 'bg-safe/10 text-safe border-safe/30' : 'bg-warning/10 text-warning border-warning/30'
                    }`}
                  >
                    {available ? 'Available' : 'Unavailable'}
                  </span>
                </div>
              );
            })}
          </div>
          <div className={`mt-3 p-3 rounded-lg text-sm border ${
            poseAvailable
              ? 'bg-safe/10 border-safe/30 text-safe'
              : 'bg-warning/10 border-warning/30 text-warning'
          }`}>
            {poseAvailable
              ? `Pose estimation is reported as integrated: ${poseStatus}`
              : 'Pose keypoints and skeletons are not shown because no deployable live pose model is integrated in this pipeline.'}
          </div>
        </Reveal>
      </div>

      <Reveal className="panel-border rounded-lg p-6" amount={0.1}>
        <SectionHeading
          icon={Crosshair}
          title="Hazard Zones & Intrusions"
          subtitle={`${hazard.enabled_count ?? 0} enabled zone(s) · ${intrusions.total_events ?? 0} intrusion event(s)`}
        />
        {byZone.length ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 mb-4">
            {byZone.map((zone) => (
              <div key={zone.zone_id} className="p-3 bg-secondary rounded-lg border border-border">
                <div className="flex items-center justify-between gap-3">
                  <div className="text-sm font-medium">{zone.name}</div>
                  <span className={`px-2 py-1 rounded text-xs border ${
                    zone.intrusion_events > 0
                      ? 'bg-critical/10 text-critical border-critical/30'
                      : 'bg-safe/10 text-safe border-safe/30'
                  }`}>
                    {zone.intrusion_events} events
                  </span>
                </div>
                <div className="mt-2 text-xs text-text-muted">
                  tracks: {zone.intruding_tracks?.length ? zone.intruding_tracks.join(', ') : 'none'} · observations:{' '}
                  {zone.sampled_frame_observations ?? 0}
                  {zone.cumulative_intrusion_seconds
                    ? ` · cumulative ${zone.cumulative_intrusion_seconds}s`
                    : ''}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="text-sm text-text-muted mb-4">
            No hazard zones were configured for this job. Configure zones on the Hazard Zones page to evaluate
            intrusions.
          </div>
        )}

        {events.length ? (
          <div className="space-y-2 max-h-[24rem] overflow-auto pr-1">
            {events.map((event) => (
              <div key={event.event_id} className="p-3 bg-secondary rounded-lg border border-border">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-sm">
                    <span className="font-mono text-cyan">{event.event_id}</span> · {event.zone_name} · track{' '}
                    {event.track_id}
                  </div>
                  <div className="text-xs text-text-muted font-mono">
                    frames {event.start_frame}–{event.end_frame}
                    {event.start_time_seconds != null ? ` · ${event.start_time_seconds}s` : ''}
                  </div>
                </div>
                {event.evidence_file ? (
                  <img
                    src={videoAPI.getEvidenceUrl(job.job_id, event.evidence_file)}
                    alt={`Evidence for ${event.event_id}`}
                    loading="lazy"
                    className="mt-2 w-full max-h-56 object-contain rounded border border-border bg-black"
                  />
                ) : null}
              </div>
            ))}
          </div>
        ) : (
          <div className="text-sm text-text-muted">No intrusion events were detected for the configured zones.</div>
        )}
        <p className="mt-3 text-xs text-text-muted border-t border-border pt-3">
          {intrusions.risk_score_impact || 'Hazard-zone intrusions are reported as a separate signal.'}
        </p>
      </Reveal>

      <Reveal className="panel-border rounded-lg p-6" amount={0.1}>
        <SectionHeading
          icon={Camera}
          title="Evidence Frames"
          subtitle={`${evidence.count ?? evidenceList.length} evidence image(s) stored as managed job artifacts.`}
        />
        {evidenceList.length ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {evidenceList.slice(0, 12).map((name) => (
              <a
                key={name}
                href={videoAPI.getEvidenceUrl(job.job_id, name)}
                target="_blank"
                rel="noreferrer"
                className="block rounded-lg overflow-hidden border border-border bg-black hover:border-cyan/50"
              >
                <img
                  src={videoAPI.getEvidenceUrl(job.job_id, name)}
                  alt={name}
                  loading="lazy"
                  className="w-full aspect-video object-contain"
                />
                <div className="px-2 py-1.5 text-[11px] text-text-muted truncate border-t border-border">{name}</div>
              </a>
            ))}
          </div>
        ) : (
          <div className="text-sm text-text-muted">No evidence frames were produced for this job.</div>
        )}
        <div className="mt-4">
          <a href="#video-evidence" className="text-sm text-cyan hover:text-cyan-highlight">
            ↑ Back to the video player
          </a>
        </div>
      </Reveal>

      <Reveal className="panel-border rounded-lg p-6" amount={0.1}>
        <SectionHeading icon={AlertTriangle} title="Processing Details & Limitations" subtitle="Authoritative backend metadata and honest analysis limits." />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="space-y-2 text-sm">
            <div className="flex justify-between gap-3 p-2 bg-secondary rounded">
              <span className="text-text-secondary">Job ID</span>
              <span className="font-mono text-cyan text-right">{job.job_id}</span>
            </div>
            <div className="flex justify-between gap-3 p-2 bg-secondary rounded">
              <span className="text-text-secondary">Created</span>
              <span className="text-right">{formatDateTime(job.created_at) || '—'}</span>
            </div>
            <div className="flex justify-between gap-3 p-2 bg-secondary rounded">
              <span className="text-text-secondary">Started</span>
              <span className="text-right">{formatDateTime(job.started_at) || '—'}</span>
            </div>
            <div className="flex justify-between gap-3 p-2 bg-secondary rounded">
              <span className="text-text-secondary">Finished</span>
              <span className="text-right">{formatDateTime(job.finished_at) || '—'}</span>
            </div>
            <div className="flex justify-between gap-3 p-2 bg-secondary rounded">
              <span className="text-text-secondary">Frame errors</span>
              <span className="text-right">{summary.frame_errors ?? 0}</span>
            </div>
          </div>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between gap-3 p-2 bg-secondary rounded">
              <span className="text-text-secondary">Frame stride</span>
              <span className="font-mono text-right">{result.params?.frame_stride ?? '—'}</span>
            </div>
            <div className="flex justify-between gap-3 p-2 bg-secondary rounded">
              <span className="text-text-secondary">Max frames</span>
              <span className="font-mono text-right">{result.params?.max_frames ?? '—'}</span>
            </div>
            <div className="flex justify-between gap-3 p-2 bg-secondary rounded">
              <span className="text-text-secondary">Confidence threshold</span>
              <span className="font-mono text-right">{result.params?.conf ?? '—'}</span>
            </div>
            <div className="flex justify-between gap-3 p-2 bg-secondary rounded">
              <span className="text-text-secondary">Annotated codec</span>
              <span className="font-mono text-right">{result.annotated?.codec || '—'}</span>
            </div>
            <div className="flex justify-between gap-3 p-2 bg-secondary rounded">
              <span className="text-text-secondary">Annotated frames</span>
              <span className="font-mono text-right">
                {result.annotated?.frames_written ?? 0}
                {result.annotated?.annotated_frames != null ? ` / ${result.annotated.annotated_frames} evaluated` : ''}
              </span>
            </div>
          </div>
        </div>

        {Array.isArray(result.limitations) && result.limitations.length ? (
          <ul className="mt-4 space-y-1 text-xs text-text-muted list-disc list-inside">
            {result.limitations.map((item, index) => (
              <li key={index}>{String(item)}</li>
            ))}
          </ul>
        ) : null}
        {result.notice ? (
          <div className="mt-3 p-3 bg-warning/10 border border-warning/30 rounded-lg text-warning text-sm">
            {result.notice}
          </div>
        ) : null}
        <div className="mt-4 flex items-center gap-2 text-xs text-safe">
          <CheckCircle2 className="w-4 h-4" />
          Results are separated from any AI-generated commentary.
        </div>
      </Reveal>
    </div>
  );
}
