import React, { useCallback, useEffect, useState } from 'react';
import { Search, RefreshCw, ChevronLeft, ChevronRight } from 'lucide-react';
import { superAdminApi, type AuditLogRow } from '../../api';

interface ActivityLogsViewProps {
  initialCollegeSlug?: string;
  notify: (msg: string, tone?: 'info' | 'success' | 'error') => void;
}

export const ActivityLogsView: React.FC<ActivityLogsViewProps> = ({ initialCollegeSlug = 'all', notify }) => {
  const [search, setSearch] = useState('');
  const [collegeFilter, setCollegeFilter] = useState(initialCollegeSlug || 'all');
  const [actionFilter, setActionFilter] = useState('all');
  const [page, setPage] = useState(1);
  const [logs, setLogs] = useState<AuditLogRow[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setCollegeFilter(initialCollegeSlug || 'all');
    setPage(1);
  }, [initialCollegeSlug]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await superAdminApi.listLogs({
        search,
        college_slug: collegeFilter,
        action: actionFilter,
        page,
        page_size: 20,
      });
      setLogs(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to load logs.', 'error');
    } finally {
      setLoading(false);
    }
  }, [search, collegeFilter, actionFilter, page, notify]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Activity &amp; Audit Logs</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Immutable platform event history covering logins, provisioning, status toggles, password resets, and session revocations.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold text-slate-700 bg-white border border-slate-300 rounded-lg cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl p-4 grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search actor, action, details..."
            className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg"
          />
        </div>
        <input
          type="text"
          value={collegeFilter === 'all' ? '' : collegeFilter}
          onChange={(e) => {
            setCollegeFilter(e.target.value.trim().toLowerCase() || 'all');
            setPage(1);
          }}
          placeholder="Filter by college code (e.g., abc)"
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg font-mono"
        />
        <select
          value={actionFilter}
          onChange={(e) => {
            setActionFilter(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
        >
          <option value="all">All Actions</option>
          <option value="college.">College Events</option>
          <option value="user.">User Events</option>
          <option value="super_admin.">Super Admin Events</option>
          <option value="database.">Database Events</option>
          <option value="session.">Session Events</option>
          <option value="login">Login Events</option>
        </select>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-left text-slate-600">
              <tr>
                <th className="px-4 py-3 font-semibold">Timestamp</th>
                <th className="px-4 py-3 font-semibold">Action</th>
                <th className="px-4 py-3 font-semibold">Actor</th>
                <th className="px-4 py-3 font-semibold">College</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold">IP</th>
                <th className="px-4 py-3 font-semibold">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && logs.length === 0 ? (
                <tr><td colSpan={7} className="px-4 py-10 text-center text-slate-500">Loading logs...</td></tr>
              ) : logs.length === 0 ? (
                <tr><td colSpan={7} className="px-4 py-10 text-center text-slate-500">No logs recorded yet.</td></tr>
              ) : (
                logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/60">
                    <td className="px-4 py-2.5 text-slate-500 whitespace-nowrap">
                      {log.created_at ? new Date(log.created_at).toLocaleString() : '—'}
                    </td>
                    <td className="px-4 py-2.5 font-mono font-semibold text-slate-800 whitespace-nowrap">{log.action}</td>
                    <td className="px-4 py-2.5 text-slate-700 whitespace-nowrap">{log.actor_label}</td>
                    <td className="px-4 py-2.5 font-mono text-indigo-700 whitespace-nowrap">{log.college_slug?.toUpperCase() || '—'}</td>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <span className={`px-1.5 py-0.5 rounded font-semibold ${
                        log.status === 'success' ? 'bg-emerald-50 text-emerald-700' :
                        log.status === 'failed' ? 'bg-red-50 text-red-700' : 'bg-amber-50 text-amber-800'
                      }`}>
                        {log.status}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-500 whitespace-nowrap">{log.ip_address || '—'}</td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-slate-500 max-w-xs truncate">
                      {Object.keys(log.details || {}).length > 0 ? JSON.stringify(log.details) : '—'}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <div className="px-4 py-3 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
          <span>Showing {logs.length} of {total} log(s)</span>
          <div className="flex items-center gap-2">
            <button type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="p-1.5 border border-slate-300 rounded disabled:opacity-40 cursor-pointer"><ChevronLeft className="w-3.5 h-3.5" /></button>
            <span>Page {page} of {totalPages}</span>
            <button type="button" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className="p-1.5 border border-slate-300 rounded disabled:opacity-40 cursor-pointer"><ChevronRight className="w-3.5 h-3.5" /></button>
          </div>
        </div>
      </div>
    </div>
  );
};
