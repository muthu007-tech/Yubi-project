import React, { useEffect, useState } from 'react';
import { CheckCircle, Flag, ShieldAlert, XCircle } from 'lucide-react';
import { api } from '../api/client';
import { DecisionBadge, SeverityBadge } from '../components/Badges';

export function ReviewCenterPage({ onReviewed }) {
  const [queue, setQueue] = useState([]);
  const [history, setHistory] = useState([]);
  const [includeResolved, setIncludeResolved] = useState(false);
  const [selectedItem, setSelectedItem] = useState(null);
  const [reviewerName, setReviewerName] = useState('Ananya Rao');
  const [comments, setComments] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [msg, setMsg] = useState(null);

  const loadData = async () => {
    const [q, h] = await Promise.all([
      api.getReviewQueue(includeResolved),
      api.getReviewHistory(),
    ]);
    setQueue(q.items || []);
    setHistory(h || []);
    if (q.items?.length && !selectedItem) {
      setSelectedItem(q.items[0]);
    }
  };

  useEffect(() => {
    loadData();
  }, [includeResolved]);

  const handleAction = async (action) => {
    if (!selectedItem || !comments.trim()) return;
    setSubmitting(true);
    setMsg(null);
    try {
      await api.submitReview(selectedItem.conversation_id, {
        reviewer_name: reviewerName,
        action,
        comments,
      });
      setMsg(`Submitted ${action} for ${selectedItem.external_conversation_id}`);
      setComments('');
      setSelectedItem(null);
      await loadData();
      onReviewed();
    } catch (err) {
      setMsg(`Error: ${err.message}`);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Queue List */}
        <div className="lg:col-span-5 bg-slate-900/80 border border-slate-800 rounded-xl overflow-hidden flex flex-col">
          <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">Flagged Queue ({queue.length})</h3>
            <label className="flex items-center gap-1.5 text-xs text-slate-400 cursor-pointer">
              <input
                type="checkbox"
                checked={includeResolved}
                onChange={(e) => setIncludeResolved(e.target.checked)}
                className="rounded border-slate-600 bg-slate-950"
              />
              Show resolved
            </label>
          </div>
          <div className="divide-y divide-slate-800/70 max-h-[520px] overflow-y-auto">
            {queue.length === 0 && (
              <div className="p-6 text-center text-xs text-slate-500">No conversations in queue.</div>
            )}
            {queue.map((item) => {
              const active = selectedItem?.conversation_id === item.conversation_id;
              return (
                <button
                  key={item.conversation_id}
                  onClick={() => setSelectedItem(item)}
                  className={`w-full text-left p-4 transition-colors ${
                    active ? 'bg-indigo-600/15 border-l-2 border-indigo-500' : 'hover:bg-slate-800/40'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-mono text-xs font-semibold text-white">
                      {item.external_conversation_id}
                    </span>
                    <DecisionBadge decision={item.decision} />
                  </div>
                  <div className="text-[11px] text-slate-400 flex items-center justify-between">
                    <span>{item.agent_code}</span>
                    <span>Risk: {item.risk_score}/100 • {item.violation_count} hits</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Review Workspace */}
        <div className="lg:col-span-7 bg-slate-900/80 border border-slate-800 rounded-xl p-5 space-y-4">
          {!selectedItem ? (
            <div className="text-center py-16 text-xs text-slate-500">
              Select a flagged conversation from the left queue to inspect and resolve.
            </div>
          ) : (
            <>
              <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                <div>
                  <h3 className="text-sm font-bold text-white font-mono">
                    {selectedItem.external_conversation_id}
                  </h3>
                  <p className="text-xs text-slate-400">
                    Method: {selectedItem.detection_method} • Confidence:{' '}
                    {(selectedItem.confidence_score * 100).toFixed(1)}%
                  </p>
                </div>
                <DecisionBadge decision={selectedItem.decision} />
              </div>

              <div>
                <h4 className="text-xs font-semibold text-slate-300 mb-1.5">Redacted Transcript</h4>
                <pre className="bg-slate-950 border border-slate-800 rounded-lg p-3 text-xs text-slate-200 whitespace-pre-wrap font-sans leading-relaxed">
                  {selectedItem.redacted_transcript}
                </pre>
              </div>

              {selectedItem.violations?.length > 0 && (
                <div>
                  <h4 className="text-xs font-semibold text-slate-300 mb-1.5">Violation Evidence</h4>
                  <div className="space-y-2">
                    {selectedItem.violations.map((v) => (
                      <div key={v.id} className="bg-slate-950 border border-slate-800 rounded-lg p-3 text-xs">
                        <div className="flex items-center justify-between mb-1">
                          <span className="font-semibold text-white">{v.category}</span>
                          <SeverityBadge severity={v.severity} />
                        </div>
                        <p className="text-slate-300">{v.explanation}</p>
                        {v.matched_text && (
                          <p className="text-rose-300 mt-1 font-mono text-[11px]">Match: {v.matched_text}</p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              <div className="space-y-3 pt-2 border-t border-slate-800">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <input
                    type="text"
                    value={reviewerName}
                    onChange={(e) => setReviewerName(e.target.value)}
                    placeholder="Reviewer Name"
                    className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
                  />
                  <input
                    type="text"
                    value={comments}
                    onChange={(e) => setComments(e.target.value)}
                    placeholder="Mandatory audit rationale / review comment..."
                    className="sm:col-span-2 bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white"
                  />
                </div>
                {msg && <div className="text-xs text-indigo-300 bg-indigo-500/10 p-2 rounded">{msg}</div>}
                <div className="flex flex-wrap gap-2">
                  <button
                    disabled={submitting || !comments.trim()}
                    onClick={() => handleAction('CONFIRM_VIOLATION')}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold bg-rose-600 hover:bg-rose-500 disabled:opacity-40 text-white"
                  >
                    <ShieldAlert className="w-3.5 h-3.5" /> Confirm Violation
                  </button>
                  <button
                    disabled={submitting || !comments.trim()}
                    onClick={() => handleAction('REJECT_VIOLATION')}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 text-white"
                  >
                    <CheckCircle className="w-3.5 h-3.5" /> Reject Violation (Mark Safe)
                  </button>
                  <button
                    disabled={submitting || !comments.trim()}
                    onClick={() => handleAction('ESCALATE')}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold bg-amber-600 hover:bg-amber-500 disabled:opacity-40 text-white"
                  >
                    <Flag className="w-3.5 h-3.5" /> Escalate
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Review Audit History */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5">
        <h3 className="text-sm font-semibold text-white mb-3">Human Review History</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2 pr-3">Reviewer</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Transition</th>
                <th className="py-2 pr-3">Comments</th>
                <th className="py-2">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {history.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-4 text-center text-slate-500">
                    No human reviews recorded yet.
                  </td>
                </tr>
              )}
              {history.map((h) => (
                <tr key={h.id}>
                  <td className="py-2.5 pr-3 text-white font-medium">{h.reviewer_name}</td>
                  <td className="py-2.5 pr-3 text-indigo-300 font-semibold">{h.action}</td>
                  <td className="py-2.5 pr-3 text-slate-300">
                    {h.previous_decision} → {h.new_decision}
                  </td>
                  <td className="py-2.5 pr-3 text-slate-300">{h.comments}</td>
                  <td className="py-2.5 text-slate-400">{new Date(h.reviewed_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
