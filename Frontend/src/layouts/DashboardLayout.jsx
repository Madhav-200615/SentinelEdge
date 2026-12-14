import React, { useEffect, useMemo, useState } from 'react';
import { Outlet, NavLink, useNavigate } from 'react-router-dom';
import {
  Activity, AlertTriangle, FileText, LayoutDashboard, LogOut,
  Menu, MessageSquare, RefreshCw, Settings, Shield, Users, Video, X,
} from 'lucide-react';
import { authAPI, healthAPI } from '../services/api';
import { useVideoJob } from '../state/VideoJobContext';
import { formatDateTime } from '../lib/formatError';

const navItems = [
  { path: '/app/overview', icon: LayoutDashboard, label: 'Overview' },
  { path: '/app/video-analysis', icon: Video, label: 'Video Analysis' },
  { path: '/app/safety-operations', icon: Shield, label: 'Safety Operations' },
  { path: '/app/workers', icon: Users, label: 'Workers' },
  { path: '/app/ai-reports', icon: MessageSquare, label: 'AI & Reports' },
  { path: '/app/settings', icon: Settings, label: 'Settings' },
];

const statusStyles = {
  queued: 'text-warning border-warning/30 bg-warning/10',
  running: 'text-cyan border-cyan/30 bg-cyan/10',
  completed: 'text-safe border-safe/30 bg-safe/10',
  failed: 'text-critical border-critical/30 bg-critical/10',
  cancelled: 'text-text-muted border-border bg-secondary',
  interrupted: 'text-warning border-warning/30 bg-warning/10',
};

export default function DashboardLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [user, setUser] = useState(null);
  const [health, setHealth] = useState(null);
  const navigate = useNavigate();
  const { job, jobs, selectJob, refreshJob, loading, lastSyncedAt } = useVideoJob();

  useEffect(() => {
    authAPI.me().then((res) => setUser(res.data)).catch(() => navigate('/login'));
    healthAPI.health().then((res) => setHealth(res.data)).catch(() => setHealth(null));
  }, [navigate]);

  const handleLogout = async () => {
    try { await authAPI.logout(); } catch { /* session cookie cleared client-side by redirect */ }
    navigate('/login');
  };

  const selectedStatus = job?.status || 'no-job';
  const statusClass = statusStyles[selectedStatus] || 'text-text-muted border-border bg-secondary';
  const jobOptions = useMemo(() => jobs || [], [jobs]);

  return (
    <div className="min-h-screen bg-obsidian flex">
      <aside className={`${sidebarOpen ? 'w-64' : 'w-20'} bg-primary border-r border-border transition-all duration-300 flex flex-col`}>
        <div className="p-4 border-b border-border flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded bg-gradient-to-br from-cyan to-deep-cyan flex items-center justify-center">
              <Shield className="w-5 h-5 text-cyan-highlight" />
            </div>
            {sidebarOpen && <span className="font-semibold text-text-primary">AI Sentinel</span>}
          </div>
          <button onClick={() => setSidebarOpen(!sidebarOpen)} className="text-text-muted hover:text-text-primary" aria-label="Toggle sidebar">
            {sidebarOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>

        <nav className="flex-1 p-2 space-y-1">
          {navItems.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-lg transition-all ${
                  isActive
                    ? 'bg-deep-cyan text-cyan border border-cyan/30'
                    : 'text-text-secondary hover:text-text-primary hover:bg-secondary'
                }`
              }
            >
              <item.icon className="w-5 h-5 flex-shrink-0" />
              {sidebarOpen && <span className="text-sm">{item.label}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="p-4 border-t border-border">
          {sidebarOpen && user && (
            <div className="mb-3 text-xs text-text-muted">
              <div className="text-text-secondary">{user.username}</div>
              <div>Role: {user.role}</div>
            </div>
          )}
          <button
            onClick={handleLogout}
            className="flex items-center gap-2 w-full px-3 py-2 text-text-secondary hover:text-critical hover:bg-secondary rounded-lg transition-all"
          >
            <LogOut className="w-5 h-5" />
            {sidebarOpen && <span className="text-sm">Logout</span>}
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="bg-primary border-b border-border px-6 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-4 min-w-0">
              <div className="flex items-center gap-2 text-sm text-text-secondary">
                <Activity className="w-5 h-5 text-cyan" />
                <span>Command Center</span>
                <span className={`text-xs px-2 py-0.5 rounded border ${health?.status === 'ok' ? 'text-safe border-safe/30 bg-safe/10' : 'text-warning border-warning/30 bg-warning/10'}`}>
                  {health?.status === 'ok' ? 'Backend Online' : 'Backend Check'}
                </span>
              </div>
              <div className={`text-xs px-2 py-1 rounded border ${statusClass}`}>
                {job ? `Selected Job: ${job.job_id} • ${selectedStatus}` : 'No selected analysis job'}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <select
                value={job?.job_id || ''}
                onChange={(e) => e.target.value && selectJob(e.target.value)}
                className="bg-secondary border border-border rounded-lg px-3 py-2 text-xs text-text-primary max-w-[320px]"
                aria-label="Select analysis job"
              >
                <option value="" disabled>{jobOptions.length ? 'Select analysis job' : 'No jobs available'}</option>
                {jobOptions.map((item) => (
                  <option key={item.job_id} value={item.job_id}>
                    {item.job_id} — {item.status} — {item.source?.filename || item.source?.source_id || 'source'}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => refreshJob()}
                className="px-3 py-2 rounded-lg border border-border text-text-secondary hover:text-text-primary hover:border-cyan/40 text-xs flex items-center gap-2"
                title="Refresh selected job"
              >
                <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
                Sync
              </button>
            </div>
          </div>
          <div className="mt-2 text-[11px] text-text-muted font-mono flex flex-wrap gap-x-4 gap-y-1">
            <span>AI-Sentinel v1.5.0</span>
            <span>Selected source: {job?.source?.filename || job?.source?.source_id || 'none'}</span>
            <span>Last sync: {formatDateTime(lastSyncedAt) || 'pending'}</span>
          </div>
        </header>

        <main className="flex-1 overflow-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
