const API_BASE = import.meta.env.VITE_API_URL || '';

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!res.ok) {
    let errText = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      errText = data?.detail?.message || data?.detail || errText;
    } catch {
      // ignore json parse failure
    }
    throw new Error(typeof errText === 'string' ? errText : JSON.stringify(errText));
  }
  return res.json();
}

export const api = {
  getOverview: () => request('/api/v1/analytics/overview'),
  getHealth: () => request('/api/v1/system/health'),
  getInvariantsSummary: () => request('/api/v1/evaluations/invariants/summary'),
  listConversations: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v);
    });
    return request(`/api/v1/conversations?${qs.toString()}`);
  },
  getConversation: (id) => request(`/api/v1/conversations/${id}`),
  ingestConversation: (payload) =>
    request('/api/v1/conversations/ingest', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  listPolicies: () => request('/api/v1/policies'),
  createPolicy: (payload) =>
    request('/api/v1/policies', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updatePolicy: (id, payload) =>
    request(`/api/v1/policies/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  getReviewQueue: (includeResolved = false) =>
    request(`/api/v1/reviews/queue?include_resolved=${includeResolved}`),
  getReviewHistory: () => request('/api/v1/reviews/history'),
  submitReview: (conversationId, payload) =>
    request(`/api/v1/reviews/${conversationId}`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getAuditLogs: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, v);
    });
    return request(`/api/v1/audit/logs?${qs.toString()}`);
  },
};
