import React, { useEffect, useMemo, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { AlertTriangle, Film, PlayCircle, Sparkles } from 'lucide-react';
import { videoAPI } from '../../services/api';
import { formatDuration } from '../../lib/formatError';

const easing = [0.22, 1, 0.36, 1];

export default function VideoPlayerPanel({ job, result }) {
  const reduceMotion = useReducedMotion();
  const annotated = result?.annotated || job?.annotated_video || null;
  const annotatedAvailable = Boolean(annotated?.available);
  const [mode, setMode] = useState(annotatedAvailable ? 'processed' : 'original');
  const [videoError, setVideoError] = useState('');

  useEffect(() => {
    setMode(annotatedAvailable ? 'processed' : 'original');
    setVideoError('');
  }, [job?.job_id, annotatedAvailable]);

  const video = result?.video || job?.video || {};
  const sourceUrl = useMemo(() => {
    if (!job?.job_id) return null;
    return mode === 'processed' && annotatedAvailable
      ? videoAPI.getAnnotatedUrl(job.job_id)
      : videoAPI.getMediaUrl(job.job_id);
  }, [job?.job_id, mode, annotatedAvailable]);

  const duration = video.duration_seconds ? formatDuration(video.duration_seconds) : null;
  const sourceLabel = mode === 'processed' ? 'AI processed video' : 'Original video';

  const content = (
    <div id="video-evidence" className="panel-border rounded-lg p-4 sm:p-6 scroll-mt-24">
      <div className="flex flex-wrap items-start justify-between gap-4 mb-4">
        <div>
          <div className="flex items-center gap-2 text-xs uppercase tracking-wide text-text-muted mb-1">
            <Film className="w-4 h-4 text-cyan" />
            Video Evidence
          </div>
          <h2 className="text-xl font-semibold">Annotated Video Playback</h2>
          <p className="text-sm text-text-secondary mt-1">
            {job?.source?.filename || 'Recorded video'} · Job{' '}
            <span className="font-mono text-cyan">{job?.job_id}</span>
          </p>
        </div>

        <div className="inline-flex rounded-lg border border-border bg-secondary p-1" role="group" aria-label="Video source">
          <button
            type="button"
            onClick={() => {
              setMode('original');
              setVideoError('');
            }}
            className={`inline-flex items-center gap-2 px-3 py-2 rounded-md text-sm transition-colors ${
              mode === 'original'
                ? 'bg-deep-cyan text-cyan border border-cyan/30'
                : 'text-text-secondary hover:text-text-primary'
            }`}
          >
            <PlayCircle className="w-4 h-4" />
            Original Video
          </button>
          <button
            type="button"
            onClick={() => {
              if (!annotatedAvailable) return;
              setMode('processed');
              setVideoError('');
            }}
            disabled={!annotatedAvailable}
            title={annotatedAvailable ? 'Play the backend-generated annotated video' : 'No annotated video is available for this job'}
            className={`inline-flex items-center gap-2 px-3 py-2 rounded-md text-sm transition-colors ${
              mode === 'processed'
                ? 'bg-deep-cyan text-cyan border border-cyan/30'
                : 'text-text-secondary hover:text-text-primary'
            } ${!annotatedAvailable ? 'opacity-50 cursor-not-allowed' : ''}`}
          >
            <Sparkles className="w-4 h-4" />
            AI Processed Video
          </button>
        </div>
      </div>

      <div
        className="relative w-full max-w-5xl mx-auto rounded-lg overflow-hidden border border-border bg-black"
        style={{ aspectRatio: '16 / 9', maxHeight: '72vh' }}
      >
        {sourceUrl ? (
          <video
            key={`${job?.job_id}-${mode}`}
            className="absolute inset-0 h-full w-full object-contain"
            src={sourceUrl}
            controls
            playsInline
            preload="metadata"
            onError={() => {
              setVideoError(
                mode === 'processed'
                  ? 'The annotated video could not be played. The backend artifact may still be generating or unavailable.'
                  : 'The original video could not be played by this browser.'
              );
            }}
          >
            Your browser does not support HTML5 video playback.
          </video>
        ) : (
          <div className="absolute inset-0 flex items-center justify-center text-text-muted text-sm">
            Video source is unavailable.
          </div>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-3 text-xs text-text-muted">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <span className="text-text-secondary">{sourceLabel}</span>
          {video.width && video.height ? (
            <span>
              {video.width}×{video.height}
            </span>
          ) : null}
          {video.fps ? <span>{video.fps} fps</span> : null}
          {duration ? <span>{duration}</span> : null}
          {mode === 'processed' && annotated?.codec ? (
            <span className="font-mono">codec: {annotated.codec}</span>
          ) : null}
        </div>
        <span>Streamed with HTTP Range requests from the authenticated backend.</span>
      </div>

      {videoError && (
        <div className="mt-3 p-3 bg-critical/10 border border-critical/30 rounded-lg text-critical text-sm flex items-start justify-between gap-3">
          <span className="flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 mt-0.5 flex-shrink-0" />
            {videoError}
          </span>
          {mode === 'processed' && (
            <button
              type="button"
              onClick={() => {
                setMode('original');
                setVideoError('');
              }}
              className="px-3 py-1.5 border border-critical/40 rounded-lg hover:bg-critical/10 flex-shrink-0"
            >
              Use original
            </button>
          )}
        </div>
      )}

      {!annotatedAvailable && (
        <div className="mt-3 p-3 bg-warning/10 border border-warning/30 rounded-lg text-warning text-sm">
          {annotated?.reason || 'No annotated video artifact is available for this job. The original video is shown.'}
        </div>
      )}
    </div>
  );

  if (reduceMotion) return content;

  return (
    <motion.div
      initial={{ opacity: 0, y: 34, scale: 0.985 }}
      whileInView={{ opacity: 1, y: 0, scale: 1 }}
      viewport={{ once: true, amount: 0.12 }}
      transition={{ duration: 0.75, ease: easing }}
    >
      {content}
    </motion.div>
  );
}
