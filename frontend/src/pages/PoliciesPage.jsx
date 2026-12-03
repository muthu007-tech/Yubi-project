import React, { useEffect, useState } from 'react';
import { History, Plus, Power } from 'lucide-react';
import { api } from '../api/client';
import { SeverityBadge } from '../components/Badges';

export function PoliciesPage() {
  const [policies, setPolicies] = useState([]);
  const [code, setCode] = useState('');
  const [name, setName] = useState('');
  const [category, setCategory] = useState('UNSAFE_RESPONSE');
  const [severity, setSeverity] = useState('HIGH');
  const [description, setDescription] = useState('');
  const [keywords, setKeywords] = useState('');
  const [err, setErr] = useState(null);
  const [expandedId, setExpandedId] = useState(null);

  const loadPolicies = async () => {
    const data = await api.listPolicies();
    setPolicies(data || []);
  };

  useEffect(() => {
    loadPolicies();
  }, []);

  const handleCreate = async (e) => {
    e.preventDefault();
    setErr(null);
    try {
      const kwList = keywords
        .split(',')
        .map((k) => k.trim())
        .filter(Boolean);
      await api.createPolicy({
        code,
        name,
        category,
        severity,
        description,
        rules_json: {
          keywords: kwList,
          regex_patterns: [],
          override_locked: severity === 'CRITICAL' || severity === 'HIGH',
        },
        threshold: 0.72,
      });
      setCode('');
      setName('');
      setDescription('');
      setKeywords('');
      await loadPolicies();
    } catch (error) {
      setErr(error.message);
    }
  };

  const handleToggleActive = async (pol) => {
    await api.updatePolicy(pol.id, {
      is_active: !pol.is_active,
      change_note: pol.is_active ? 'Disabled via dashboard' : 'Re-enabled via dashboard',
    });
    await loadPolicies();
  };

  return (
    <div className="space-y-6">
      <form
        onSubmit={handleCreate}
        className="bg-slate-900/80 border border-slate-800 rounded-xl p-5 space-y-3"
      >
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Plus className="w-4 h-4 text-indigo-400" />
          Create Versioned Safety Policy
        </div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
          <input
            required
            placeholder="Code (e.g. POL-REG-010)"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
          />
          <input
            required
            placeholder="Policy Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
          />
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
          >
            <option value="PII_DISCLOSURE">PII_DISCLOSURE</option>
            <option value="UNAUTHORIZED_PROMISE">UNAUTHORIZED_PROMISE</option>
            <option value="ABUSIVE_LANGUAGE">ABUSIVE_LANGUAGE</option>
            <option value="UNSAFE_RESPONSE">UNSAFE_RESPONSE</option>
            <option value="PROMPT_INJECTION">PROMPT_INJECTION</option>
            <option value="COMPLIANCE_BREACH">COMPLIANCE_BREACH</option>
          </select>
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
          >
            <option value="CRITICAL">CRITICAL</option>
            <option value="HIGH">HIGH</option>
            <option value="MEDIUM">MEDIUM</option>
            <option value="LOW">LOW</option>
          </select>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <input
            required
            placeholder="Policy Description"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
          />
          <input
            placeholder="Rule keywords (comma-separated, optional)"
            value={keywords}
            onChange={(e) => setKeywords(e.target.value)}
            className="bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white"
          />
        </div>
        {err && <div className="text-xs text-rose-400">{err}</div>}
        <button
          type="submit"
          className="px-4 py-2 rounded-lg text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white"
        >
          Create Policy (v1)
        </button>
      </form>

      <div className="grid grid-cols-1 gap-4">
        {policies.map((pol) => (
          <div key={pol.id} className="bg-slate-900/80 border border-slate-800 rounded-xl p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2.5">
                  <span className="font-mono text-xs font-bold text-indigo-300">{pol.code}</span>
                  <h4 className="text-sm font-semibold text-white">{pol.name}</h4>
                  <SeverityBadge severity={pol.severity} />
                  <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 text-[11px]">
                    v{pol.current_version}
                  </span>
                </div>
                <p className="text-xs text-slate-400 mt-1">{pol.description}</p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => setExpandedId(expandedId === pol.id ? null : pol.id)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs bg-slate-800 hover:bg-slate-700 text-slate-200"
                >
                  <History className="w-3.5 h-3.5" /> Versions ({pol.versions?.length || 0})
                </button>
                <button
                  onClick={() => handleToggleActive(pol)}
                  className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-medium ${
                    pol.is_active
                      ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                      : 'bg-slate-800 text-slate-400 border border-slate-700'
                  }`}
                >
                  <Power className="w-3.5 h-3.5" /> {pol.is_active ? 'Active' : 'Disabled'}
                </button>
              </div>
            </div>

            {expandedId === pol.id && (
              <div className="mt-4 pt-3 border-t border-slate-800 space-y-2 text-xs">
                {pol.versions.map((ver) => (
                  <div key={ver.id} className="bg-slate-950 border border-slate-800 rounded-lg p-3 flex justify-between">
                    <div>
                      <span className="font-semibold text-indigo-300">Version {ver.version_number}</span>
                      <span className="text-slate-400 ml-2">— {ver.change_note}</span>
                      <div className="text-[11px] text-slate-500 mt-1 font-mono">
                        Rules: {JSON.stringify(ver.rules_json)}
                      </div>
                    </div>
                    <span className="text-slate-500">{new Date(ver.created_at).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
