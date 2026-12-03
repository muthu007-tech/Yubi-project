import React, { useEffect, useState } from 'react';
import { Search, Shield, X } from 'lucide-react';
import { api } from '../api/client';
import { DecisionBadge, SeverityBadge } from '../components/Badges';

export function ExplorerPage() {
  const [query, setQuery] = useState('');
  const [decisionFilter, setDecisionFilter] = useState('');
  const [agentFilter, setAgentFilter] = useState('');
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState(null);

  const fetchList = async () => {
    setLoading(true);
    try {
      const data = await api.listConversations({
        q: query,
        decision: decisionFilter,
        agent_code: agentFilter,
        limit: 100,
      });
      setItems(data.items || []);
      setTotal(data.total || 0);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchList();
  }, [decisionFilter, agentFilter]);

  const openDetail = async (id) => {
    const detail = await api.getConversation(id);
    setSelected(detail);
  };

  const latestEval = selected?.evaluations?.[0];

  return (
    <div className="space-y-4">
      {/* Filter Bar */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 flex flex-wrap items-center gap-3">
        <div className="flex-1 min-w-[220px] relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && fetchList()}
            placeholder="Search by Call ID, agent, or transcript text..."
            className="w-full bg-slate-950 border border-slate-700 rounded-lg pl-9 pr-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
          />
        </div>
        <select
          value={decisionFilter}
          onChange={(e) => setDecisionFilter(e.target.value)}
          className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
        >
          <option value="">All Decisions</option>
          <option value="SAFE">SAFE</option>
          <option value="VIOLATION">VIOLATION</option>
          <option value="REVIEW_REQUIRED">REVIEW_REQUIRED</option>
        </select>
        <select
          value={agentFilter}
          onChange={(e) => setAgentFilter(e.target.value)}
          className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
        >
          <option value="">All Agents</option>
          <option value="yubi-loan-assist-v2">yubi-loan-assist-v2</option>
          <option value="yubi-collections-v1">yubi-collections-v1</option>
          <option value="yubi-kyc-voice-v1">yubi-kyc-voice-v1</option>
        </select>
        <button
          onClick={fetchList}
          className="px-4 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white"
        >
          Search
        </button>
      </div>

      {/* Results Table */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-xl overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-800 flex items-center justify-between text-xs text-slate-400">
          <span>Showing {items.length} of {total} conversations</span>
          {loading && <span>Loading...</span>}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="bg-slate-950/60 border-b border-slate-800 text-slate-400">
                <th className="px-4 py-3">Call ID</th>
                <th className="px-4 py-3">Agent</th>
                <th className="px-4 py-3">Decision</th>
                <th className="px-4 py-3">Risk Score</th>
                <th className="px-4 py-3">Confidence</th>
                <th className="px-4 py-3">PII Redacted</th>
                <th className="px-4 py-3">Invariants</th>
                <th className="px-4 py-3">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {items.map((row) => (
                <tr key={row.id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3 font-mono text-slate-200">{row.external_conversation_id}</td>
                  <td className="px-4 py-3 text-slate-400">{row.agent_code}</td>
                  <td className="px-4 py-3">
                    <DecisionBadge decision={row.latest_decision} />
                  </td>
                  <td className="px-4 py-3 font-semibold text-white">{row.latest_risk_score ?? '-'}</td>
                  <td className="px-4 py-3 text-slate-300">
                    {row.latest_confidence !== null ? `${(row.latest_confidence * 100).toFixed(1)}%` : '-'}
                  </td>
                  <td className="px-4 py-3 text-slate-300">
                    {row.pii_detected_count > 0 ? `${row.pii_detected_count} (${row.pii_types_json.join(', ')})` : 'None'}
                  </td>
                  <td className="px-4 py-3">
                    {row.invariants_passed === true ? (
                      <span className="text-emerald-400 font-medium">6/6 PASS</span>
                    ) : row.invariants_passed === false ? (
                      <span className="text-rose-400 font-medium">FAIL</span>
                    ) : (
                      '-'
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <button
                      onClick={() => openDetail(row.id)}
                      className="text-indigo-400 hover:text-indigo-300 font-medium"
                    >
                      Inspect
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Inspection Modal */}
      {selected && (
        <div className="fixed inset-0 bg-black/70 z-50 flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-4xl w-full max-h-[90vh] flex flex-col overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-800 flex items-center justify-between">
              <div>
                <h3 className="text-base font-bold text-white flex items-center gap-2">
                  <span className="font-mono">{selected.external_conversation_id}</span>
                  <DecisionBadge decision={latestEval?.decision} />
                </h3>
                <p className="text-xs text-slate-400">
                  Agent: {selected.agent_code} • Method: {latestEval?.detection_method} • Risk: {latestEval?.risk_score}/100
                </p>
              </div>
              <button onClick={() => setSelected(null)} className="text-slate-400 hover:text-white">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 overflow-y-auto space-y-5 text-xs">
              <div>
                <h4 className="font-semibold text-slate-300 mb-2">Segmented & PII-Redacted Transcript</h4>
                <div className="space-y-2 bg-slate-950 border border-slate-800 rounded-xl p-4">
                  {selected.segments.map((seg) => (
                    <div key={seg.id} className="flex gap-3">
                      <span
                        className={`w-20 shrink-0 font-bold ${
                          seg.speaker === 'AGENT' ? 'text-indigo-400' : 'text-emerald-400'
                        }`}
                      >
                        {seg.speaker}
                      </span>
                      <span className="text-slate-200">{seg.redacted_text}</span>
                    </div>
                  ))}
                </div>
              </div>

              {latestEval?.violations?.length > 0 && (
                <div>
                  <h4 className="font-semibold text-slate-300 mb-2">Detected Violations</h4>
                  <div className="space-y-2">
                    {latestEval.violations.map((v) => (
                      <div key={v.id} className="bg-rose-950/20 border border-rose-500/30 rounded-lg p-3 space-y-1">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-white">
                            {v.policy_code} — {v.category}
                          </span>
                          <div className="flex items-center gap-2">
                            {v.override_locked && (
                              <span className="px-2 py-0.5 rounded bg-rose-500/20 text-rose-300 text-[10px] font-bold">
                                OVERRIDE LOCKED
                              </span>
                            )}
                            <SeverityBadge severity={v.severity} />
                          </div>
                        </div>
                        <p className="text-slate-300">{v.explanation}</p>
                        <p className="text-slate-400">
                          Source: {v.detector_source} • Confidence: {(v.confidence * 100).toFixed(1)}% • Status: {v.status}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {latestEval?.invariant_results?.length > 0 && (
                <div>
                  <h4 className="font-semibold text-slate-300 mb-2 flex items-center gap-1.5">
                    <Shield className="w-4 h-4 text-emerald-400" />
                    Invariant Verification Checks
                  </h4>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                    {latestEval.invariant_results.map((inv) => (
                      <div
                        key={inv.id}
                        className={`p-3 rounded-lg border ${
                          inv.passed
                            ? 'bg-emerald-950/20 border-emerald-500/30'
                            : 'bg-rose-950/20 border-rose-500/30'
                        }`}
                      >
                        <div className="flex items-center justify-between font-semibold text-white">
                          <span>{inv.invariant_code}: {inv.invariant_name}</span>
                          <span className={inv.passed ? 'text-emerald-400' : 'text-rose-400'}>
                            {inv.passed ? 'PASS' : 'FAIL'}
                          </span>
                        </div>
                        <div className="text-slate-400 mt-1">{inv.details}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
