import React from 'react';
import {
  Activity,
  BarChart3,
  CheckSquare,
  FileSearch,
  LayoutDashboard,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';

const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'explorer', label: 'Conversation Explorer', icon: FileSearch },
  { id: 'analytics', label: 'Violation Analytics', icon: BarChart3 },
  { id: 'reviews', label: 'Review Center', icon: CheckSquare },
  { id: 'policies', label: 'Policy Management', icon: ShieldAlert },
  { id: 'health', label: 'System Health', icon: Activity },
];

export function Layout({ activeTab, onTabChange, pendingReviews, healthStatus, onRefresh, refreshing, children }) {
  return (
    <div className="min-h-screen flex bg-slate-950 text-slate-100">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 border-r border-slate-800/80 bg-slate-900/70 flex flex-col">
        <div className="p-5 border-b border-slate-800/80 flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-indigo-600 flex items-center justify-center shadow-lg shadow-indigo-600/30">
            <ShieldCheck className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-sm font-bold tracking-wide text-white">YUBI SENTINEL</h1>
            <p className="text-[11px] text-slate-400">Voice Safety & Invariants</p>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onTabChange(item.id)}
                className={`w-full flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                  active
                    ? 'bg-indigo-600/20 text-indigo-300 border border-indigo-500/30'
                    : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/60'
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="w-4 h-4" />
                  {item.label}
                </span>
                {item.id === 'reviews' && pendingReviews > 0 && (
                  <span className="px-2 py-0.5 text-[11px] font-bold rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/30">
                    {pendingReviews}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800/80 text-xs text-slate-400 space-y-2">
          <div className="flex items-center justify-between">
            <span>Pipeline Status</span>
            <span
              className={`inline-flex items-center gap-1.5 font-medium ${
                healthStatus === 'healthy' ? 'text-emerald-400' : 'text-amber-400'
              }`}
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  healthStatus === 'healthy' ? 'bg-emerald-400' : 'bg-amber-400'
                }`}
              />
              {healthStatus || 'checking'}
            </span>
          </div>
          <div className="text-[11px] text-slate-500">Target Scale: 100k calls/day</div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-slate-800/80 bg-slate-900/40 px-6 flex items-center justify-between">
          <div className="text-sm font-medium text-slate-300">
            {NAV_ITEMS.find((n) => n.id === activeTab)?.label}
          </div>
          <button
            onClick={onRefresh}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
            Refresh Data
          </button>
        </header>

        <main className="flex-1 p-6 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
