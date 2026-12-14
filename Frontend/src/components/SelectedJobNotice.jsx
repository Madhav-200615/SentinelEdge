import React from 'react';
import { AlertTriangle, Loader, RefreshCw, Video } from 'lucide-react';
import { useVideoJob } from '../state/VideoJobContext';
import { formatDateTime } from '../lib/formatError';

const statusTone = {
  queued: 'text-warning border-warning/30 bg-warning/10',
  running: 'text-cyan border-cyan/30 bg-cyan/10',
  completed: 'text-safe border-safe/30 bg-safe/10',
  failed: 'text-critical border-critical/30 bg-critical/10',
  cancelled: 'text-text-muted border-border bg-secondary',
  interrupted: 'text-warning border-warning/30 bg-warning/10',
};

export default function SelectedJobNotice({ title = 'Selected analysis', showRefresh = true }) {
  const { job, jobs, selectJob, refreshJob, loading, resultLoading, error, clearError } = useVideoJob();

  return (
    <div className="panel-border rounded-lg p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="text-xs uppercase tracking-wide text-text-muted">{title}</div>
          {job ? (
            <div className="flex flex-wrap items-center gap-2 mt-1">
              <span className="font-mono text-sm text-cyan">{job.job_id}</span>
              <span className={`text-xs px-2 py-0.5 rounded border ${statusTone[job.status] || 'text-text-muted border-border bg-secondary'}`}>
                {job.status}
              </span>
              <span className="text-xs text-text-muted truncate">
                {job.source?.filename || job.source?.source_id || 'Unknown source'}
              </span>
            </div>
          ) : (
            <div className="text-sm text-text-secondary mt-1">No analysis job selected. Upload or select a completed job to synchronize this page.</div>
          )}
        </div>
        <div className="flex items-center gap-2">
          <select
            value={job?.job_id || ''}
            onChange={(e) => e.target.value && selectJob(e.target.value)}
            className="bg-secondary border border-border rounded-lg px-3 py-2 text-xs text-text-primary max-w-[320px]"
            aria-label="Select analysis job"
          >
            <option value="" disabled>{jobs.length ? 'Select analysis job' : 'No jobs available'}</option>
            {jobs.map((item) => (
              <option key={item.job_id} value={item.job_id}>
                {item.job_id} — {item.status}
              </option>
            ))}
          </select>
          {showRefresh && (
            <button type="button" onClick={() => refreshJob()} className="px-3 py-2 rounded-lg border border-border text-text-secondary hover:text-text-primary hover:border-cyan/40 text-xs flex items-center gap-2">
              <RefreshCw className={`w-4 h-4 ${loading || resultLoading ? 'animate-spin' : ''}`} /> Sync
            </button>
          )}
        </div>
      </div>
      {job && (
        <div className="text-[11px] text-text-muted font-mono flex flex-wrap gap-x-4 gap-y-1">
          <span>Created: {formatDateTime(job.created_at) || '—'}</span>
          <span>Progress: {job.progress?.percent ?? 0}%</span>
          <span>Result: {job.result_available ? 'available' : 'not ready'}</span>
        </div>
      )}
      {error && (
        <div className="flex items-start gap-2 text-xs text-critical bg-critical/10 border border-critical/30 rounded-lg p-3">
          <AlertTriangle className="w-4 h-4 mt-0.5 flex-shrink-0" />
          <div className="flex-1">{error}</div>
          <button type="button" onClick={clearError} className="text-text-muted hover:text-text-primary">Dismiss</button>
        </div>
      )}
      {!job && !jobs.length && (
        <div className="flex items-center gap-2 text-xs text-text-muted">
          <Video className="w-4 h-4" /> Go to Overview or Video Analysis to upload a video.
        </div>
      )}
      {loading && !job && (
        <div className="flex items-center gap-2 text-xs text-text-muted"><Loader className="w-4 h-4 animate-spin" /> Loading selected job...</div>
      )}
    </div>
  );
}
