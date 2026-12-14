import React, { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, FileVideo, Loader, Play, RefreshCw, Settings2, Upload, X } from 'lucide-react';
import { videoAPI } from '../../services/api';
import { formatBytes, formatDuration } from '../../lib/formatError';
import Reveal from '../../components/ui/Reveal';

const FALLBACK_EXTENSIONS = ['.mp4', '.avi', '.mov', '.mkv', '.webm'];
const FALLBACK_MAX_MB = 512;

export default function VideoUploadPanel({
  onAnalyze,
  uploading,
  uploadProgress,
  error,
  hasExistingJob = false,
  onCancel,
}) {
  const [sources, setSources] = useState(null);
  const [dragActive, setDragActive] = useState(false);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [validationError, setValidationError] = useState('');
  const [showOptions, setShowOptions] = useState(false);
  const [frameStride, setFrameStride] = useState(1);
  const [maxFrames, setMaxFrames] = useState(0);
  const [conf, setConf] = useState(0.25);
  const inputRef = useRef(null);

  useEffect(() => {
    let cancelled = false;
    videoAPI
      .getSources()
      .then((response) => {
        if (!cancelled) setSources(response.data);
      })
      .catch(() => {
        if (!cancelled) setSources(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const allowedExtensions = useMemo(() => {
    const values = sources?.allowed_extensions;
    if (Array.isArray(values) && values.length) {
      return values.map((value) => String(value).toLowerCase());
    }
    return FALLBACK_EXTENSIONS;
  }, [sources]);

  const maxUploadMb = sources?.max_upload_mb || FALLBACK_MAX_MB;

  useEffect(() => {
    if (!file) {
      setPreview(null);
      return undefined;
    }

    const url = URL.createObjectURL(file);
    let cancelled = false;
    const video = document.createElement('video');
    video.preload = 'metadata';
    video.muted = true;
    video.playsInline = true;
    video.src = url;

    setPreview({ url, duration: null, thumbnail: null });

    video.onloadedmetadata = () => {
      if (cancelled) return;
      const duration = Number.isFinite(video.duration) ? video.duration : null;
      setPreview((current) => (current ? { ...current, duration } : current));
      try {
        const target = Math.min(Math.max(duration ? duration / 3 : 0, 0), 1.5);
        video.currentTime = target;
      } catch {
        // Thumbnail capture is optional; the video metadata is still shown.
      }
    };

    video.onseeked = () => {
      if (cancelled) return;
      try {
        const canvas = document.createElement('canvas');
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        const context = canvas.getContext('2d');
        context.drawImage(video, 0, 0);
        const thumbnail = canvas.toDataURL('image/jpeg', 0.82);
        setPreview((current) => (current ? { ...current, thumbnail } : current));
      } catch {
        // Some codecs cannot be decoded for a canvas thumbnail; the preview stays metadata-only.
      }
    };

    video.onerror = () => {
      if (!cancelled) setPreview({ url, duration: null, thumbnail: null });
    };

    return () => {
      cancelled = true;
      video.removeAttribute('src');
      video.load();
      URL.revokeObjectURL(url);
    };
  }, [file]);

  const validateFile = (candidate) => {
    if (!candidate) return 'No file was selected.';
    const name = candidate.name || '';
    const dot = name.lastIndexOf('.');
    const extension = dot >= 0 ? name.slice(dot).toLowerCase() : '';
    if (!allowedExtensions.includes(extension)) {
      return `Unsupported video format "${extension || 'unknown'}". Allowed: ${allowedExtensions.join(', ')}.`;
    }
    if (candidate.size > maxUploadMb * 1024 * 1024) {
      return `Video is ${formatBytes(candidate.size)}; the upload limit is ${maxUploadMb} MB.`;
    }
    return '';
  };

  const chooseFile = (candidate) => {
    const problem = validateFile(candidate);
    setValidationError(problem);
    if (problem) return;
    setFile(candidate);
  };

  const handleDrop = (event) => {
    event.preventDefault();
    event.stopPropagation();
    setDragActive(false);
    const candidate = event.dataTransfer?.files?.[0];
    if (candidate) chooseFile(candidate);
  };

  const handleDrag = (event) => {
    event.preventDefault();
    event.stopPropagation();
    if (event.type === 'dragenter' || event.type === 'dragover') setDragActive(true);
    if (event.type === 'dragleave') setDragActive(false);
  };

  const removeFile = () => {
    setFile(null);
    setPreview(null);
    setValidationError('');
    if (inputRef.current) inputRef.current.value = '';
  };

  const startAnalysis = async () => {
    if (!file || uploading) return;
    try {
      await onAnalyze(file, {
        frameStride: Number(frameStride) || 1,
        maxFrames: Math.max(0, Number(maxFrames) || 0),
        conf: Number(conf),
      });
    } catch {
      // The shared video service exposes the real backend error to the page.
    }
  };

  const activeError = validationError || error;

  return (
    <Reveal className="panel-border rounded-lg p-6 sm:p-8">
      <div className="flex flex-wrap items-start justify-between gap-4 mb-6">
        <div className="flex items-start gap-3">
          <div className="w-11 h-11 rounded-lg bg-deep-cyan border border-cyan/30 flex items-center justify-center flex-shrink-0">
            <Upload className="w-5 h-5 text-cyan" />
          </div>
          <div>
            <h2 className="text-xl font-semibold">Upload Industrial Video</h2>
            <p className="text-sm text-text-secondary mt-1">
              Send a recorded CCTV clip to the real AI-Sentinel detection and tracking pipeline.
            </p>
          </div>
        </div>
        {hasExistingJob && onCancel && (
          <button
            type="button"
            onClick={onCancel}
            className="inline-flex items-center gap-2 px-3 py-2 text-sm border border-border rounded-lg hover:border-cyan/50"
          >
            <X className="w-4 h-4" />
            Keep current analysis
          </button>
        )}
      </div>

      {!file ? (
        <div
          onDragEnter={handleDrag}
          onDragLeave={handleDrag}
          onDragOver={handleDrag}
          onDrop={handleDrop}
          className={`border-2 border-dashed rounded-lg p-8 sm:p-12 text-center transition-colors ${
            dragActive ? 'border-cyan bg-cyan/5' : 'border-border hover:border-cyan/40'
          }`}
        >
          <FileVideo className="w-12 h-12 text-text-muted mx-auto mb-4" />
          <h3 className="text-lg font-semibold mb-2">Drop a video here or browse</h3>
          <p className="text-sm text-text-secondary mb-1">
            Supported: {allowedExtensions.join(', ')}
          </p>
          <p className="text-xs text-text-muted mb-6">Maximum upload size: {maxUploadMb} MB</p>
          <input
            ref={inputRef}
            type="file"
            accept={`${allowedExtensions.join(',')},video/*`}
            className="hidden"
            id="command-center-video-upload"
            onChange={(event) => event.target.files?.[0] && chooseFile(event.target.files[0])}
            disabled={uploading}
          />
          <label
            htmlFor="command-center-video-upload"
            className={`inline-flex items-center gap-2 px-6 py-3 bg-gradient-to-r from-cyan to-deep-cyan text-obsidian font-semibold rounded-lg cursor-pointer hover:opacity-90 transition-opacity ${
              uploading ? 'opacity-60 pointer-events-none' : ''
            }`}
          >
            <Upload className="w-5 h-5" />
            Select Video File
          </label>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)] gap-5">
          <div className="rounded-lg overflow-hidden border border-border bg-black">
            <div className="relative w-full bg-black" style={{ aspectRatio: '16 / 9' }}>
              {preview?.thumbnail ? (
                <img
                  src={preview.thumbnail}
                  alt={`Preview thumbnail for ${file.name}`}
                  className="absolute inset-0 h-full w-full object-contain"
                />
              ) : (
                <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-text-muted">
                  <FileVideo className="w-10 h-10" />
                  <span className="text-xs">Preview thumbnail unavailable for this codec</span>
                </div>
              )}
              <div className="absolute left-3 top-3 px-2 py-1 rounded bg-obsidian/80 border border-border text-[11px] text-cyan">
                Selected video
              </div>
            </div>
          </div>

          <div className="flex flex-col justify-between gap-4">
            <div>
              <div className="text-xs uppercase tracking-wide text-text-muted mb-1">Selected file</div>
              <h3 className="font-semibold break-all">{file.name}</h3>
              <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-text-secondary">
                <span>{formatBytes(file.size)}</span>
                {preview?.duration ? <span>{formatDuration(preview.duration)}</span> : null}
                <span className="uppercase">{file.name.split('.').pop()}</span>
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              <input
                ref={inputRef}
                type="file"
                accept={`${allowedExtensions.join(',')},video/*`}
                className="hidden"
                id="command-center-video-replace"
                onChange={(event) => event.target.files?.[0] && chooseFile(event.target.files[0])}
                disabled={uploading}
              />
              <label
                htmlFor="command-center-video-replace"
                className="inline-flex items-center gap-2 px-3 py-2 border border-border rounded-lg text-sm hover:border-cyan/50 cursor-pointer"
              >
                <RefreshCw className="w-4 h-4" />
                Replace
              </label>
              <button
                type="button"
                onClick={removeFile}
                disabled={uploading}
                className="inline-flex items-center gap-2 px-3 py-2 border border-border rounded-lg text-sm hover:border-critical/50 hover:text-critical disabled:opacity-50"
              >
                <X className="w-4 h-4" />
                Remove
              </button>
            </div>

            <div>
              <button
                type="button"
                onClick={startAnalysis}
                disabled={uploading}
                className="w-full inline-flex items-center justify-center gap-2 px-5 py-3 bg-gradient-to-r from-cyan to-deep-cyan text-obsidian font-semibold rounded-lg hover:opacity-90 transition-opacity disabled:opacity-60"
              >
                {uploading ? (
                  <>
                    <Loader className="w-5 h-5 animate-spin" />
                    Uploading {uploadProgress > 0 ? `${uploadProgress}%` : '...'}
                  </>
                ) : (
                  <>
                    <Play className="w-5 h-5" />
                    Start AI Analysis
                  </>
                )}
              </button>
              {uploading && (
                <div className="mt-2 h-1.5 bg-secondary rounded-full overflow-hidden">
                  <div
                    className="h-full bg-cyan transition-all"
                    style={{ width: `${Math.max(2, uploadProgress)}%` }}
                  />
                </div>
              )}
              <p className="mt-2 text-xs text-text-muted">
                Upload progress is reported by the browser. Processing percentages come from the backend.
              </p>
            </div>
          </div>
        </div>
      )}

      <div className="mt-5 border-t border-border pt-4">
        <button
          type="button"
          onClick={() => setShowOptions((value) => !value)}
          className="inline-flex items-center gap-2 text-sm text-text-secondary hover:text-text-primary"
        >
          <Settings2 className="w-4 h-4" />
          {showOptions ? 'Hide processing options' : 'Processing options'}
        </button>
        {showOptions && (
          <div className="mt-4 grid grid-cols-1 sm:grid-cols-3 gap-4">
            <label className="block">
              <span className="block text-sm font-medium mb-1">Frame stride: {frameStride}</span>
              <input
                type="range"
                min="1"
                max="30"
                value={frameStride}
                onChange={(event) => setFrameStride(Number(event.target.value))}
                className="w-full accent-cyan"
                disabled={uploading}
              />
              <span className="text-xs text-text-muted">
                1 analyzes every frame. Higher values are faster and annotate only sampled frames.
              </span>
            </label>
            <label className="block">
              <span className="block text-sm font-medium mb-1">Max frames</span>
              <input
                type="number"
                min="0"
                max="200000"
                value={maxFrames}
                onChange={(event) => setMaxFrames(Math.max(0, Number(event.target.value) || 0))}
                className="w-full px-3 py-2 bg-secondary border border-border rounded-lg focus:outline-none focus:border-cyan text-text-primary"
                disabled={uploading}
              />
              <span className="text-xs text-text-muted">0 processes the complete video.</span>
            </label>
            <label className="block">
              <span className="block text-sm font-medium mb-1">Confidence threshold</span>
              <input
                type="number"
                min="0"
                max="1"
                step="0.05"
                value={conf}
                onChange={(event) => setConf(Math.min(1, Math.max(0, Number(event.target.value) || 0)))}
                className="w-full px-3 py-2 bg-secondary border border-border rounded-lg focus:outline-none focus:border-cyan text-text-primary"
                disabled={uploading}
              />
              <span className="text-xs text-text-muted">Passed to the existing PPE inference engine.</span>
            </label>
          </div>
        )}
      </div>

      {activeError && (
        <div className="mt-4 p-3 bg-critical/10 border border-critical/30 rounded-lg text-critical text-sm flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 mt-0.5 flex-shrink-0" />
          <span>{activeError}</span>
        </div>
      )}
    </Reveal>
  );
}
