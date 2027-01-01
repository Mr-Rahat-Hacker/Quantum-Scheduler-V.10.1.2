import React, { useEffect, useState } from 'react';
import {
  Building2,
  CheckCircle2,
  XCircle,
  UserCog,
  Users,
  Activity,
  Plus,
  Database,
  RefreshCw,
} from 'lucide-react';
import { superAdminApi, type SuperAdminDashboardData } from '../../api';

interface SuperAdminDashboardViewProps {
  onOpenCreateCollege: () => void;
  onNavigate: (tab: 'colleges' | 'users' | 'databases' | 'logs') => void;
}

export const SuperAdminDashboardView: React.FC<SuperAdminDashboardViewProps> = ({
  onOpenCreateCollege,
  onNavigate,
}) => {
  const [data, setData] = useState<SuperAdminDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await superAdminApi.dashboard());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dashboard.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  if (loading && !data) {
    return (
      <div className="py-16 flex justify-center">
        <div className="w-7 h-7 border-2 border-indigo-600 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="p-6 bg-red-50 border border-red-200 rounded-xl text-sm text-red-800 flex items-center justify-between">
        <span>{error || 'No dashboard data available.'}</span>
        <button
          type="button"
          onClick={load}
          className="px-3 py-1.5 text-xs font-semibold bg-white border border-red-200 rounded-lg cursor-pointer"
        >
          Retry
        </button>
      </div>
    );
  }

  const cards = [
    { label: 'Total Colleges', value: data.stats.total_colleges, icon: Building2, tone: 'text-indigo-700 bg-indigo-50' },
    { label: 'Active Colleges', value: data.stats.active_colleges, icon: CheckCircle2, tone: 'text-emerald-700 bg-emerald-50' },
    { label: 'Inactive Colleges', value: data.stats.inactive_colleges, icon: XCircle, tone: 'text-slate-600 bg-slate-100' },
    { label: 'Total College Admins', value: data.stats.total_college_admins, icon: UserCog, tone: 'text-blue-700 bg-blue-50' },
    { label: 'Total Users', value: data.stats.total_users, icon: Users, tone: 'text-violet-700 bg-violet-50' },
    { label: 'Active Sessions', value: data.stats.active_sessions, icon: Activity, tone: 'text-amber-700 bg-amber-50' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Platform Overview</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Live metrics queried directly from the master database ({data.database_summary.engine}).
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={load}
            className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold text-slate-700 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
          <button
            type="button"
            onClick={onOpenCreateCollege}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            <span>Create New College</span>
          </button>
        </div>
      </div>

      {/* 6 KPI Stat Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {cards.map(({ label, value, icon: Icon, tone }) => (
          <div key={label} className="bg-white border border-slate-200 rounded-xl p-5 flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-500">{label}</p>
              <p className="text-2xl font-bold text-slate-900 mt-1 tabular-nums">{value}</p>
            </div>
            <div className={`w-10 h-10 rounded-lg flex items-center justify-center shrink-0 ${tone}`}>
              <Icon className="w-5 h-5" />
            </div>
          </div>
        ))}
      </div>

      {/* DB Summary + Quick Navigation */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="bg-white border border-slate-200 rounded-xl p-5 space-y-3">
          <div className="flex items-center gap-2">
            <Database className="w-4 h-4 text-indigo-600" />
            <h2 className="text-sm font-bold text-slate-900">Database Health</h2>
          </div>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between">
              <span className="text-slate-500">Engine</span>
              <span className="font-semibold text-slate-900">{data.database_summary.engine}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Ready Databases</span>
              <span className="font-semibold text-emerald-700 tabular-nums">{data.database_summary.ready_databases}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Failed Provisioning</span>
              <span className={`font-semibold tabular-nums ${data.database_summary.failed_databases > 0 ? 'text-red-700' : 'text-slate-700'}`}>
                {data.database_summary.failed_databases}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Demo Sandbox Enabled</span>
              <span className="font-semibold text-slate-900 tabular-nums">{data.database_summary.demo_enabled_colleges}</span>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('databases')}
            className="w-full py-2 text-xs font-semibold text-indigo-700 bg-indigo-50 hover:bg-indigo-100 rounded-lg cursor-pointer"
          >
            Inspect Databases
          </button>
        </div>

        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-xl p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900">Recent Audit Activity</h2>
            <button
              type="button"
              onClick={() => onNavigate('logs')}
              className="text-xs font-semibold text-indigo-700 hover:underline cursor-pointer"
            >
              View All Logs
            </button>
          </div>
          {data.recent_logs.length === 0 ? (
            <p className="text-sm text-slate-500 py-6 text-center">No activity logs recorded yet.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead className="text-left text-slate-500 border-b border-slate-200">
                  <tr>
                    <th className="pb-2 pr-3 font-medium">Action</th>
                    <th className="pb-2 pr-3 font-medium">Actor</th>
                    <th className="pb-2 pr-3 font-medium">College</th>
                    <th className="pb-2 pr-3 font-medium">Status</th>
                    <th className="pb-2 font-medium text-right">Time</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.recent_logs.map((log) => (
                    <tr key={log.id}>
                      <td className="py-2 pr-3 font-mono text-slate-800">{log.action}</td>
                      <td className="py-2 pr-3 text-slate-600">{log.actor_label}</td>
                      <td className="py-2 pr-3 font-mono text-slate-500">{log.college_slug?.toUpperCase() || '—'}</td>
                      <td className="py-2 pr-3">
                        <span
                          className={`px-1.5 py-0.5 rounded font-semibold ${
                            log.status === 'success'
                              ? 'bg-emerald-50 text-emerald-700'
                              : log.status === 'failed'
                                ? 'bg-red-50 text-red-700'
                                : 'bg-amber-50 text-amber-800'
                          }`}
                        >
                          {log.status}
                        </span>
                      </td>
                      <td className="py-2 text-right text-slate-500 whitespace-nowrap">
                        {log.created_at ? new Date(log.created_at).toLocaleString() : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
