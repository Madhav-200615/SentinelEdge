import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { CheckCircle, XCircle, Shield, User, Server, Info } from 'lucide-react';
import { authAPI, healthAPI, ragAPI } from '../services/api';
import SelectedJobNotice from '../components/SelectedJobNotice';
import { useVideoJob } from '../state/VideoJobContext';
import { formatDateTime, formatError } from '../lib/formatError';

function StatusRow({ label, ok, detail }) {
  return (
    <div className="p-4 bg-secondary rounded-lg border border-border">
      <div className="flex items-center justify-between mb-2">
        <span className="text-text-secondary text-sm">{label}</span>
        {ok ? <CheckCircle className="w-5 h-5 text-safe" /> : <XCircle className="w-5 h-5 text-critical" />}
      </div>
      <div className="text-xs font-mono text-text-muted break-all">{detail}</div>
    </div>
  );
}

export default function Settings() {
  const { job, result, lastSyncedAt } = useVideoJob();
  const [user, setUser] = useState(null);
  const [userError, setUserError] = useState('');
  const [health, setHealth] = useState(null);
  const [ragStatus, setRagStatus] = useState(null);
  const [ragError, setRagError] = useState('');

  useEffect(() => {
    authAPI.me().then((r) => setUser(r.data)).catch((e) => setUserError(formatError(e, 'Could not load account.')));
    healthAPI.health().then((r) => setHealth(r.data)).catch(() => setHealth({ status: 'error' }));
    ragAPI.getStatus().then((r) => setRagStatus(r.data)).catch((e) => { setRagStatus(null); setRagError(formatError(e, 'Could not load RAG status.')); });
  }, []);

  return (
    <div className="p-6 space-y-6">
      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
        <h1 className="text-3xl font-bold mb-2">Settings</h1>
        <p className="text-text-secondary">Real account, connection, and application status. Only supported/safe settings are shown.</p>
      </motion.div>

      <SelectedJobNotice title="Selected analysis context" />

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="panel-border rounded-lg p-6 space-y-4">
          <div className="flex items-center gap-2 text-lg font-semibold"><User className="w-5 h-5 text-cyan" />Supervisor Account</div>
          {userError && <div className="text-sm text-critical">{userError}</div>}
          {user ? (
            <div className="space-y-2 text-sm">
              <div className="flex justify-between border-b border-border py-2"><span className="text-text-muted">Username</span><span className="font-mono">{user.username}</span></div>
              <div className="flex justify-between border-b border-border py-2"><span className="text-text-muted">Role</span><span className="font-mono">{user.role}</span></div>
              <div className="flex justify-between border-b border-border py-2"><span className="text-text-muted">Auth disabled</span><span className="font-mono">{String(user.auth_disabled)}</span></div>
              <div className="flex justify-between py-2"><span className="text-text-muted">Session expires</span><span className="font-mono text-xs">{user.expires_at ? new Date(user.expires_at * 1000).toLocaleString() : '—'}</span></div>
            </div>
          ) : <div className="text-sm text-text-muted">Loading account...</div>}
          <div className="text-xs text-text-muted border border-border rounded p-3">Account management/password APIs are not exposed here unless backend supports them. No secrets are displayed.</div>
        </motion.div>

        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="panel-border rounded-lg p-6 space-y-4">
          <div className="flex items-center gap-2 text-lg font-semibold"><Server className="w-5 h-5 text-cyan" />System Connection</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <StatusRow label="Backend API" ok={health?.status === 'ok'} detail={health?.status || 'checking...'} />
            <StatusRow label="RAG Gateway" ok={Boolean(ragStatus?.router_mounted || ragStatus)} detail={ragStatus?.retrieval_mode || ragError || 'unknown'} />
          </div>
          <div className="text-xs text-text-muted space-y-1 font-mono bg-secondary/40 border border-border rounded p-3">
            <div>API Base: {import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'}</div>
            <div>RAG LLM available: {String(ragStatus?.llm_available ?? 'unknown')}</div>
            <div>RAG retrieval-only fallback: {String(ragStatus?.retrieval_only_fallback ?? 'unknown')}</div>
            <div>Incidents indexed: {String(ragStatus?.incidents_indexed ?? 'unknown')}</div>
            <div>Docs indexed: {String(ragStatus?.documents_indexed ?? 'unknown')}</div>
          </div>
          {ragStatus?.notice && <div className="text-xs text-warning">{ragStatus.notice}</div>}
        </motion.div>

        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="panel-border rounded-lg p-6 space-y-4">
          <div className="flex items-center gap-2 text-lg font-semibold"><Shield className="w-5 h-5 text-cyan" />Selected Analysis Context</div>
          {job ? (
            <div className="text-xs text-text-secondary font-mono space-y-1 bg-secondary/40 border border-border rounded p-3">
              <div>job_id: {job.job_id}</div>
              <div>status: {job.status}</div>
              <div>result_available: {String(job.result_available)}</div>
              <div>result_loaded: {String(Boolean(result))}</div>
              <div>source: {job.source?.filename || job.source?.source_id || 'unknown'}</div>
              <div>last_synced: {formatDateTime(lastSyncedAt) || '—'}</div>
            </div>
          ) : <div className="text-sm text-text-muted">No selected job.</div>}
        </motion.div>

        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="panel-border rounded-lg p-6 space-y-4">
          <div className="flex items-center gap-2 text-lg font-semibold"><Info className="w-5 h-5 text-cyan" />Application Info</div>
          <div className="text-sm text-text-secondary space-y-2">
            <div className="flex justify-between border-b border-border py-2"><span className="text-text-muted">Frontend</span><span>AI Sentinel Dashboard</span></div>
            <div className="flex justify-between border-b border-border py-2"><span className="text-text-muted">Build</span><span className="font-mono">Vite + React</span></div>
            <div className="flex justify-between py-2"><span className="text-text-muted">Environment</span><span className="font-mono">{import.meta.env.MODE}</span></div>
          </div>
          <div className="text-xs text-text-muted border border-border rounded p-3">Destructive/account-management/system-config actions are intentionally not exposed without verified backend support.</div>
        </motion.div>
      </div>
    </div>
  );
}
