import React, { useCallback, useEffect, useState } from 'react';
import {
  Plus,
  Search,
  Eye,
  Edit3,
  UserPlus,
  KeyRound,
  Power,
  Users,
  ScrollText,
  RefreshCw,
  X,
  ChevronLeft,
  ChevronRight,
  AlertCircle,
} from 'lucide-react';
import {
  superAdminApi,
  type CredentialsCardData,
  type ManagedCollege,
} from '../../api';

interface CollegeManagementViewProps {
  onOpenCreateCollege: () => void;
  onShowCredentials: (creds: CredentialsCardData, title?: string) => void;
  onViewUsers: (collegeSlug: string) => void;
  onViewLogs: (collegeSlug: string) => void;
  notify: (msg: string, tone?: 'info' | 'success' | 'error') => void;
  refreshTick: number;
}

export const CollegeManagementView: React.FC<CollegeManagementViewProps> = ({
  onOpenCreateCollege,
  onShowCredentials,
  onViewUsers,
  onViewLogs,
  notify,
  refreshTick,
}) => {
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [page, setPage] = useState(1);
  const [rows, setRows] = useState<ManagedCollege[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);

  const [viewCollege, setViewCollege] = useState<ManagedCollege | null>(null);
  const [editCollege, setEditCollege] = useState<ManagedCollege | null>(null);
  const [adminTarget, setAdminTarget] = useState<ManagedCollege | null>(null);
  const [confirmToggle, setConfirmToggle] = useState<ManagedCollege | null>(null);

  // Edit form
  const [editForm, setEditForm] = useState({
    college_name: '',
    university_name: '',
    address: '',
    city: '',
    state: '',
    email: '',
    mobile_number: '',
    contact_person: '',
    enable_demo_mode: true,
    access_expiry_date: '',
  });

  // Create Admin form
  const [adminForm, setAdminForm] = useState({
    full_name: '',
    user_id: '',
    email: '',
    mobile_number: '',
    role: 'college_admin',
    force_password_change: true,
  });

  const [busySlug, setBusySlug] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await superAdminApi.listColleges({
        search,
        status_filter: statusFilter,
        page,
        page_size: 10,
      });
      setRows(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to load colleges.', 'error');
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, page, notify]);

  useEffect(() => {
    load();
  }, [load, refreshTick]);

  const openEdit = (col: ManagedCollege) => {
    setEditCollege(col);
    setEditForm({
      college_name: col.name,
      university_name: col.university_name,
      address: col.address,
      city: col.city,
      state: col.state,
      email: col.email,
      mobile_number: col.mobile_number,
      contact_person: col.contact_person,
      enable_demo_mode: col.demo_enabled,
      access_expiry_date: col.access_expiry_date || '',
    });
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editCollege) return;
    setBusySlug(editCollege.slug);
    try {
      await superAdminApi.updateCollege(editCollege.slug, editForm);
      notify(`Updated ${editCollege.code}.`, 'success');
      setEditCollege(null);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to update college.', 'error');
    } finally {
      setBusySlug(null);
    }
  };

  const handleCreateAdmin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!adminTarget) return;
    setBusySlug(adminTarget.slug);
    try {
      const res = await superAdminApi.createCollegeAdmin(adminTarget.slug, adminForm);
      setAdminTarget(null);
      setAdminForm({
        full_name: '',
        user_id: '',
        email: '',
        mobile_number: '',
        role: 'college_admin',
        force_password_change: true,
      });
      onShowCredentials(res.credentials, 'College Admin Created — Shown Only Once');
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to create college admin.', 'error');
    } finally {
      setBusySlug(null);
    }
  };

  const handleResetPrimaryAdmin = async (col: ManagedCollege) => {
    if (!col.primary_admin) {
      setAdminTarget(col);
      return;
    }
    setBusySlug(col.slug);
    try {
      const res = await superAdminApi.resetUserPassword(col.primary_admin.id, undefined, true);
      onShowCredentials(res.credentials, `Password Reset for ${col.primary_admin.user_id}`);
      notify(`Password reset and ${res.revoked_sessions} active session(s) revoked.`, 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Password reset failed.', 'error');
    } finally {
      setBusySlug(null);
    }
  };

  const handleConfirmToggleStatus = async () => {
    if (!confirmToggle) return;
    const nextStatus = confirmToggle.status === 'Active' ? 'Inactive' : 'Active';
    setBusySlug(confirmToggle.slug);
    try {
      const res = await superAdminApi.setCollegeStatus(confirmToggle.slug, nextStatus);
      notify(
        `${confirmToggle.code} set to ${nextStatus}.${res.revoked_sessions ? ` Revoked ${res.revoked_sessions} session(s).` : ''}`,
        'success'
      );
      setConfirmToggle(null);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Status update failed.', 'error');
    } finally {
      setBusySlug(null);
    }
  };

  const handleRetryProvision = async (col: ManagedCollege) => {
    setBusySlug(col.slug);
    try {
      await superAdminApi.retryProvision(col.slug);
      notify(`Database provisioning succeeded for ${col.code}.`, 'success');
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Retry failed.', 'error');
    } finally {
      setBusySlug(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">College Management</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Register colleges, provision isolated databases, assign administrators, and control access.
          </p>
        </div>
        <button
          type="button"
          onClick={onOpenCreateCollege}
          className="inline-flex items-center gap-1.5 px-4 py-2.5 text-xs font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 shrink-0 cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          <span>Create New College</span>
        </button>
      </div>

      {/* Filters */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search by code, name, admin, email, city, mobile..."
            className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
        >
          <option value="all">All Statuses</option>
          <option value="Active">Active</option>
          <option value="Inactive">Inactive</option>
          <option value="Failed">Failed Provisioning</option>
        </select>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center justify-center gap-1.5 px-3 py-2 text-xs font-semibold text-slate-700 bg-slate-50 border border-slate-300 rounded-lg hover:bg-slate-100 cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Table */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-left text-slate-600">
              <tr>
                <th className="px-4 py-3 font-semibold">College Code</th>
                <th className="px-4 py-3 font-semibold">College Name</th>
                <th className="px-4 py-3 font-semibold">College Admin</th>
                <th className="px-4 py-3 font-semibold">Email</th>
                <th className="px-4 py-3 font-semibold">Mobile</th>
                <th className="px-4 py-3 font-semibold">Database Status</th>
                <th className="px-4 py-3 font-semibold">Account Status</th>
                <th className="px-4 py-3 font-semibold">Created</th>
                <th className="px-4 py-3 font-semibold">Last Login</th>
                <th className="px-4 py-3 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && rows.length === 0 ? (
                <tr>
                  <td colSpan={10} className="px-4 py-12 text-center text-slate-500">
                    Loading colleges...
                  </td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={10} className="px-4 py-12 text-center text-slate-500">
                    No colleges match the current filter.
                  </td>
                </tr>
              ) : (
                rows.map((col) => (
                  <tr key={col.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-mono font-bold text-indigo-700 whitespace-nowrap">
                      {col.code}
                      {col.is_legacy_mssu && (
                        <span className="ml-1.5 px-1.5 py-0.5 text-[10px] font-sans font-semibold bg-slate-100 text-slate-600 rounded">
                          Legacy
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-semibold text-slate-900 min-w-[180px]">{col.name}</td>
                    <td className="px-4 py-3 text-slate-700 whitespace-nowrap">
                      {col.primary_admin ? (
                        <div>
                          <p className="font-medium text-slate-900">{col.primary_admin.full_name}</p>
                          <p className="font-mono text-[11px] text-slate-500">{col.primary_admin.user_id}</p>
                        </div>
                      ) : (
                        <span className="text-amber-700 font-medium">Unassigned</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-600">{col.email || '—'}</td>
                    <td className="px-4 py-3 text-slate-600 whitespace-nowrap">{col.mobile_number || '—'}</td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <div className="flex flex-col gap-0.5">
                        <span
                          className={`inline-flex w-fit px-2 py-0.5 rounded font-semibold ${
                            col.provisioning_status === 'Ready'
                              ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                              : col.provisioning_status === 'Failed'
                                ? 'bg-red-50 text-red-700 border border-red-200'
                                : 'bg-amber-50 text-amber-800 border border-amber-200'
                          }`}
                        >
                          {col.provisioning_status}
                        </span>
                        <span className="font-mono text-[10px] text-slate-400">{col.db_name}</span>
                      </div>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`px-2 py-0.5 rounded font-semibold ${
                          col.status === 'Active' && !col.is_expired
                            ? 'bg-emerald-100 text-emerald-800'
                            : 'bg-slate-200 text-slate-700'
                        }`}
                      >
                        {col.is_expired ? 'Expired' : col.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-500 whitespace-nowrap">
                      {col.created_at ? new Date(col.created_at).toLocaleDateString() : '—'}
                    </td>
                    <td className="px-4 py-3 text-slate-500 whitespace-nowrap">
                      {col.last_login_at ? new Date(col.last_login_at).toLocaleString() : 'Never'}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button
                          type="button"
                          title="View College"
                          onClick={() => setViewCollege(col)}
                          className="p-1.5 text-slate-600 hover:text-indigo-700 hover:bg-indigo-50 rounded cursor-pointer"
                        >
                          <Eye className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          title="Edit College"
                          onClick={() => openEdit(col)}
                          className="p-1.5 text-slate-600 hover:text-indigo-700 hover:bg-indigo-50 rounded cursor-pointer"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          title="Create College Admin"
                          onClick={() => setAdminTarget(col)}
                          className="p-1.5 text-slate-600 hover:text-indigo-700 hover:bg-indigo-50 rounded cursor-pointer"
                        >
                          <UserPlus className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          title="Reset Admin Password"
                          disabled={busySlug === col.slug}
                          onClick={() => handleResetPrimaryAdmin(col)}
                          className="p-1.5 text-slate-600 hover:text-amber-700 hover:bg-amber-50 rounded cursor-pointer"
                        >
                          <KeyRound className="w-3.5 h-3.5" />
                        </button>
                        {col.provisioning_status === 'Failed' && (
                          <button
                            type="button"
                            title="Retry DB Provisioning"
                            disabled={busySlug === col.slug}
                            onClick={() => handleRetryProvision(col)}
                            className="p-1.5 text-red-700 hover:bg-red-50 rounded cursor-pointer"
                          >
                            <RefreshCw className="w-3.5 h-3.5" />
                          </button>
                        )}
                        <button
                          type="button"
                          title={col.status === 'Active' ? 'Deactivate College' : 'Activate College'}
                          disabled={busySlug === col.slug}
                          onClick={() => setConfirmToggle(col)}
                          className={`p-1.5 rounded cursor-pointer ${
                            col.status === 'Active'
                              ? 'text-emerald-700 hover:bg-red-50 hover:text-red-700'
                              : 'text-slate-500 hover:bg-emerald-50 hover:text-emerald-700'
                          }`}
                        >
                          <Power className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          title="View Users"
                          onClick={() => onViewUsers(col.slug)}
                          className="p-1.5 text-slate-600 hover:text-indigo-700 hover:bg-indigo-50 rounded cursor-pointer"
                        >
                          <Users className="w-3.5 h-3.5" />
                        </button>
                        <button
                          type="button"
                          title="View Activity Logs"
                          onClick={() => onViewLogs(col.slug)}
                          className="p-1.5 text-slate-600 hover:text-indigo-700 hover:bg-indigo-50 rounded cursor-pointer"
                        >
                          <ScrollText className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="px-4 py-3 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
          <span>
            Showing {rows.length} of {total} college(s)
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="p-1.5 border border-slate-300 rounded disabled:opacity-40 cursor-pointer"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
            </button>
            <span>
              Page {page} of {totalPages}
            </span>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="p-1.5 border border-slate-300 rounded disabled:opacity-40 cursor-pointer"
            >
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* View College Modal */}
      {viewCollege && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white border border-slate-200 rounded-xl w-full max-w-lg p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">
                {viewCollege.name} ({viewCollege.code})
              </h3>
              <button type="button" onClick={() => setViewCollege(null)} className="p-1 text-slate-400 cursor-pointer">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div><span className="text-slate-500">University:</span> <p className="font-medium text-slate-900">{viewCollege.university_name || '—'}</p></div>
              <div><span className="text-slate-500">Contact Person:</span> <p className="font-medium text-slate-900">{viewCollege.contact_person || '—'}</p></div>
              <div><span className="text-slate-500">Email:</span> <p className="font-medium text-slate-900">{viewCollege.email || '—'}</p></div>
              <div><span className="text-slate-500">Mobile:</span> <p className="font-medium text-slate-900">{viewCollege.mobile_number || '—'}</p></div>
              <div className="col-span-2"><span className="text-slate-500">Location:</span> <p className="font-medium text-slate-900">{[viewCollege.address, viewCollege.city, viewCollege.state].filter(Boolean).join(', ') || '—'}</p></div>
              <div><span className="text-slate-500">Live Database:</span> <p className="font-mono font-semibold text-indigo-700">{viewCollege.db_name}</p></div>
              <div><span className="text-slate-500">DB Role:</span> <p className="font-mono text-slate-800">{viewCollege.db_role_name || '—'}</p></div>
              <div><span className="text-slate-500">Admins / Users:</span> <p className="font-semibold text-slate-900">{viewCollege.admin_count} / {viewCollege.user_count}</p></div>
              <div><span className="text-slate-500">Demo Mode:</span> <p className="font-semibold text-slate-900">{viewCollege.demo_enabled ? 'Enabled' : 'Disabled'}</p></div>
              <div><span className="text-slate-500">Access Expiry:</span> <p className="font-medium text-slate-900">{viewCollege.access_expiry_date || 'No Expiry'}</p></div>
              <div><span className="text-slate-500">Account Status:</span> <p className="font-semibold text-slate-900">{viewCollege.status}</p></div>
            </div>
            {viewCollege.provisioning_error && (
              <div className="p-3 bg-red-50 border border-red-200 rounded-lg text-xs text-red-700 flex gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{viewCollege.provisioning_error}</span>
              </div>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => {
                  const s = viewCollege.slug;
                  setViewCollege(null);
                  onViewUsers(s);
                }}
                className="px-3 py-2 text-xs font-semibold text-indigo-700 bg-indigo-50 rounded-lg cursor-pointer"
              >
                View Users
              </button>
              <button
                type="button"
                onClick={() => setViewCollege(null)}
                className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg cursor-pointer"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Edit College Modal */}
      {editCollege && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <form onSubmit={handleSaveEdit} className="bg-white border border-slate-200 rounded-xl w-full max-w-xl p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">Edit {editCollege.code}</h3>
              <button type="button" onClick={() => setEditCollege(null)} className="p-1 text-slate-400 cursor-pointer">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div className="sm:col-span-2">
                <label className="block font-medium text-slate-700 mb-1">College Name</label>
                <input
                  type="text"
                  value={editForm.college_name}
                  onChange={(e) => setEditForm({ ...editForm, college_name: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
                  required
                />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">University</label>
                <input type="text" value={editForm.university_name} onChange={(e) => setEditForm({ ...editForm, university_name: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Contact Person</label>
                <input type="text" value={editForm.contact_person} onChange={(e) => setEditForm({ ...editForm, contact_person: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Email</label>
                <input type="email" value={editForm.email} onChange={(e) => setEditForm({ ...editForm, email: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Mobile Number</label>
                <input type="text" value={editForm.mobile_number} onChange={(e) => setEditForm({ ...editForm, mobile_number: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">City</label>
                <input type="text" value={editForm.city} onChange={(e) => setEditForm({ ...editForm, city: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">State</label>
                <input type="text" value={editForm.state} onChange={(e) => setEditForm({ ...editForm, state: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Access Expiry Date</label>
                <input type="date" value={editForm.access_expiry_date} onChange={(e) => setEditForm({ ...editForm, access_expiry_date: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" />
              </div>
              <div className="flex items-end pb-2">
                <label className="inline-flex items-center gap-2 font-medium text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={editForm.enable_demo_mode}
                    onChange={(e) => setEditForm({ ...editForm, enable_demo_mode: e.target.checked })}
                  />
                  <span>Enable Demo Mode</span>
                </label>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditCollege(null)} className="px-4 py-2 text-xs font-semibold border border-slate-300 rounded-lg cursor-pointer">
                Cancel
              </button>
              <button type="submit" disabled={busySlug === editCollege.slug} className="px-4 py-2 text-xs font-semibold text-white bg-indigo-600 rounded-lg cursor-pointer">
                Save Changes
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Create College Admin Modal */}
      {adminTarget && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <form onSubmit={handleCreateAdmin} className="bg-white border border-slate-200 rounded-xl w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">Create Admin for {adminTarget.code}</h3>
              <button type="button" onClick={() => setAdminTarget(null)} className="p-1 text-slate-400 cursor-pointer">
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-slate-500">
              A strong temporary password will be auto-generated and shown once after creation.
            </p>
            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Full Name *</label>
                <input type="text" value={adminForm.full_name} onChange={(e) => setAdminForm({ ...adminForm, full_name: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" required />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">User ID *</label>
                <input type="text" value={adminForm.user_id} onChange={(e) => setAdminForm({ ...adminForm, user_id: e.target.value })} placeholder={`${adminTarget.code}002`} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm font-mono" required />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Email</label>
                <input type="email" value={adminForm.email} onChange={(e) => setAdminForm({ ...adminForm, email: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Role</label>
                <select value={adminForm.role} onChange={(e) => setAdminForm({ ...adminForm, role: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white">
                  <option value="college_admin">College Admin</option>
                  <option value="user">College User</option>
                </select>
              </div>
              <label className="inline-flex items-center gap-2 font-medium text-slate-700 cursor-pointer">
                <input type="checkbox" checked={adminForm.force_password_change} onChange={(e) => setAdminForm({ ...adminForm, force_password_change: e.target.checked })} />
                <span>Force password change on first login</span>
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setAdminTarget(null)} className="px-4 py-2 text-xs font-semibold border border-slate-300 rounded-lg cursor-pointer">
                Cancel
              </button>
              <button type="submit" disabled={busySlug === adminTarget.slug} className="px-4 py-2 text-xs font-semibold text-white bg-indigo-600 rounded-lg cursor-pointer">
                Create Account
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Activate / Deactivate Confirmation */}
      {confirmToggle && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white border border-slate-200 rounded-xl w-full max-w-md p-6 space-y-4">
            <h3 className="text-base font-bold text-slate-900">
              {confirmToggle.status === 'Active' ? 'Deactivate' : 'Activate'} {confirmToggle.name}?
            </h3>
            <p className="text-sm text-slate-600 leading-relaxed">
              {confirmToggle.status === 'Active'
                ? 'Deactivating immediately revokes all active sessions and blocks login for all users of this college. Its database and timetable records remain preserved.'
                : 'Reactivating restores access for authorized users of this college.'}
            </p>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setConfirmToggle(null)} className="px-4 py-2 text-xs font-semibold border border-slate-300 rounded-lg cursor-pointer">
                Cancel
              </button>
              <button
                type="button"
                disabled={busySlug === confirmToggle.slug}
                onClick={handleConfirmToggleStatus}
                className={`px-4 py-2 text-xs font-semibold text-white rounded-lg cursor-pointer ${
                  confirmToggle.status === 'Active' ? 'bg-red-600 hover:bg-red-700' : 'bg-emerald-600 hover:bg-emerald-700'
                }`}
              >
                {confirmToggle.status === 'Active' ? 'Deactivate College' : 'Activate College'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
