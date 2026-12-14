import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { useLocation } from 'react-router-dom';
import { videoAPI } from '../services/api';
import { formatError } from '../lib/formatError';

const STORAGE_KEY = 'ai-sentinel.selected-video-job';
const LEGACY_STORAGE_KEY = 'ai-sentinel.latest-video-job';
const POLL_MS = 2000;
const TERMINAL = new Set(['completed', 'failed', 'cancelled', 'interrupted']);

const VideoJobContext = createContext(null);

function sortJobs(jobs) {
  return [...(jobs || [])].sort((a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0));
}

function upsertJob(list, job) {
  if (!job?.job_id) return list || [];
  const next = (list || []).filter((item) => item.job_id !== job.job_id);
  next.unshift(job);
  return sortJobs(next).slice(0, 25);
}

function readStoredJobId() {
  try {
    return window.localStorage.getItem(STORAGE_KEY) || window.localStorage.getItem(LEGACY_STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStoredJobId(jobId) {
  try {
    if (jobId) {
      window.localStorage.setItem(STORAGE_KEY, jobId);
      window.localStorage.setItem(LEGACY_STORAGE_KEY, jobId);
    } else {
      window.localStorage.removeItem(STORAGE_KEY);
      window.localStorage.removeItem(LEGACY_STORAGE_KEY);
    }
  } catch {
    // Storage is best-effort; backend remains authoritative.
  }
}

export function VideoJobProvider({ children }) {
  const location = useLocation();
  const [job, setJob] = useState(null);
  const [result, setResult] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [hydrating, setHydrating] = useState(false);
  const [resultLoading, setResultLoading] = useState(false);
  const [error, setError] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [cancelling, setCancelling] = useState(false);
  const [lastSyncedAt, setLastSyncedAt] = useState(null);

  const pollTimer = useRef(null);
  const activePollJobId = useRef(null);
  const jobRequestSeq = useRef(0);
  const resultRequestSeq = useRef(0);
  const mountedRef = useRef(true);
  const currentJobIdRef = useRef(null);
  const jobsRef = useRef([]);
  const hydratingRef = useRef(false);

  useEffect(() => {
    jobsRef.current = jobs;
  }, [jobs]);

  const stopPolling = useCallback(() => {
    activePollJobId.current = null;
    if (pollTimer.current) {
      clearTimeout(pollTimer.current);
      pollTimer.current = null;
    }
  }, []);

  const clearError = useCallback(() => setError(''), []);

  const loadResult = useCallback(async (jobId, { silent = false } = {}) => {
    if (!jobId) return null;
    const seq = ++resultRequestSeq.current;
    if (!silent) setResultLoading(true);
    try {
      const response = await videoAPI.getJobResult(jobId);
      if (!mountedRef.current || seq !== resultRequestSeq.current || currentJobIdRef.current !== jobId) return null;
      setResult(response.data);
      setError('');
      setLastSyncedAt(new Date().toISOString());
      return response.data;
    } catch (err) {
      if (!mountedRef.current || seq !== resultRequestSeq.current || currentJobIdRef.current !== jobId) return null;
      const status = err?.response?.status;
      if (status === 409) {
        // Expected while job is not complete or result is not yet ready.
        return null;
      }
      setError(formatError(err, 'Could not load the analysis result.'));
      return null;
    } finally {
      if (mountedRef.current && seq === resultRequestSeq.current) setResultLoading(false);
    }
  }, []);

  const applyJob = useCallback(
    async (data, { fetchResult = true } = {}) => {
      if (!data?.job_id || !mountedRef.current) return null;
      const previousJobId = currentJobIdRef.current;
      const changed = previousJobId !== data.job_id;
      currentJobIdRef.current = data.job_id;
      setJob(data);
      setJobs((previous) => upsertJob(previous, data));
      writeStoredJobId(data.job_id);
      if (changed) setResult(null);
      setLastSyncedAt(new Date().toISOString());

      const terminal = TERMINAL.has(data.status);
      if (terminal) {
        if (activePollJobId.current === data.job_id) stopPolling();
      }

      if (fetchResult && data.status === 'completed' && data.result_available !== false) {
        await loadResult(data.job_id, { silent: changed });
      }
      return data;
    },
    [loadResult, stopPolling]
  );

  const fetchJob = useCallback(
    async (jobId, { fetchResult = true } = {}) => {
      if (!jobId) return null;
      const seq = ++jobRequestSeq.current;
      try {
        const response = await videoAPI.getJob(jobId);
        if (!mountedRef.current || seq !== jobRequestSeq.current) return null;
        return await applyJob(response.data, { fetchResult });
      } catch (err) {
        if (!mountedRef.current || seq !== jobRequestSeq.current) return null;
        throw err;
      }
    },
    [applyJob]
  );

  const pollJob = useCallback(
    (jobId) => {
      if (!jobId) return;
      if (activePollJobId.current === jobId && pollTimer.current) return;
      stopPolling();
      activePollJobId.current = jobId;

      const tick = async () => {
        if (!mountedRef.current || activePollJobId.current !== jobId) return;
        try {
          const response = await videoAPI.getJob(jobId);
          if (!mountedRef.current || activePollJobId.current !== jobId) return;
          if (currentJobIdRef.current && currentJobIdRef.current !== jobId) return;
          const data = response.data;
          await applyJob(data, { fetchResult: data.status === 'completed' });
          if (TERMINAL.has(data.status)) {
            if (activePollJobId.current === jobId) stopPolling();
            return;
          }
        } catch (err) {
          if (mountedRef.current && activePollJobId.current === jobId) {
            setError(formatError(err, 'Could not read the video job status.'));
            stopPolling();
          }
          return;
        }
        if (mountedRef.current && activePollJobId.current === jobId) {
          pollTimer.current = setTimeout(tick, POLL_MS);
        }
      };

      tick();
    },
    [applyJob, stopPolling]
  );

  const refreshJobs = useCallback(async ({ selectLatestIfMissing = false } = {}) => {
    try {
      const response = await videoAPI.getJobs({ limit: 25 });
      if (!mountedRef.current) return [];
      const list = sortJobs(response.data?.jobs || []);
      setJobs(list);
      setLastSyncedAt(new Date().toISOString());
      if (selectLatestIfMissing && !currentJobIdRef.current && list[0]) {
        await applyJob(list[0]);
        if (!TERMINAL.has(list[0].status)) pollJob(list[0].job_id);
      }
      return list;
    } catch (err) {
      if (mountedRef.current) setError(formatError(err, 'Could not load video jobs.'));
      return [];
    }
  }, [applyJob, pollJob]);

  const selectJob = useCallback(
    async (jobId) => {
      if (!jobId) return null;
      setError('');
      setLoading(true);
      stopPolling();
      try {
        const existing = jobsRef.current.find((item) => item.job_id === jobId);
        if (existing) await applyJob(existing, { fetchResult: false });
        const data = await fetchJob(jobId, { fetchResult: true });
        if (data && !TERMINAL.has(data.status)) pollJob(jobId);
        return data;
      } catch (err) {
        if (mountedRef.current) setError(formatError(err, 'Could not select the video job.'));
        return null;
      } finally {
        if (mountedRef.current) setLoading(false);
      }
    },
    [applyJob, fetchJob, pollJob, stopPolling]
  );

  const hydrate = useCallback(async () => {
    if (hydratingRef.current) return;
    hydratingRef.current = true;
    setHydrating(true);
    setLoading(true);
    setError('');
    try {
      const storedId = readStoredJobId();
      let list = [];
      try {
        const response = await videoAPI.getJobs({ limit: 25 });
        list = sortJobs(response.data?.jobs || []);
        if (mountedRef.current) setJobs(list);
      } catch (err) {
        if (!storedId) throw err;
      }

      let selected = null;
      if (storedId) {
        selected = list.find((item) => item.job_id === storedId) || null;
        if (!selected) {
          try {
            selected = (await videoAPI.getJob(storedId)).data;
          } catch (err) {
            if (err?.response?.status !== 404) throw err;
          }
        }
      }
      if (!selected) selected = list[0] || null;

      if (selected) {
        await applyJob(selected, { fetchResult: selected.status === 'completed' });
        if (!TERMINAL.has(selected.status)) {
          pollJob(selected.job_id);
        }
      } else {
        currentJobIdRef.current = null;
        setJob(null);
        setResult(null);
      }
    } catch (err) {
      if (mountedRef.current) setError(formatError(err, 'Could not recover the latest video job.'));
    } finally {
      hydratingRef.current = false;
      if (mountedRef.current) {
        setLoading(false);
        setHydrating(false);
      }
    }
  }, [applyJob, pollJob]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      stopPolling();
    };
  }, [stopPolling]);

  const hasHydratedRef = useRef(false);
  useEffect(() => {
    if (!location.pathname.startsWith('/app')) return;
    if (hasHydratedRef.current) return;
    hasHydratedRef.current = true;
    hydrate();
  }, [location.pathname, hydrate]);

  const uploadVideo = useCallback(
    async (file, options = {}) => {
      if (!file) throw new Error('No video file was selected.');
      stopPolling();
      setUploading(true);
      setUploadProgress(0);
      setError('');

      const formData = new FormData();
      formData.append('file', file);
      if (options.frameStride != null) formData.append('frame_stride', String(options.frameStride));
      if (options.maxFrames != null) formData.append('max_frames', String(options.maxFrames));
      if (options.conf != null) formData.append('conf', String(options.conf));

      try {
        const response = await videoAPI.uploadVideo(formData, {
          onUploadProgress: (event) => {
            if (event.total) {
              setUploadProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
            }
          },
        });
        const data = response.data;
        await applyJob(data, { fetchResult: false });
        if (!TERMINAL.has(data.status)) pollJob(data.job_id);
        return data;
      } catch (err) {
        const message = formatError(err, 'Video upload failed.');
        setError(message);
        throw err;
      } finally {
        if (mountedRef.current) setUploading(false);
      }
    },
    [applyJob, pollJob, stopPolling]
  );

  const cancelJob = useCallback(async () => {
    const jobId = currentJobIdRef.current;
    if (!jobId) return null;
    setCancelling(true);
    setError('');
    try {
      const response = await videoAPI.cancelJob(jobId);
      const data = response.data;
      await applyJob(data, { fetchResult: data.status === 'completed' });
      if (TERMINAL.has(data.status)) {
        stopPolling();
      } else {
        pollJob(jobId);
      }
      return data;
    } catch (err) {
      if (mountedRef.current) setError(formatError(err, 'Could not cancel the video job.'));
      return null;
    } finally {
      if (mountedRef.current) setCancelling(false);
    }
  }, [applyJob, pollJob, stopPolling]);

  const refreshJob = useCallback(async () => {
    const jobId = currentJobIdRef.current;
    if (!jobId) return hydrate();
    setLoading(true);
    try {
      const data = await fetchJob(jobId, { fetchResult: true });
      if (data && !TERMINAL.has(data.status)) pollJob(jobId);
      await refreshJobs();
      return data;
    } catch (err) {
      if (mountedRef.current) setError(formatError(err, 'Could not refresh the video job.'));
      return null;
    } finally {
      if (mountedRef.current) setLoading(false);
    }
  }, [fetchJob, hydrate, pollJob, refreshJobs]);

  const value = useMemo(
    () => ({
      job,
      result,
      jobs,
      latestJob: job || jobs[0] || null,
      selectedJobId: job?.job_id || null,
      loading,
      hydrating,
      resultLoading,
      error,
      uploading,
      uploadProgress,
      cancelling,
      lastSyncedAt,
      hasSelectedJob: Boolean(job),
      isTerminal: job ? TERMINAL.has(job.status) : false,
      isCompleted: job?.status === 'completed',
      uploadVideo,
      cancelJob,
      refreshJob,
      refreshJobs,
      selectJob,
      loadResult,
      clearError,
      stopPolling,
    }),
    [
      job,
      result,
      jobs,
      loading,
      hydrating,
      resultLoading,
      error,
      uploading,
      uploadProgress,
      cancelling,
      lastSyncedAt,
      uploadVideo,
      cancelJob,
      refreshJob,
      refreshJobs,
      selectJob,
      loadResult,
      clearError,
      stopPolling,
    ]
  );

  return <VideoJobContext.Provider value={value}>{children}</VideoJobContext.Provider>;
}

export function useVideoJob() {
  const context = useContext(VideoJobContext);
  if (!context) {
    throw new Error('useVideoJob must be used inside a VideoJobProvider.');
  }
  return context;
}
