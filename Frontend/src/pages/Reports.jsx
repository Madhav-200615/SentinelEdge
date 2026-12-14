import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Download, FileText, Plus, RefreshCw } from 'lucide-react';
import { reportsAPI } from '../services/api';
import { useVideoJob } from '../state/VideoJobContext';
import SelectedJobNotice from '../components/SelectedJobNotice';
import { formatError } from '../lib/formatError';

export default function Reports() {
  const { job } = useVideoJob();
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const res = await reportsAPI.list({ limit: 50 });
      setReports(res.data.reports || []);
      setError('');
    } catch (e) {
      setError(formatError(e, 'Could not load reports.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const generate = async () => {
    setCreating(true);
    setError('');
    try {
      await reportsAPI.create({
        title: job ? `Analysis Report - ${job.job_id}` : 'AI-SENTINEL Safety & Risk Assessment Report',
        format: 'json',
        video_job_id: job?.job_id || undefined,
      });
      await load();
    } catch (e) {
      setError(formatError(e, 'Could not generate report.'));
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="p-6 space-y-6">
      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="flex items-center justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-3xl font-bold mb-2">Reports</h1>
          <p className="text-text-secondary">Generate and download real backend reports. Selected job is attached when available.</p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={load} className="px-3 py-2 rounded-lg border border-border text-text-secondary hover:text-text-primary text-sm flex items-center gap-2"><RefreshCw className="w-4 h-4" />Refresh</button>
          <button onClick={generate} disabled={creating} className="flex items-center gap-2 px-4 py-2 bg-gradient-to-r from-cyan to-deep-cyan text-obsidian font-semibold rounded-lg disabled:opacity-60">
            <Plus className="w-4 h-4" /> {creating ? 'Generating...' : 'Generate Report'}
          </button>
        </div>
      </motion.div>

      <SelectedJobNotice title="Report scope / selected analysis" />

      {error && <div className="p-3 rounded-lg border border-critical/30 bg-critical/10 text-critical text-sm">{error}</div>}

      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="panel-border rounded-lg overflow-hidden">
        <table className="w-full">
          <thead className="bg-secondary border-b border-border">
            <tr>
              <th className="text-left p-4 text-sm font-medium text-text-secondary">Report</th>
              <th className="text-left p-4 text-sm font-medium text-text-secondary">Format</th>
              <th className="text-left p-4 text-sm font-medium text-text-secondary">Created</th>
              <th className="text-left p-4 text-sm font-medium text-text-secondary">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan="4" className="text-center py-8 text-text-muted">Loading...</td></tr>
            ) : reports.length === 0 ? (
              <tr><td colSpan="4" className="text-center py-8 text-text-muted">No reports yet. Generate a report from real backend data.</td></tr>
            ) : reports.map((report) => (
              <tr key={report.report_id} className="border-b border-border hover:bg-secondary/50">
                <td className="p-4">
                  <div className="flex items-center gap-3">
                    <FileText className="w-5 h-5 text-cyan" />
                    <div>
                      <div className="font-medium">{report.title || report.report_id}</div>
                      <div className="text-xs text-text-muted font-mono">{report.report_id}{report.video_job_id ? ` • job ${report.video_job_id}` : ''}</div>
                    </div>
                  </div>
                </td>
                <td className="p-4 text-sm text-text-secondary uppercase">{report.format}</td>
                <td className="p-4 text-sm text-text-muted">{report.created_at || '-'}</td>
                <td className="p-4">
                  <a href={reportsAPI.download(report.report_id)} className="flex items-center gap-2 text-cyan hover:underline text-sm">
                    <Download className="w-4 h-4" /> Download
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </motion.div>
    </div>
  );
}
