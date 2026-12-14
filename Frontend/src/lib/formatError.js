export function formatError(err, fallback = 'Request failed') {
  const data = err?.response?.data;
  if (!data) {
    return err?.message || fallback;
  }
  if (typeof data.detail === 'string') {
    return data.detail;
  }
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((e) => {
        if (typeof e === 'string') return e;
        if (e && typeof e.msg === 'string') {
          const loc = Array.isArray(e.loc) ? e.loc.slice(1).join('.') : '';
          return loc ? `${loc}: ${e.msg}` : e.msg;
        }
        if (e && typeof e === 'object') {
          try {
            return JSON.stringify(e);
          } catch {
            return 'Validation error';
          }
        }
        return String(e);
      })
      .join('; ');
  }
  if (data.detail && typeof data.detail === 'object') {
    if (typeof data.detail.message === 'string') return data.detail.message;
    try {
      return JSON.stringify(data.detail);
    } catch {
      return fallback;
    }
  }
  if (typeof data.error === 'string') return data.error;
  if (data.error && typeof data.error.message === 'string') return data.error.message;
  return fallback;
}

export function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return 'Unknown size';
  const units = ['B', 'KB', 'MB', 'GB'];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(value >= 10 || unit === 0 ? 0 : 1)} ${units[unit]}`;
}

export function formatDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return null;
  const total = Math.round(seconds);
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return mins > 0 ? `${mins}m ${String(secs).padStart(2, '0')}s` : `${secs}s`;
}

export function formatDateTime(value) {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleString();
}
