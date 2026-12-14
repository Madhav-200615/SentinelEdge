import React from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { AlertTriangle, CheckCircle2, Clock3, Loader, RotateCcw, XCircle } from 'lucide-react';
import Reveal from '../../components/ui/Reveal';
import { formatDateTime } from '../../lib/formatError';

const STATUS_STYLES = {
  queued: 'bg-info/10 text-info border-info/30',
  running: 'bg-cyan/10 text-cyan border-cyan/30',
  completed: 'bg-safe/10 text-safe border-safe/30',
  failed: 'bg-critical/10 text-critical border-critical/30',
  cancelled: 'bg-warning/10 text-warning border-warning/30',
  interrupted: 'bg-warning/10 text-warning border-warning/30',
};

const STATUS_LABELS = {
  queued: 'Queued',
  running: 'Processing',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
  interrupted: 'Interrupted',
};

export default function ProcessingStatusCard({
  job,
  result,
  cancelling,
  onCancel,
  onAnalyzeAnother,
  error,
}) {
  const reduceMotion = useReducedMotion();
  if (!job) return null;
  const status = job.status;
  const pending = status === 'queued' || status === 'running';
  const progress = job.progress || {};
  const percent = progress.percent;
  const annotated = result?.annotated || job.annotated_video || null;

  const content = (
    <div className="panel-border rounded-lg p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-xs text-text-muted uppercase tracking-wide mb-1">Analysis Job</div>
          <h2 className="text-xl font-semibold font-mono">{job.job_id}</h2>
          <div className="mt-2 flex flex-wrap items-center gap-3 text-sm text-text-secondary">
            <span className={`px-2 py-1 rounded text-xs border ${STATUS_STYLES[status] || 'bg-secondary border-border'}`}>
              {STATUS_LABELS[status] || status}
            </span>
            {job.source?.filename ? <span className="truncate max-w-full">{job.source.filename}</span> : null}
            {job.created_at ? (
              <span className="text-xs text-text-muted">created {formatDateTime(job.created_at)}</span>
            ) : null}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {pending ? (
            <button
              type="button"
              onClick={onCancel}
              disabled={cancelling}
              className="inline-flex items-center gap-2 px-3 py-2 border border-critical/40 text-critical rounded-lg hover:bg-critical/10 disabled:opacity-50 text-sm"
            >
              <XCircle className="w-4 h-4" />
              {cancelling ? 'Cancelling...' : 'Cancel Job'}
            </button>
          ) : null}
          {!pending ? (
            <button
              type="button"
              onClick={onAnalyzeAnother}
              className="inline-flex items-center gap-2 px-3 py-2 border border-border rounded-lg hover:border-cyan/50 text-sm"
            >
              <RotateCcw className="w-4 h-4" />
              Analyze Another
            </button>
          ) : null}
        </div>
      </div>

      {pending ? (
        <div className="mt-4 space-y-3">
          <div className="flex items-center gap-3 text-cyan text-sm">
            {reduceMotion ? (
              <Loader className="w-5 h-5" />
            ) : (
              <motion.div
                animate={{ rotate: 360 }}
                transition={{ duration: 1.1, repeat: Infinity, ease: 'linear' }}
              >
                <Loader className="w-5 h-5" />
              </motion.div>
            )}
            <span>
              {status === 'queued'
                ? 'Queued — waiting for the serial video worker.'
                : 'Processing video with the PPE detection and tracking engine, and generating the annotated video.'}
            </span>
          </div>
          <div className="h-1.5 bg-secondary rounded-full overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-cyan to-info transition-all"
              style={{ width: `${percent != null ? Math.min(100, Math.max(1, percent)) : 8}%` }}
            />
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-muted font-mono">
            <span>Frames processed: {progress.frames_processed ?? 0}</span>
            <span>Frames decoded: {progress.frames_decoded ?? 0}</span>
            {percent != null ? (
              <span>Backend progress: {percent}%</span>
            ) : (
              <span>Progress percentage not exposed yet</span>
            )}
            {progress.frame_stride ? <span>Frame stride: {progress.frame_stride}</span> : null}
          </div>
          <div className="flex items-center gap-2 text-xs text-text-muted">
            <Clock3 className="w-3.5 h-3.5" />
            Status updates are polled from the backend. No progress value is fabricated.
          </div>
        </div>
      ) : null}

      {status === 'completed' ? (
        <div className="mt-4 space-y-2 text-sm">
          <div className="flex items-center gap-2 text-safe">
            <CheckCircle2 className="w-4 h-4" />
            Processing completed.{' '}
            {annotated?.available
              ? 'The annotated video artifact is ready.'
              : 'No annotated video artifact is available.'}
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-muted">
            {job.finished_at ? <span>finished {formatDateTime(job.finished_at)}</span> : null}
            {job.processing_seconds != null ? <span>processing {job.processing_seconds}s</span> : null}
            {result?.summary?.frames_processed != null ? (
              <span>{result.summary.frames_processed} frames evaluated</span>
            ) : null}
          </div>
        </div>
      ) : null}

      {['failed', 'cancelled', 'interrupted'].includes(status) ? (
        <div className="mt-4 p-3 bg-critical/10 border border-critical/30 rounded-lg text-critical text-sm flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 mt-0.5 flex-shrink-0" />
          <span>{job.error?.message || job.error?.detail || `Job ${status}.`}</span>
        </div>
      ) : null}

      {error ? (
        <div className="mt-3 p-3 bg-critical/10 border border-critical/30 rounded-lg text-critical text-sm">
          {error}
        </div>
      ) : null}
    </div>
  );

  return <Reveal amount={0.1}>{content}</Reveal>;
}
