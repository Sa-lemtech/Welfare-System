import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { MessageSquare, Check, Sparkles, AlertCircle, RefreshCw, Bookmark } from 'lucide-react';

export default function KikiTuning() {
  const [logs, setLogs] = useState([]);
  const [resolvedLogs, setResolvedLogs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [mappingStates, setMappingStates] = useState({}); // logId -> selectedIntent

  const intents = [
    { value: 'INTENT_LOAN_ELIGIBILITY', label: 'Check Loan Limit / Eligibility (e.g., loan limit, max loan)' },
    { value: 'INTENT_CHECK_SAVINGS', label: 'Check Savings Balance (e.g., savings, contributions)' },
    { value: 'INTENT_APPLY_LOAN', label: 'Apply for Loan (e.g., borrow, get cash)' },
    { value: 'INTENT_DEVICE_STATUS', label: 'Check Leased Handset Lock Status (e.g., device lock, lipa mdogo mdogo)' }
  ];

  const fetchLogs = async () => {
    setLoading(true);
    setError('');
    const token = localStorage.getItem('token');
    try {
      // Get unrecognized logs
      const response = await axios.get('/api/v1/chatbot/logs?is_unrecognized=true', {
        headers: { Authorization: `Bearer ${token}` }
      });
      setLogs(response.data);

      // Get resolved logs (is_unrecognized = false)
      const resolvedResponse = await axios.get('/api/v1/chatbot/logs?is_unrecognized=false', {
        headers: { Authorization: `Bearer ${token}` }
      });
      setResolvedLogs(resolvedResponse.data.slice(0, 10)); // Show latest 10
    } catch (err) {
      console.error(err);
      setError('Failed to fetch chatbot logs. Please check your credentials.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLogs();
  }, []);

  const handleMapIntent = async (logId) => {
    const intent = mappingStates[logId];
    if (!intent) {
      setError('Please select an intent to map.');
      return;
    }

    const token = localStorage.getItem('token');
    try {
      await axios.post(
        `/api/v1/chatbot/logs/${logId}/map`,
        { mapped_intent: intent },
        { headers: { Authorization: `Bearer ${token}` } }
      );
      setSuccessMsg('Intent successfully mapped!');
      setTimeout(() => setSuccessMsg(''), 3000);
      fetchLogs();
    } catch (err) {
      console.error(err);
      setError('Failed to map intent.');
    }
  };

  const handleIntentChange = (logId, val) => {
    setMappingStates(prev => ({ ...prev, [logId]: val }));
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex justify-between items-center bg-slate-900/40 p-6 rounded-2xl border border-slate-800 backdrop-blur-md">
        <div>
          <h2 className="text-xl font-bold flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-brand-400" />
            Kiki AI Tuning & Feedback Control
          </h2>
          <p className="text-sm text-slate-400 mt-1 max-w-2xl">
            Train WhatsApp Agent Kiki on colloquialisms, Sheng terms, or unregistered requests.
            Map unrecognized phrases to deterministic core system modules.
          </p>
        </div>
        <button 
          onClick={fetchLogs} 
          disabled={loading}
          className="flex items-center gap-2 px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 hover:text-white rounded-lg text-sm transition-all"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          Refresh Lists
        </button>
      </div>

      {error && (
        <div className="p-4 bg-red-500/10 border border-red-500/20 text-red-400 rounded-xl flex items-center gap-3 text-sm">
          <AlertCircle className="w-5 h-5" />
          <span>{error}</span>
        </div>
      )}

      {successMsg && (
        <div className="p-4 bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 rounded-xl flex items-center gap-3 text-sm">
          <Check className="w-5 h-5" />
          <span>{successMsg}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main Tuning Control - Unrecognized Logs */}
        <div className="lg:col-span-2 space-y-4">
          <div className="p-6 bg-slate-900/60 rounded-2xl border border-slate-800 shadow-xl">
            <h3 className="text-lg font-bold text-white mb-4 flex items-center gap-2">
              <MessageSquare className="w-5 h-5 text-amber-500" />
              Unrecognized Messages Queue ({logs.length})
            </h3>
            
            {logs.length === 0 ? (
              <div className="py-12 text-center text-slate-500 text-sm">
                No unrecognized messages in the queue. Kiki is running perfectly!
              </div>
            ) : (
              <div className="space-y-4 max-h-[600px] overflow-y-auto pr-2">
                {logs.map((log) => (
                  <div key={log.id} className="p-5 bg-slate-900 border border-slate-850 rounded-xl hover:border-slate-800 transition-all flex flex-col md:flex-row md:items-center justify-between gap-4">
                    <div className="space-y-2 flex-1">
                      <div className="flex items-center gap-3">
                        <span className="text-xs font-semibold px-2 py-0.5 rounded bg-amber-500/10 text-amber-400">
                          Unrecognized
                        </span>
                        <span className="text-xs text-slate-500">
                          {new Date(log.created_at).toLocaleString()}
                        </span>
                      </div>
                      <p className="text-sm font-medium text-slate-200 italic">
                        "{log.incoming_message}"
                      </p>
                      <div className="text-xs text-slate-500 flex flex-col gap-1">
                        <span>Confidence Score: {(log.confidence_score * 100).toFixed(1)}%</span>
                        <span>Raw Reply: {log.raw_llm_response}</span>
                      </div>
                    </div>

                    <div className="flex flex-col md:flex-row items-stretch md:items-center gap-3">
                      <select
                        onChange={(e) => handleIntentChange(log.id, e.target.value)}
                        value={mappingStates[log.id] || ''}
                        className="bg-slate-950 border border-slate-800 text-slate-300 text-sm rounded-lg focus:ring-brand-500 focus:border-brand-500 p-2.5 outline-none max-w-xs"
                      >
                        <option value="">-- Choose Target Intent --</option>
                        {intents.map(intent => (
                          <option key={intent.value} value={intent.value}>{intent.label}</option>
                        ))}
                      </select>
                      <button
                        onClick={() => handleMapIntent(log.id)}
                        className="px-4 py-2.5 bg-brand-500 hover:bg-brand-600 text-white rounded-lg text-sm font-semibold transition-all flex items-center justify-center gap-2"
                      >
                        <Bookmark className="w-4 h-4" />
                        Map
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Resolved Intent History Logs */}
        <div className="space-y-4">
          <div className="p-6 bg-slate-900/60 rounded-2xl border border-slate-800 shadow-xl">
            <h3 className="text-lg font-bold text-white mb-4 flex items-center gap-2">
              <Check className="w-5 h-5 text-emerald-500" />
              Recently Mapped Overrides
            </h3>
            
            {resolvedLogs.length === 0 ? (
              <div className="py-12 text-center text-slate-500 text-sm">
                No mapped override overrides found yet.
              </div>
            ) : (
              <div className="space-y-3 max-h-[600px] overflow-y-auto pr-2">
                {resolvedLogs.map((log) => (
                  <div key={log.id} className="p-4 bg-slate-900 border border-slate-850 rounded-xl hover:border-slate-800 transition-all space-y-2">
                    <div className="flex justify-between items-center">
                      <span className="text-xs font-semibold px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-400">
                        Resolved
                      </span>
                      <span className="text-xs text-slate-500">
                        {new Date(log.created_at).toLocaleDateString()}
                      </span>
                    </div>
                    <p className="text-sm font-semibold text-slate-300">
                      "{log.incoming_message}"
                    </p>
                    <div className="text-xs text-slate-400 pt-1 border-t border-slate-850">
                      Mapped to: <span className="font-mono text-brand-400">{log.mapped_intent}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
