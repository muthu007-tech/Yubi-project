import React from 'react';

export function DecisionBadge({ decision }) {
  const styles = {
    SAFE: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    VIOLATION: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
    REVIEW_REQUIRED: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  };
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
        styles[decision] || 'bg-slate-700/40 text-slate-300 border-slate-600'
      }`}
    >
      {decision || 'PENDING'}
    </span>
  );
}

export function SeverityBadge({ severity }) {
  const styles = {
    CRITICAL: 'bg-rose-600/20 text-rose-300 border-rose-500/40',
    HIGH: 'bg-orange-500/20 text-orange-300 border-orange-500/40',
    MEDIUM: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
    LOW: 'bg-sky-500/20 text-sky-300 border-sky-500/40',
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-semibold border ${
        styles[severity] || 'bg-slate-700/40 text-slate-300 border-slate-600'
      }`}
    >
      {severity}
    </span>
  );
}
