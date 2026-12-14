import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ArrowLeft, AlertTriangle, Brain, FileText } from 'lucide-react';
import { incidentsAPI, ragAPI } from '../services/api';

export default function IncidentDetail() {
  const { id } = useParams();
  const [incident, setIncident] = useState(null);
  const [explanation, setExplanation] = useState(null);
  const [explaining, setExplaining] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    incidentsAPI.get(id).then(res => {
      setIncident(res.data);
      setLoading(false);
    }).catch(() => setLoading(false));
  }, [id]);

  const handleExplain = async () => {
    setExplaining(true);
    try {
      // Try to use RAG to explain incident
      const res = await ragAPI.ask({
        query: `Explain this safety incident: ${incident.incident_id}, category: ${incident.category}, severity: ${incident.severity}`,
        top_k_incidents: 3,
        top_k_docs: 2
      });
      setExplanation(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setExplaining(false);
    }
  };

  if (loading) return <div className="p-6 text-text-muted">Loading...</div>;
  if (!incident) return <div className="p-6 text-critical">Incident not found</div>;

  return (
    <div className="p-6 space-y-6">
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="flex items-center gap-4"
      >
        <Link to="/app/incidents" className="text-text-muted hover:text-text-primary">
          <ArrowLeft className="w-5 h-5" />
        </Link>
        <div>
          <h1 className="text-3xl font-bold mb-1">Incident Investigation</h1>
          <p className="text-text-secondary font-mono">{incident.incident_id}</p>
        </div>
      </motion.div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
          className="lg:col-span-2 space-y-6"
        >
          <div className="panel-border rounded-lg p-6">
            <h2 className="text-xl font-semibold mb-4 flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-warning" />
              Incident Summary
            </h2>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <div className="text-sm text-text-muted mb-1">Category</div>
                <div className="text-text-primary">{incident.category}</div>
              </div>
              <div>
                <div className="text-sm text-text-muted mb-1">Severity</div>
                <span className={`px-2 py-1 rounded text-xs ${
                  incident.severity === 'HIGH' || incident.severity === 'CRITICAL' 
                    ? 'bg-critical/10 text-critical border border-critical/30'
                    : incident.severity === 'MEDIUM'
                    ? 'bg-warning/10 text-warning border border-warning/30'
                    : 'bg-safe/10 text-safe border border-safe/30'
                }`}>
                  {incident.severity}
                </span>
              </div>
              <div>
                <div className="text-sm text-text-muted mb-1">Status</div>
                <div className="text-text-primary">{incident.status}</div>
              </div>
              <div>
                <div className="text-sm text-text-muted mb-1">Timestamp</div>
                <div className="text-text-primary font-mono text-sm">{incident.timestamp || '-'}</div>
              </div>
            </div>
          </div>

          <div className="panel-border rounded-lg p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-xl font-semibold flex items-center gap-2">
                <Brain className="w-5 h-5 text-cyan" />
                AI Incident Explanation
              </h2>
              <button
                onClick={handleExplain}
                disabled={explaining}
                className="px-4 py-2 bg-deep-cyan text-cyan rounded-lg border border-cyan/30 hover:bg-cyan/10 transition-colors disabled:opacity-50"
              >
                {explaining ? 'Generating...' : 'Explain with AI'}
              </button>
            </div>
            {explanation ? (
              <div className="space-y-4">
                <p className="text-text-primary leading-relaxed">{explanation.answer}</p>
                {explanation.citations && explanation.citations.length > 0 && (
                  <div>
                    <div className="text-sm text-text-muted mb-2">Sources</div>
                    <div className="space-y-1">
                      {explanation.citations.map((cite, i) => (
                        <div key={i} className="text-xs text-cyan">• {cite.source_id || cite}</div>
                      ))}
                    </div>
                  </div>
                )}
                <div className="text-xs text-text-muted italic">
                  AI-generated interpretation • Distinguish from authoritative safety data
                </div>
              </div>
            ) : (
              <div className="text-text-muted text-center py-8">
                Click "Explain with AI" to generate an analysis based on RAG
              </div>
            )}
          </div>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.2 }}
          className="space-y-6"
        >
          <div className="panel-border rounded-lg p-6">
            <h2 className="text-lg font-semibold mb-4">Evidence & Data</h2>
            <div className="text-sm text-text-muted text-center py-6">
              Evidence data will appear here when available
            </div>
          </div>
        </motion.div>
      </div>
    </div>
  );
}
