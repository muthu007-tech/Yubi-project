import React, { useCallback, useEffect, useState } from 'react';
import { api } from './api/client';
import { Layout } from './components/Layout';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { ExplorerPage } from './pages/ExplorerPage';
import { OverviewPage } from './pages/OverviewPage';
import { PoliciesPage } from './pages/PoliciesPage';
import { ReviewCenterPage } from './pages/ReviewCenterPage';
import { SystemHealthPage } from './pages/SystemHealthPage';

export default function App() {
  const [activeTab, setActiveTab] = useState('overview');
  const [overview, setOverview] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [health, setHealth] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);

  const loadAll = useCallback(async () => {
    setRefreshing(true);
    setError(null);
    try {
      const [ov, convs, h] = await Promise.all([
        api.getOverview(),
        api.listConversations({ limit: 20 }),
        api.getHealth(),
      ]);
      setOverview(ov);
      setConversations(convs.items || []);
      setHealth(h);
    } catch (err) {
      setError(err.message);
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  return (
    <Layout
      activeTab={activeTab}
      onTabChange={setActiveTab}
      pendingReviews={overview?.kpis?.pending_reviews || 0}
      healthStatus={health?.status}
      onRefresh={loadAll}
      refreshing={refreshing}
    >
      {error && (
        <div className="mb-4 p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300">
          Backend API connection issue: {error}
        </div>
      )}

      {activeTab === 'overview' && (
        <OverviewPage
          overview={overview}
          conversations={conversations}
          onEvaluated={loadAll}
          onNavigate={setActiveTab}
        />
      )}
      {activeTab === 'explorer' && <ExplorerPage />}
      {activeTab === 'analytics' && <AnalyticsPage overview={overview} />}
      {activeTab === 'reviews' && <ReviewCenterPage onReviewed={loadAll} />}
      {activeTab === 'policies' && <PoliciesPage />}
      {activeTab === 'health' && <SystemHealthPage health={health} />}
    </Layout>
  );
}
