import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { Send, Bot, User, AlertTriangle } from 'lucide-react';
import { ragAPI } from '../services/api';
import SelectedJobNotice from '../components/SelectedJobNotice';
import { useVideoJob } from '../state/VideoJobContext';
import { formatError } from '../lib/formatError';

export default function AIAssistant() {
  const { job } = useVideoJob();
  const [messages, setMessages] = useState([
    { role: 'assistant', content: 'Hello! I\'m the AI Safety Assistant. I can answer questions using the real RAG backend. Select an analysis job for shared context across the dashboard.' }
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSend = async (e) => {
    e.preventDefault();
    const query = input.trim();
    if (!query || loading) return;
    const userMsg = { role: 'user', content: query };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setLoading(true);
    setError('');
    try {
      const scopedQuery = job ? `Selected analysis job ${job.job_id} (${job.status}). ${query}` : query;
      const res = await ragAPI.ask({ query: scopedQuery });
      const data = res.data;
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: data.answer || 'No answer returned.',
        citations: data.citations || [],
        notice: data.notice,
        retrieval_mode: data.retrieval_mode,
        llm_used: data.llm_used,
      }]);
    } catch (err) {
      const msg = formatError(err, 'Could not get a response from the RAG backend.');
      setError(msg);
      setMessages(prev => [...prev, { role: 'assistant', content: `Error: ${msg}` }]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="p-6 h-[calc(100vh-4rem)] flex flex-col">
      <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="mb-4">
        <h1 className="text-3xl font-bold mb-2">AI Safety Assistant</h1>
        <p className="text-text-secondary">Ask questions about safety incidents, PPE compliance, and risk assessments</p>
      </motion.div>

      <div className="mb-4"><SelectedJobNotice title="Shared selected analysis" /></div>
      {error && <div className="mb-4 p-3 rounded-lg border border-critical/30 bg-critical/10 text-critical text-sm flex items-center gap-2"><AlertTriangle className="w-4 h-4" />{error}</div>}

      <div className="flex-1 panel-border rounded-lg p-4 overflow-auto mb-4 space-y-4">
        {messages.map((msg, i) => (
          <div key={i} className={`flex gap-3 ${msg.role === 'user' ? 'justify-end' : ''}`}>
            {msg.role === 'assistant' && <div className="w-8 h-8 rounded bg-cyan/20 flex items-center justify-center flex-shrink-0"><Bot className="w-5 h-5 text-cyan" /></div>}
            <div className={`max-w-[80%] p-3 rounded-lg ${msg.role === 'user' ? 'bg-cyan text-obsidian' : 'bg-secondary text-text-primary'}`}>
              <div className="whitespace-pre-wrap text-sm">{msg.content}</div>
              {msg.citations?.length ? <div className="mt-2 text-[11px] text-text-muted">Citations: {msg.citations.length} • Retrieval: {msg.retrieval_mode || 'n/a'} • LLM: {msg.llm_used ? 'yes' : 'no'}</div> : null}
              {msg.notice ? <div className="mt-1 text-[11px] text-warning">{msg.notice}</div> : null}
            </div>
            {msg.role === 'user' && <div className="w-8 h-8 rounded bg-secondary flex items-center justify-center flex-shrink-0"><User className="w-5 h-5 text-text-secondary" /></div>}
          </div>
        ))}
        {loading && <div className="text-sm text-text-muted">Querying RAG backend...</div>}
      </div>

      <form onSubmit={handleSend} className="flex gap-2">
        <input type="text" value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ask about safety incidents..." className="flex-1 px-4 py-3 bg-secondary border border-border rounded-lg focus:outline-none focus:border-cyan text-text-primary" />
        <button type="submit" disabled={loading} className="px-6 py-3 bg-gradient-to-r from-cyan to-deep-cyan text-obsidian font-semibold rounded-lg hover:opacity-90 disabled:opacity-60">
          <Send className="w-5 h-5" />
        </button>
      </form>
    </div>
  );
}
