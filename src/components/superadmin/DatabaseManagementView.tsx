import React, { useCallback, useEffect, useState } from 'react';
import { Database, RefreshCw, CheckCircle2, RotateCcw, ShieldCheck, LogOut } from 'lucide-react';
import { superAdminApi, type ActiveSessionRow, type DatabaseRow } from '../../api';

interface DatabaseManagementViewProps {
  notify: (msg: string, tone?: 'info' | 'success' | 'error') => void;
}

export const DatabaseManagementView: React.FC<DatabaseManagementViewProps> = ({ notify }) => {
  const [engine, setEngine] = useState('');
  const [databases, setDatabases] = useState<DatabaseRow[]>([]);
  const [sessions, setSessions] = useState<ActiveSessionRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [dbRes, sessRes] = await Promise.all([
        superAdminApi.listDatabases(),
        superAdminApi.listSessions(),
      ]);
      setEngine(dbRes.engine);
      setDatabases(dbRes.databases);
      setSessions(sessRes.items);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to load databases.', 'error');
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    load();
  }, [load]);

  const handleVerify = async (slug: string) => {
    setBusyKey(`verify:${slug}`);
    try {
      const res = await superAdminApi.verifyDatabase(slug);
      notify(
        `${slug.toUpperCase()} Live DB: ${res.live.connected ? 'Connected' : 'Error'}`,
        res.live.connected ? 'success' : 'error'
      );
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Verification failed.', 'error');
    } finally {
      setBusyKey(null);
    }
  };

  const handleResetDemo = async (slug: string) => {
    setBusyKey(`demo:${slug}`);
    try {
      await superAdminApi.resetCollegeDemo(slug);
      notify(`Demo database reset for ${slug.toUpperCase()}. Live data untouched.`, 'success');
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Demo reset failed.', 'error');
    } finally {
      setBusyKey(null);
    }
  };

  const handleRevokeSession = async (id: number) => {
    setBusyKey(`sess:${id}`);
    try {
      await superAdminApi.revokeSession(id);
      notify('Session revoked immediately.', 'success');
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to revoke session.', 'error');
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Database &amp; Session Management</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Active engine: <strong>{engine || 'Loading...'}</strong>. Every college runs on an isolated Live database and optional Demo sandbox.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold text-slate-700 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Databases table */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 flex items-center gap-2 bg-slate-50">
          <Database className="w-4 h-4 text-indigo-600" />
          <h2 className="text-sm font-bold text-slate-900">Isolated College Databases</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-white border-b border-slate-200 text-left text-slate-600">
              <tr>
                <th className="px-4 py-3 font-semibold">College</th>
                <th className="px-4 py-3 font-semibold">Database Name</th>
                <th className="px-4 py-3 font-semibold">Environment</th>
                <th className="px-4 py-3 font-semibold">DB Role</th>
                <th className="px-4 py-3 font-semibold">Connectivity</th>
                <th className="px-4 py-3 font-semibold">Records (C/S/F/R/L/V)</th>
                <th className="px-4 py-3 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {databases.map((db) => (
                <tr key={`${db.college_slug}:${db.mode}`} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3">
                    <p className="font-semibold text-slate-900">{db.college_code}</p>
                    <p className="text-[11px] text-slate-500">{db.college_name}</p>
                  </td>
                  <td className="px-4 py-3 font-mono text-indigo-700 font-semibold">{db.db_name}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-0.5 rounded font-semibold uppercase text-[10px] ${
                        db.mode === 'demo' ? 'bg-amber-100 text-amber-900' : 'bg-emerald-100 text-emerald-800'
                      }`}
                    >
                      {db.mode}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-600">{db.db_role}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-0.5 rounded font-semibold ${
                        db.connected
                          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          : db.status === 'Not Initialized'
                            ? 'bg-slate-100 text-slate-600'
                            : 'bg-red-50 text-red-700 border border-red-200'
                      }`}
                    >
                      {db.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-600">
                    {db.connected
                      ? `${db.counts.courses ?? 0}/${db.counts.subjects ?? 0}/${db.counts.faculty ?? 0}/${db.counts.rooms ?? 0}/${db.counts.labs ?? 0}/${db.counts.versions ?? 0}`
                      : '—'}
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap space-x-1.5">
                    {db.mode === 'live' ? (
                      <button
                        type="button"
                        disabled={busyKey === `verify:${db.college_slug}`}
                        onClick={() => handleVerify(db.college_slug)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-semibold text-indigo-700 bg-indigo-50 hover:bg-indigo-100 rounded cursor-pointer"
                      >
                        <CheckCircle2 className="w-3 h-3" />
                        <span>Verify</span>
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={busyKey === `demo:${db.college_slug}`}
                        onClick={() => handleResetDemo(db.college_slug)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-semibold text-amber-900 bg-amber-100 hover:bg-amber-200 rounded cursor-pointer"
                      >
                        <RotateCcw className="w-3 h-3" />
                        <span>Reset Demo</span>
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Active Sessions */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 flex items-center gap-2 bg-slate-50">
          <ShieldCheck className="w-4 h-4 text-emerald-600" />
          <h2 className="text-sm font-bold text-slate-900">Active Sessions ({sessions.length})</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="border-b border-slate-200 text-left text-slate-600">
              <tr>
                <th className="px-4 py-3 font-semibold">User</th>
                <th className="px-4 py-3 font-semibold">Role</th>
                <th className="px-4 py-3 font-semibold">College</th>
                <th className="px-4 py-3 font-semibold">Mode</th>
                <th className="px-4 py-3 font-semibold">IP</th>
                <th className="px-4 py-3 font-semibold">Last Seen</th>
                <th className="px-4 py-3 font-semibold text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sessions.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-500">No active sessions.</td>
                </tr>
              ) : (
                sessions.map((s) => (
                  <tr key={s.id}>
                    <td className="px-4 py-2.5 font-mono font-semibold text-slate-900">{s.user_label}</td>
                    <td className="px-4 py-2.5 capitalize text-slate-700">{s.role.replace('_', ' ')}</td>
                    <td className="px-4 py-2.5 font-mono text-indigo-700">{s.college_slug?.toUpperCase() || 'PLATFORM'}</td>
                    <td className="px-4 py-2.5 uppercase text-[10px] font-semibold text-slate-600">{s.mode}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-500">{s.ip_address || '—'}</td>
                    <td className="px-4 py-2.5 text-slate-500">{s.last_seen_at ? new Date(s.last_seen_at).toLocaleString() : '—'}</td>
                    <td className="px-4 py-2.5 text-right">
                      <button
                        type="button"
                        disabled={busyKey === `sess:${s.id}`}
                        onClick={() => handleRevokeSession(s.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-semibold text-red-700 bg-red-50 hover:bg-red-100 rounded cursor-pointer"
                      >
                        <LogOut className="w-3 h-3" />
                        <span>Revoke</span>
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
