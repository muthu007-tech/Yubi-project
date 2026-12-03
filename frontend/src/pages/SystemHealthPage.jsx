import React, { useEffect, useState } from 'react';
import { Cpu, Database, Layers, Server, ShieldCheck } from 'lucide-react';
import { api } from '../api/client';

export function SystemHealthPage({ health }) {
  const [invariants, setInvariants] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);

  useEffect(() => {
    api.getInvariantsSummary().then((d) => setInvariants(d.invariants || []));
    api.getAuditLogs({ limit: 15 }).then((d) => setAuditLogs(d || []));
  }, [health]);

  const ml = health?.ml_model || {};
  const perf = health?.performance || {};
  const jobs = health?.jobs || {};

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400 mb-2">
            <span>PostgreSQL Database</span>
            <Database className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-lg font-bold text-white capitalize">{health?.database || 'checking'}</div>
        </div>
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400 mb-2">
            <span>Redis & Queue Depth</span>
            <Layers className="w-4 h-4 text-indigo-400" />
          </div>
          <div className="text-lg font-bold text-white">{health?.redis || 'checking'}</div>
          <div className="text-xs text-slate-400 mt-1">Queue Depth: {health?.queue_depth ?? 0}</div>
        </div>
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400 mb-2">
            <span>Celery Workers</span>
            <Server className="w-4 h-4 text-sky-400" />
          </div>
          <div className="text-lg font-bold text-white">{health?.worker_count ?? 0} Online</div>
          <div className="text-xs text-slate-400 mt-1">
            Succeeded: {jobs.succeeded ?? 0} • Failed: {jobs.failed ?? 0}
          </div>
        </div>
        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5">
          <div className="flex items-center justify-between text-xs text-slate-400 mb-2">
            <span>Latency & Memory</span>
            <Cpu className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-lg font-bold text-white">{perf.avg_latency_ms ?? 0} ms avg</div>
          <div className="text-xs text-slate-400 mt-1">
            P95: {perf.p95_latency_ms ?? 0} ms • RSS: {perf.memory_rss_mb ?? 0} MB
          </div>
        </div>
      </div>

      {/* Invariants & ML Model */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-slate-900/80 border border-slate-800 rounded-xl p-5">
          <h3 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
            Formal Invariant Verification Matrix
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-3">Code</th>
                  <th className="py-2 pr-3">Invariant</th>
                  <th className="py-2 pr-3">Checks</th>
                  <th className="py-2">Pass Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/60">
                {invariants.map((inv) => (
                  <tr key={inv.invariant_code}>
                    <td className="py-2.5 pr-3 font-mono text-indigo-300">{inv.invariant_code}</td>
                    <td className="py-2.5 pr-3 text-white">{inv.invariant_name}</td>
                    <td className="py-2.5 pr-3 text-slate-300">{inv.passed}/{inv.total}</td>
                    <td className="py-2.5 text-emerald-400 font-semibold">{inv.pass_rate_pct}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5 space-y-3">
          <h3 className="text-sm font-semibold text-white">ML Classifier Snapshot</h3>
          <div className="space-y-2 text-xs">
            <div className="flex justify-between">
              <span className="text-slate-400">Model Version</span>
              <span className="font-mono text-slate-200">{ml.model_version || 'N/A'}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Held-Out Accuracy</span>
              <span className="text-emerald-400 font-semibold">
                {ml.accuracy !== undefined ? `${(ml.accuracy * 100).toFixed(2)}%` : 'N/A'}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Weighted F1</span>
              <span className="text-emerald-400 font-semibold">
                {ml.weighted_f1 !== undefined ? `${(ml.weighted_f1 * 100).toFixed(2)}%` : 'N/A'}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Synthetic Dataset</span>
              <span className="text-slate-200">{ml.dataset_total ?? '-'} samples</span>
            </div>
          </div>
        </div>
      </div>

      {/* Audit Log Stream */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-xl p-5">
        <h3 className="text-sm font-semibold text-white mb-3">Recent Immutable Audit Logs</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2 pr-3">Event Type</th>
                <th className="py-2 pr-3">Actor</th>
                <th className="py-2 pr-3">Decision</th>
                <th className="py-2 pr-3">Model / Policy</th>
                <th className="py-2">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {auditLogs.map((log) => (
                <tr key={log.id}>
                  <td className="py-2 pr-3 font-mono text-indigo-300">{log.event_type}</td>
                  <td className="py-2 pr-3 text-slate-300">{log.actor}</td>
                  <td className="py-2 pr-3 text-slate-200">{log.decision || '-'}</td>
                  <td className="py-2 pr-3 text-slate-400 font-mono truncate max-w-[260px]">
                    {log.model_version || log.policy_version || '-'}
                  </td>
                  <td className="py-2 text-slate-400">{new Date(log.created_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
