import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, RefreshCw, Shield, Wifi, WifiOff, Clock } from 'lucide-react';
import { healthAPI } from '../services/api';
import HazardZones from './HazardZones';
import Incidents from './Incidents';
import { formatDateTime } from '../lib/formatError';

class TabErrorBoundary extends React.Component {
  constructor(props) { super(props); this.state = { hasError: false, error: null }; }
  static getDerivedStateFromError(error) { return { hasError: true, error }; }
  componentDidCatch(error, info) { console.error('SafetyOperations tab error', error, info); }
  componentDidUpdate(prevProps) { if (prevProps.tabKey !== this.props.tabKey && this.state.hasError) this.setState({ hasError: false, error: null }); }
  render() {
    if (this.state.hasError) {
      return (
        <div className="panel-border rounded-lg p-8 text-center">
          <AlertTriangle className="w-10 h-10 text-critical mx-auto mb-3" />
          <h3 className="text-lg font-semibold mb-2">This section could not be rendered</h3>
          <p className="text-sm text-text-muted mb-4">An unexpected UI error occurred. Other dashboard pages are unaffected.</p>
          <pre className="text-xs text-left bg-secondary/50 border border-border rounded p-3 overflow-auto max-h-40 text-critical">{String(this.state.error?.message || this.state.error)}</pre>
          <button onClick={() => this.setState({ hasError: false, error: null })} className="mt-4 px-4 py-2 rounded-lg border border-border text-sm hover:border-cyan/40">Retry</button>
        </div>
      );
    }
    return this.props.children;
  }
}

export default function SafetyOperations() {
  const [tab, setTab] = useState('hazard-zones');
  const [backendOk, setBackendOk] = useState(null);
  const [lastRefreshed, setLastRefreshed] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const checkHealth = useCallback(async () => {
    try { const r = await healthAPI.health(); setBackendOk(r?.data?.status === 'ok'); }
    catch { setBackendOk(false); }
    setLastRefreshed(new Date().toISOString());
  }, []);

  useEffect(() => { checkHealth(); }, [checkHealth, refreshKey]);

  const refresh = () => { setRefreshKey((k) => k + 1); };

  return (
    <div className="p-6 space-y-6 min-w-0">
      <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold mb-2">Safety Operations</h1>
          <p className="text-text-secondary max-w-3xl">Monitor hazardous areas, investigate safety incidents, and manage workplace safety events.</p>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <div className={`flex items-center gap-2 px-3 py-2 rounded-lg border ${backendOk === true ? 'border-safe/30 bg-safe/10 text-safe' : backendOk === false ? 'border-critical/30 bg-critical/10 text-critical' : 'border-border bg-secondary text-text-muted'}`}>
            {backendOk === true ? <Wifi className="w-4 h-4" /> : <WifiOff className="w-4 h-4" />}
            <span>{backendOk === true ? 'Backend connected' : backendOk === false ? 'Backend unavailable' : 'Checking backend...'}</span>
          </div>
          <div className="flex items-center gap-2 px-3 py-2 rounded-lg border border-border bg-secondary text-text-muted">
            <Clock className="w-4 h-4" />
            <span>Last refreshed: {formatDateTime(lastRefreshed) || '—'}</span>
          </div>
          <button onClick={refresh} className="flex items-center gap-2 px-3 py-2 rounded-lg border border-border hover:border-cyan/40 text-text-secondary hover:text-text-primary">
            <RefreshCw className="w-4 h-4" /> Refresh
          </button>
        </div>
      </div>

      <div className="flex gap-2 border-b border-border overflow-x-auto">
        <button onClick={() => setTab('hazard-zones')} className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors flex items-center gap-2 whitespace-nowrap ${tab === 'hazard-zones' ? 'border-cyan text-cyan' : 'border-transparent text-text-muted hover:text-text-primary'}`}>
          <Shield className="w-4 h-4" /> Hazard Zones
        </button>
        <button onClick={() => setTab('incidents')} className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors flex items-center gap-2 whitespace-nowrap ${tab === 'incidents' ? 'border-cyan text-cyan' : 'border-transparent text-text-muted hover:text-text-primary'}`}>
          <AlertTriangle className="w-4 h-4" /> Incident Management
        </button>
      </div>

      <TabErrorBoundary tabKey={`${tab}-${refreshKey}`}>
        {tab === 'hazard-zones' ? <HazardZones embedded refreshKey={refreshKey} /> : <Incidents embedded refreshKey={refreshKey} />}
      </TabErrorBoundary>
    </div>
  );
}
