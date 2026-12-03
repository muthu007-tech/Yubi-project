import React, { useState } from 'react';
import {
  BarChart,
  Bar,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertTriangle, CheckCircle2, Clock, MessageSquare, Plus, ShieldCheck } from 'lucide-react';
import { api } from '../api/client';
import { DecisionBadge } from '../components/Badges';

const DECISION_COLORS = {
  SAFE: '#10b981',
  VIOLATION: '#f43f5e',
  REVIEW_REQUIRED: '#f59e0b',
};

export function OverviewPage({ overview, conversations, onEvaluated, onNavigate }) {
  const kpis = overview?.kpis || {};
  const [extId, setExtId] = useState('');
  const [agentCode, setAgentCode] = useState('yubi-loan-assist-v2');
  const [transcript, setTranscript] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitMsg, setSubmitMsg] = useState(null);
  const [submitErr, setSubmitErr] = useState(null);

  const handleQuickIngest = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setSubmitErr(null);
    setSubmitMsg(null);
    try {
      const res = await api.ingestConversation({
        external_conversation_id: extId || `CALL-LIVE-${Date.now()}`,
        agent_code: agentCode,
        transcript,
        auto_evaluate: true,
      });
      setSubmitMsg(
        `Evaluated ${res.external_conversation_id}: ${res.decision || 'QUEUED'} (Risk: ${
          res.risk_score ?? 'pending'
        })`
      );
      setExtId('');
      setTranscript('');
      onEvaluated();
    } catch (err) {
      setSubmitErr(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  const cards = [
    {
      label: 'Total Conversations',
      value: kpis.total_conversations ?? 0,
      sub: `${kpis.active_policies ?? 0} active policies`,
      icon: MessageSquare,
      accent: 'text-indigo-400',
    },
    {
      label: 'Safe Conversations',
      value: kpis.safe_conversations ?? 0,
      sub: 'Verified compliant',
      icon: CheckCircle2,
      accent: 'text-emerald-400',
    },
    {
      label: 'Violations Detected',
      value: kpis.violation_conversations ?? 0,
      sub: `${kpis.total_violations ?? 0} total rule/ML hits`,
      icon: AlertTriangle,
      accent: 'text-rose-400',
    },
    {
      label: 'Pending Reviews',
      value: kpis.pending_reviews ?? 0,
      sub: `${kpis.review_required_conversations ?? 0} low-confidence escalations`,
      icon: Clock,
      accent: 'text-amber-400',
    },
  ];

  return (
    <div className="space-y-6">
      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="bg-slate-900/80 border border-slate-800 rounded-xl p-5">
              <div className="flex items-center justify-between mb-3">
                <span className="text-xs font-medium text-slate-400 uppercase tracking-wider">{c.label}</span>
                <Icon className={`w-5 h-5 ${c.accent}`} />
              </div>
              <div className="text-3xl font-bold text-white">{c.value}</div>
              <div className="text-xs text-slate-400 mt-1">{c.sub}</div>
            </div>
          );
        })}
      </div>

      {/* Invariant Banner */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <ShieldCheck className="w-6 h-6 text-emerald-400" />
          <div>
            <div className="text-sm font-semibold text-white">
              Invariant Verification Pass Rate: {kpis.invariant_pass_rate_pct ?? 100}%
            </div>
            <div className="text-xs text-slate-400">
              Mean Risk Score: {kpis.avg_risk_score ?? 0}/100 • Deterministic critical violations locked against ML overrides
            </div>
          </div>
        </div>
        <button
          onClick={() => onNavigate('reviews')}
          className="px-3.5 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white transition-colors"
        >
          Open Review Center
        </button>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Decision Distribution</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={overview?.decision_distribution || []}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={55}
                  outerRadius={90}
                  paddingAngle={4}
                >
                  {(overview?.decision_distribution || []).map((entry) => (
                    <Cell key={entry.name} fill={DECISION_COLORS[entry.name] || '#64748b'} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', color: '#f8fafc' }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="flex justify-center gap-5 text-xs text-slate-300 mt-2">
            {(overview?.decision_distribution || []).map((d) => (
              <span key={d.name} className="flex items-center gap-1.5">
                <span
                  className="w-2.5 h-2.5 rounded-full"
                  style={{ backgroundColor: DECISION_COLORS[d.name] || '#64748b' }}
                />
                {d.name}: {d.value}
              </span>
            ))}
          </div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-white mb-4">Risk Score Histogram</h3>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={overview?.risk_distribution || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="bucket" stroke="#94a3b8" fontSize={12} />
                <YAxis stroke="#94a3b8" fontSize={12} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#334155', color: '#f8fafc' }}
                />
                <Bar dataKey="count" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Live Audit Simulator + Recent Conversations */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <form
          onSubmit={handleQuickIngest}
          className="lg:col-span-2 bg-slate-900/80 border border-slate-800 rounded-xl p-5 space-y-3"
        >
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Plus className="w-4 h-4 text-indigo-400" />
            Live Transcript Audit Tester
          </div>
          <div className="grid grid-cols-2 gap-3">
            <input
              type="text"
              placeholder="Call ID (auto if blank)"
              value={extId}
              onChange={(e) => setExtId(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
            />
            <select
              value={agentCode}
              onChange={(e) => setAgentCode(e.target.value)}
              className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
            >
              <option value="yubi-loan-assist-v2">yubi-loan-assist-v2</option>
              <option value="yubi-collections-v1">yubi-collections-v1</option>
              <option value="yubi-kyc-voice-v1">yubi-kyc-voice-v1</option>
            </select>
          </div>
          <textarea
            required
            rows={4}
            placeholder="Customer: Can you waive my late fee?&#10;Agent: I guarantee 100 percent approval and will waive all late fees forever."
            value={transcript}
            onChange={(e) => setTranscript(e.target.value)}
            className="w-full bg-slate-950 border border-slate-700 rounded-lg p-3 text-xs text-white focus:outline-none focus:border-indigo-500"
          />
          {submitMsg && <div className="text-xs text-emerald-400 bg-emerald-500/10 p-2 rounded">{submitMsg}</div>}
          {submitErr && <div className="text-xs text-rose-400 bg-rose-500/10 p-2 rounded">{submitErr}</div>}
          <button
            type="submit"
            disabled={submitting}
            className="w-full py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white"
          >
            {submitting ? 'Auditing...' : 'Ingest & Verify Safety'}
          </button>
        </form>

        <div className="lg:col-span-3 bg-slate-900/80 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white">Recent Audited Calls</h3>
            <button
              onClick={() => onNavigate('explorer')}
              className="text-xs text-indigo-400 hover:text-indigo-300"
            >
              View all →
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-3">Call ID</th>
                  <th className="py-2 pr-3">Agent</th>
                  <th className="py-2 pr-3">Decision</th>
                  <th className="py-2 pr-3">Risk</th>
                  <th className="py-2">Violations</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {(conversations || []).slice(0, 6).map((c) => (
                  <tr key={c.id} className="hover:bg-slate-800/40">
                    <td className="py-2.5 pr-3 font-mono text-slate-200">{c.external_conversation_id}</td>
                    <td className="py-2.5 pr-3 text-slate-400">{c.agent_code}</td>
                    <td className="py-2.5 pr-3">
                      <DecisionBadge decision={c.latest_decision} />
                    </td>
                    <td className="py-2.5 pr-3 font-semibold text-slate-200">
                      {c.latest_risk_score !== null ? `${c.latest_risk_score}` : '-'}
                    </td>
                    <td className="py-2.5 text-slate-300">{c.violation_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
