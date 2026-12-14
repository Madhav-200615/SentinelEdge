import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { Bot, Download, FileText, MessageSquare, RefreshCw, Send, Trash2, User, AlertTriangle } from 'lucide-react';
import { ragAPI, reportsAPI, videoAPI } from '../services/api';
import { useVideoJob } from '../state/VideoJobContext';
import SelectedJobNotice from '../components/SelectedJobNotice';
import { formatDateTime, formatError } from '../lib/formatError';

const TABS = [
  { id: 'assistant', label: 'AI Safety Assistant', icon: MessageSquare },
  { id: 'worker', label: 'Worker Reports', icon: User },
  { id: 'analysis', label: 'Analysis Reports', icon: FileText },
  { id: 'history', label: 'Report History', icon: Download },
];

function TabButton({ active, icon: Icon, label, onClick }) {
  return (
    <button onClick={onClick} className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors flex items-center gap-2 ${active ? 'border-cyan text-cyan' : 'border-transparent text-text-muted hover:text-text-primary'}`}>
      <Icon className="w-4 h-4" />{label}
    </button>
  );
}

function Badge({ children, tone = 'muted' }) {
  const tones = { muted: 'bg-secondary text-text-secondary border-border', safe: 'bg-safe/10 text-safe border-safe/30', warning: 'bg-warning/10 text-warning border-warning/30', critical: 'bg-critical/10 text-critical border-critical/30', info: 'bg-info/10 text-info border-info/30' };
  return <span className={`px-2 py-0.5 rounded text-[11px] border ${tones[tone] || tones.muted}`}>{children}</span>;
}

function workerTone(level) {
  const v = String(level || '').toUpperCase();
  if (v === 'CRITICAL' || v === 'HIGH') return 'critical';
  if (v === 'MEDIUM') return 'warning';
  if (v === 'LOW') return 'safe';
  return 'muted';
}

export default function AIReports({ initialTab = 'assistant' }) {
  const [tab, setTab] = useState(initialTab);
  useEffect(() => { setTab(initialTab); }, [initialTab]);
  return (
    <div className="p-6 space-y-6">
      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
        <h1 className="text-3xl font-bold mb-2">AI Assistant & Reports</h1>
        <p className="text-text-secondary">RAG safety assistant and backend-generated reports. Responses and reports use real API data only.</p>
      </motion.div>
      <div className="flex gap-2 border-b border-border overflow-x-auto">
        {TABS.map((t) => <TabButton key={t.id} active={tab === t.id} icon={t.icon} label={t.label} onClick={() => setTab(t.id)} />)}
      </div>
      {tab === 'assistant' && <AssistantTab />}
      {tab === 'worker' && <WorkerReportsTab />}
      {tab === 'analysis' && <AnalysisReportsTab />}
      {tab === 'history' && <ReportHistoryTab />}
    </div>
  );
}

function AssistantTab() {
  const { job, result } = useVideoJob();
  const [messages, setMessages] = useState([{ role: 'assistant', content: 'I am the AI Safety Assistant. I use the real RAG backend. If LLM generation is unavailable, I will return grounded retrieval-only responses.', citations: [], notice: null }]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [includeContext, setIncludeContext] = useState(true);

  const buildQuery = (q) => {
    if (!includeContext || !job) return q;
    const parts = [`Selected analysis job ${job.job_id} (status: ${job.status}).`];
    if (result?.summary) {
      const s = result.summary;
      parts.push(`Summary: frames_processed=${s.frames_processed ?? 'n/a'}, unique_tracks=${s.unique_tracks ?? 'n/a'}, hazard_zone_events=${s.hazard_zone_events ?? 'n/a'}, max_risk_level=${s.max_risk_level ?? 'n/a'}.`);
      if (Array.isArray(s.workers)) parts.push(`Tracked workers: ${s.workers.map((w) => `track ${w.track_id} max ${w.max_risk_level} missing ${Object.entries(w.ppe_missing_counts || {}).filter(([,v]) => v > 0).map(([k]) => k).join('|') || 'none'}`).join('; ')}`);
    }
    parts.push(`Supervisor question: ${q}`);
    return parts.join(' ');
  };

  const handleSend = async (e) => {
    e.preventDefault();
    const query = input.trim();
    if (!query || loading) return;
    setMessages((prev) => [...prev, { role: 'user', content: query }]);
    setInput(''); setLoading(true); setError('');
    try {
      const res = await ragAPI.ask({ query: buildQuery(query), top_k_incidents: 5, top_k_docs: 3 });
      const d = res.data;
      setMessages((prev) => [...prev, { role: 'assistant', content: d.answer || 'No answer returned.', citations: d.citations || [], notice: d.notice, retrieval_mode: d.retrieval_mode, llm_used: d.llm_used, intent: d.intent }]);
    } catch (err) {
      const msg = formatError(err, 'Could not get a response from the RAG backend.');
      setError(msg);
      setMessages((prev) => [...prev, { role: 'assistant', content: `Error: ${msg}`, citations: [] }]);
    } finally { setLoading(false); }
  };

  const prompts = ['What safety observations were recorded in this analysis?', 'Which tracked workers had missing PPE detections?', 'What intrusion events were recorded?', 'Summarize safety concerns from this analysis.'];

  return (
    <div className="space-y-4">
      <SelectedJobNotice title="Selected analysis context" />
      {result && <div className="mb-4 text-xs text-text-muted">Hazard zones: {(result?.hazard_zones?.zones||result?.hazard_zones?.by_zone||[]).filter(z=>z.enabled!==false).length>0 ? `Active (${(result?.hazard_zones?.zones||result?.hazard_zones?.by_zone||[]).filter(z=>z.enabled!==false).length} applicable)` : 'Inactive - no enabled applicable zones'} · Intrusion events: {result?.summary?.hazard_zone_events ?? result?.intrusions?.total_events ?? 0}</div>}
      <div className="panel-border rounded-lg p-4 space-y-3">
        <label className="flex items-center gap-2 text-sm text-text-secondary"><input type="checkbox" checked={includeContext} onChange={(e) => setIncludeContext(e.target.checked)} />Include selected analysis summary in question context (sent as text to RAG ask; only supported fields).</label>
        <div className="flex flex-wrap gap-2">{prompts.map((p) => <button key={p} type="button" onClick={() => setInput(p)} className="text-xs px-2 py-1 rounded border border-border text-text-secondary hover:text-text-primary">{p}</button>)}</div>
      </div>
      {error && <div className="p-3 rounded-lg border border-critical/30 bg-critical/10 text-critical text-sm flex items-center gap-2"><AlertTriangle className="w-4 h-4" />{error}</div>}
      <div className="panel-border rounded-lg p-4 h-[50vh] overflow-auto space-y-4">
        {messages.map((msg, i) => (
          <div key={i} className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : ''}`}>
            {msg.role === 'assistant' && <div className="w-8 h-8 rounded bg-cyan/20 flex items-center justify-center flex-shrink-0"><Bot className="w-5 h-5 text-cyan" /></div>}
            <div className={`max-w-[85%] p-3 rounded-lg ${msg.role === 'user' ? 'bg-cyan text-obsidian' : 'bg-secondary text-text-primary'}`}>
              <div className="whitespace-pre-wrap text-sm">{msg.content}</div>
              {msg.citations?.length > 0 && (
                <details className="mt-2 text-[11px] text-text-muted"><summary className="cursor-pointer">Citations ({msg.citations.length}) • retrieval: {msg.retrieval_mode || 'n/a'} • LLM: {msg.llm_used ? 'yes' : 'no'}</summary>
                  <div className="mt-2 space-y-1">{msg.citations.map((c, idx) => <div key={idx} className="border border-border rounded p-2"><div className="font-mono text-cyan">{c.source_id}</div><div>{c.title}</div><div className="text-text-muted">{c.snippet}</div></div>)}</div>
                </details>
              )}
              {msg.notice && <div className="mt-1 text-[11px] text-warning">{msg.notice}</div>}
            </div>
            {msg.role === 'user' && <div className="w-8 h-8 rounded bg-secondary flex items-center justify-center flex-shrink-0"><User className="w-5 h-5 text-text-secondary" /></div>}
          </div>
        ))}
        {loading && <div className="text-sm text-text-muted">Querying RAG backend...</div>}
      </div>
      <form onSubmit={handleSend} className="flex gap-2">
        <input type="text" value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ask a safety question..." className="flex-1 px-4 py-3 bg-secondary border border-border rounded-lg focus:outline-none focus:border-cyan text-text-primary" />
        <button type="submit" disabled={loading} className="px-6 py-3 bg-gradient-to-r from-cyan to-deep-cyan text-obsidian font-semibold rounded-lg hover:opacity-90 disabled:opacity-60"><Send className="w-5 h-5" /></button>
      </form>
    </div>
  );
}

function WorkerReportsTab() {
  const { job, result } = useVideoJob();
  const [selectedTrack, setSelectedTrack] = useState('');
  const [format, setFormat] = useState('json');
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [created, setCreated] = useState(null);
  const workers = useMemo(() => (result?.summary?.workers || []).map((w, i) => ({ ...w, label: `Worker ${i + 1}` })), [result]);

  useEffect(() => { setSelectedTrack(workers[0] ? String(workers[0].track_id) : ''); setCreated(null); }, [job?.job_id, workers.length]);

  const selected = workers.find((w) => String(w.track_id) === String(selectedTrack));
  const intrusions = (result?.intrusions?.events || result?.intrusions || []);
  const workerIntrusions = Array.isArray(intrusions) ? intrusions.filter((e) => String(e.track_id) === String(selectedTrack)) : [];

  const generate = async () => {
    setError(''); setNotice(''); setCreated(null);
    if (!job || job.status !== 'completed' || !result) return setError('Select a completed analysis with available result data.');
    if (!selected) return setError('Select a tracked worker from this analysis.');
    setCreating(true);
    try {
      const res = await reportsAPI.create({
        title: `Worker Report - ${selected.label} (Track ${selected.track_id}) - ${job.job_id}`,
        format,
        worker_id: selected.track_id,
        video_job_id: job.job_id,
      });
      setCreated(res.data);
      setNotice(`Worker report created: ${res.data.report_id}.`);
    } catch (e) { setError(formatError(e, 'Could not generate worker report.')); }
    finally { setCreating(false); }
  };

  return (
    <div className="space-y-4">
      <SelectedJobNotice title="Selected analysis context" />
      {error && <div className="p-3 rounded-lg border border-critical/30 bg-critical/10 text-critical text-sm">{error}</div>}
      {notice && <div className="p-3 rounded-lg border border-safe/30 bg-safe/10 text-safe text-sm">{notice}</div>}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <div className="panel-border rounded-lg p-5 space-y-4">
          <h2 className="font-semibold">Generate Worker Report</h2>
          <p className="text-xs text-text-muted">Uses actual tracking IDs from selected job. Report generation calls backend `/api/reports` with `worker_id` and `video_job_id`.</p>
          <label className="block text-sm text-text-secondary">Worker
            <select value={selectedTrack} onChange={(e) => setSelectedTrack(e.target.value)} className="mt-1 w-full bg-secondary border border-border rounded-lg px-3 py-2 text-sm">
              {workers.length === 0 && <option value="">No tracked workers in selected result</option>}
              {workers.map((w) => <option key={w.track_id} value={w.track_id}>{w.label} (track {w.track_id})</option>)}
            </select>
          </label>
          <label className="block text-sm text-text-secondary">Format
            <select value={format} onChange={(e) => setFormat(e.target.value)} className="mt-1 w-full bg-secondary border border-border rounded-lg px-3 py-2 text-sm">
              <option value="json">JSON</option><option value="csv">CSV</option><option value="pdf">PDF</option>
            </select>
          </label>
          <button onClick={generate} disabled={creating || !selected} className="px-4 py-2 rounded-lg bg-gradient-to-r from-cyan to-deep-cyan text-obsidian font-semibold text-sm disabled:opacity-50">{creating ? 'Generating...' : 'Generate Worker Report'}</button>
          {created && <div className="text-xs text-text-secondary">Created <span className="font-mono text-cyan">{created.report_id}</span> <a href={reportsAPI.download(created.report_id)} className="text-cyan hover:underline ml-2">Download</a></div>}
          <div className="text-[11px] text-text-muted border border-border rounded p-3">Observation language: PPE items listed as "detected/not detected" are model observations from available result data, not confirmed human compliance judgments.</div>
        </div>

        <div className="panel-border rounded-lg p-5 space-y-3">
          <h2 className="font-semibold">Worker Observation Preview</h2>
          {!selected ? <div className="text-sm text-text-muted">Select a completed analysis worker.</div> : (
            <>
              <div className="flex flex-wrap gap-2"><Badge tone={workerTone(selected.max_risk_level)}>{selected.max_risk_level || 'N/A'}</Badge><Badge>{selected.label}</Badge><Badge>Track {selected.track_id}</Badge></div>
              <div className="text-sm text-text-secondary">Job: <span className="font-mono text-cyan">{job?.job_id}</span></div>
              <div className="text-sm">Appearances: {selected.appearances ?? '—'} · Max score: {selected.max_risk_score ?? '—'} · Avg: {typeof selected.avg_risk_score === 'number' ? selected.avg_risk_score.toFixed(1) : '—'}</div>
              <div>
                <div className="text-xs font-medium text-text-muted mb-1">PPE observations (from selected job summary)</div>
                <div className="flex flex-wrap gap-2">{Object.entries(selected.ppe_missing_counts || {}).map(([k,v]) => <Badge key={k} tone={v > 0 ? 'warning' : 'safe'}>{k}: {v > 0 ? `not detected (${v})` : 'detected'}</Badge>)}</div>
              </div>
              <div className="text-xs text-text-muted">Frame references: worst frame {selected.worst_frame ?? '—'} {selected.evidence_file ? `· evidence ${selected.evidence_file}` : ''}</div>
              <div>
                <div className="text-xs font-medium text-text-muted mb-1">Hazard/intrusion observations by track_id</div>
                {workerIntrusions.length === 0 ? <div className="text-xs text-text-muted">No intrusion events associated with this track in the selected job result.</div> : workerIntrusions.slice(0,5).map((e,i)=><div key={i} className="text-xs border border-border rounded p-2 mb-1">Zone {e.zone_name||e.zone_id||'—'} · frames {e.start_frame ?? '—'}–{e.end_frame ?? '—'}</div>)}
              </div>
              {selected.evidence_file && job && <img src={videoAPI.getEvidenceUrl(job.job_id, selected.evidence_file)} alt="worker evidence" className="w-full max-h-56 object-contain bg-black rounded border border-border" />}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function AnalysisReportsTab() {
  const { job, result } = useVideoJob();
  const [format, setFormat] = useState('json');
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [created, setCreated] = useState(null);

  const canGenerate = job?.status === 'completed' && Boolean(job?.job_id);

  const generate = async () => {
    setError(''); setNotice(''); setCreated(null);
    if (!canGenerate) return setError('Select a completed analysis before generating an analysis report.');
    setCreating(true);
    try {
      const res = await reportsAPI.create({ title: `Analysis Report - ${job.job_id}`, format, video_job_id: job.job_id });
      setCreated(res.data);
      setNotice(`Analysis report created: ${res.data.report_id}.`);
    } catch (e) { setError(formatError(e, 'Could not generate analysis report.')); }
    finally { setCreating(false); }
  };

  return (
    <div className="space-y-4">
      <SelectedJobNotice title="Selected analysis context" />
      {error && <div className="p-3 rounded-lg border border-critical/30 bg-critical/10 text-critical text-sm">{error}</div>}
      {notice && <div className="p-3 rounded-lg border border-safe/30 bg-safe/10 text-safe text-sm">{notice}</div>}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <div className="panel-border rounded-lg p-5 space-y-4">
          <h2 className="font-semibold">Generate Analysis Report</h2>
          <p className="text-xs text-text-muted">Uses existing backend report API. JSON/CSV/PDF formats supported by backend. Video-linked report includes stored job result reference where available.</p>
          <label className="block text-sm text-text-secondary">Format
            <select value={format} onChange={(e) => setFormat(e.target.value)} className="mt-1 w-full bg-secondary border border-border rounded-lg px-3 py-2 text-sm">
              <option value="json">JSON</option><option value="csv">CSV</option><option value="pdf">PDF</option>
            </select>
          </label>
          <button onClick={generate} disabled={creating || !canGenerate} className="px-4 py-2 rounded-lg bg-gradient-to-r from-cyan to-deep-cyan text-obsidian font-semibold text-sm disabled:opacity-50">{creating ? 'Generating...' : 'Generate Analysis Report'}</button>
          {created && <div className="text-xs text-text-secondary">Created <span className="font-mono text-cyan">{created.report_id}</span> <a href={reportsAPI.download(created.report_id)} className="text-cyan hover:underline ml-2">Download</a></div>}
        </div>
        <div className="panel-border rounded-lg p-5 space-y-3">
          <h2 className="font-semibold">Analysis Summary Preview</h2>
          {!job ? <div className="text-sm text-text-muted">No selected analysis.</div> : (
            <>
              <div className="text-sm">Job <span className="font-mono text-cyan">{job.job_id}</span> · {job.status}</div>
              {result?.summary ? (
                <div className="grid grid-cols-2 gap-2 text-sm">
                  <div className="bg-secondary/40 border border-border rounded p-2">Frames <div className="font-mono">{result.summary.frames_processed ?? '—'}</div></div>
                  <div className="bg-secondary/40 border border-border rounded p-2">Tracks <div className="font-mono">{result.summary.unique_tracks ?? '—'}</div></div>
                  <div className="bg-secondary/40 border border-border rounded p-2">Hazard events <div className="font-mono">{result.summary.hazard_zone_events ?? '—'}</div></div>
                  <div className="bg-secondary/40 border border-border rounded p-2">Max risk <div className="font-mono">{result.summary.max_risk_level ?? '—'}</div></div>
                </div>
              ) : <div className="text-sm text-text-muted">No result summary available.</div>}
              <div className="text-xs text-text-muted">Backend report content is authoritative; this panel is a preview of selected context only.</div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function ReportHistoryTab() {
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busyId, setBusyId] = useState('');

  const load = useCallback(async () => {
    setLoading(true); setError('');
    try { const res = await reportsAPI.list({ limit: 100 }); setReports(res.data.reports || []); }
    catch (e) { setError(formatError(e, 'Could not load report history.')); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const remove = async (id) => {
    if (!window.confirm(`Delete report ${id}?`)) return;
    setBusyId(id); setError(''); setNotice('');
    try { await reportsAPI.delete(id); setNotice(`Deleted ${id}.`); await load(); }
    catch (e) { setError(formatError(e, 'Could not delete report.')); }
    finally { setBusyId(''); }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2"><button onClick={load} className="px-3 py-2 rounded-lg border border-border text-sm flex items-center gap-2"><RefreshCw className="w-4 h-4" />Refresh</button></div>
      {error && <div className="p-3 rounded-lg border border-critical/30 bg-critical/10 text-critical text-sm">{error}</div>}
      {notice && <div className="p-3 rounded-lg border border-safe/30 bg-safe/10 text-safe text-sm">{notice}</div>}
      <div className="panel-border rounded-lg overflow-hidden">
        <table className="w-full">
          <thead className="bg-secondary border-b border-border"><tr><th className="text-left p-3 text-xs font-medium text-text-secondary">Report</th><th className="text-left p-3 text-xs font-medium text-text-secondary">Format</th><th className="text-left p-3 text-xs font-medium text-text-secondary">Created</th><th className="text-left p-3 text-xs font-medium text-text-secondary">Actions</th></tr></thead>
          <tbody>
            {loading ? <tr><td colSpan="4" className="p-8 text-center text-text-muted">Loading...</td></tr>
            : reports.length === 0 ? <tr><td colSpan="4" className="p-8 text-center text-text-muted">No report history.</td></tr>
            : reports.map((r) => (
              <tr key={r.report_id} className="border-b border-border hover:bg-secondary/40">
                <td className="p-3"><div className="font-medium text-sm">{r.title || r.report_id}</div><div className="text-[11px] text-text-muted font-mono">{r.report_id}{r.video_job_id ? ` • job ${r.video_job_id}` : ''}{r.filters?.worker_id != null ? ` • worker ${r.filters.worker_id}` : ''}</div></td>
                <td className="p-3 text-xs uppercase text-text-secondary">{r.format}</td>
                <td className="p-3 text-xs text-text-muted">{formatDateTime(r.created_at) || r.created_at || '—'}</td>
                <td className="p-3"><div className="flex items-center gap-3"><a href={reportsAPI.download(r.report_id)} className="text-cyan hover:underline text-sm flex items-center gap-1"><Download className="w-4 h-4" />Download</a><button disabled={busyId===r.report_id} onClick={() => remove(r.report_id)} className="text-critical text-sm flex items-center gap-1 disabled:opacity-50"><Trash2 className="w-4 h-4" />Delete</button></div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
