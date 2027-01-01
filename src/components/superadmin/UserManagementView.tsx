import React, { useCallback, useEffect, useState } from 'react';
import {
  Plus,
  Search,
  KeyRound,
  Lock,
  Unlock,
  Power,
  LogOut,
  Edit3,
  ChevronLeft,
  ChevronRight,
  X,
} from 'lucide-react';
import {
  superAdminApi,
  type CredentialsCardData,
  type ManagedCollege,
  type ManagedUser,
} from '../../api';

interface UserManagementViewProps {
  initialCollegeSlug?: string;
  onShowCredentials: (creds: CredentialsCardData, title?: string) => void;
  notify: (msg: string, tone?: 'info' | 'success' | 'error') => void;
}

export const UserManagementView: React.FC<UserManagementViewProps> = ({
  initialCollegeSlug = 'all',
  onShowCredentials,
  notify,
}) => {
  const [search, setSearch] = useState('');
  const [collegeFilter, setCollegeFilter] = useState(initialCollegeSlug || 'all');
  const [roleFilter, setRoleFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [page, setPage] = useState(1);

  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [colleges, setColleges] = useState<ManagedCollege[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);

  const [createOpen, setCreateOpen] = useState(false);
  const [editUser, setEditUser] = useState<ManagedUser | null>(null);

  const [createForm, setCreateForm] = useState({
    college_slug: initialCollegeSlug !== 'all' ? initialCollegeSlug : 'mssu',
    full_name: '',
    user_id: '',
    email: '',
    mobile_number: '',
    role: 'user',
    force_password_change: true,
  });

  const [editForm, setEditForm] = useState({
    college_slug: 'mssu',
    full_name: '',
    email: '',
    mobile_number: '',
    role: 'user',
  });

  useEffect(() => {
    setCollegeFilter(initialCollegeSlug || 'all');
    setPage(1);
  }, [initialCollegeSlug]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [uRes, cRes] = await Promise.all([
        superAdminApi.listUsers({
          search,
          college_slug: collegeFilter,
          role: roleFilter,
          status_filter: statusFilter,
          page,
          page_size: 12,
        }),
        superAdminApi.listColleges({ page: 1, page_size: 100 }),
      ]);
      setUsers(uRes.items);
      setTotal(uRes.total);
      setTotalPages(uRes.total_pages);
      setColleges(cRes.items);
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to load users.', 'error');
    } finally {
      setLoading(false);
    }
  }, [search, collegeFilter, roleFilter, statusFilter, page, notify]);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await superAdminApi.createUser(createForm);
      setCreateOpen(false);
      setCreateForm({ ...createForm, full_name: '', user_id: '', email: '', mobile_number: '' });
      onShowCredentials(res.credentials, 'User Account Created — Shown Only Once');
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to create user.', 'error');
    }
  };

  const openEdit = (u: ManagedUser) => {
    setEditUser(u);
    setEditForm({
      college_slug: u.college_slug,
      full_name: u.full_name,
      email: u.email,
      mobile_number: u.mobile_number,
      role: u.role,
    });
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editUser) return;
    try {
      await superAdminApi.updateUser(editUser.id, editForm);
      notify(`Updated ${editUser.user_id}.`, 'success');
      setEditUser(null);
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to update user.', 'error');
    }
  };

  const handleResetPw = async (u: ManagedUser) => {
    try {
      const res = await superAdminApi.resetUserPassword(u.id, undefined, true);
      onShowCredentials(res.credentials, `Password Reset for ${u.user_id}`);
      notify(`Password reset; ${res.revoked_sessions} session(s) revoked.`, 'success');
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Reset failed.', 'error');
    }
  };

  const handleToggleLock = async (u: ManagedUser) => {
    try {
      const res = await superAdminApi.lockUser(u.id, !u.is_locked);
      notify(`${u.user_id} ${res.is_locked ? 'locked' : 'unlocked'}.`, 'success');
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Lock update failed.', 'error');
    }
  };

  const handleToggleActive = async (u: ManagedUser) => {
    try {
      const res = await superAdminApi.setUserStatus(u.id, !u.is_active);
      notify(`${u.user_id} ${res.is_active ? 'activated' : 'deactivated'}.`, 'success');
      load();
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Status update failed.', 'error');
    }
  };

  const handleRevoke = async (u: ManagedUser) => {
    try {
      const res = await superAdminApi.revokeUserSessions(u.id);
      notify(`Revoked ${res.revoked_sessions} active session(s) for ${u.user_id}.`, 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Session revoke failed.', 'error');
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">User Management</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Create College Admins and Users, reset passwords, lock/unlock accounts, and revoke sessions.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setCreateOpen(true)}
          className="inline-flex items-center gap-1.5 px-4 py-2.5 text-xs font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 shrink-0 cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          <span>Create User / Admin</span>
        </button>
      </div>

      {/* Filters */}
      <div className="bg-white border border-slate-200 rounded-xl p-4 grid grid-cols-1 sm:grid-cols-4 gap-3">
        <div className="relative sm:col-span-1">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search user ID, name, email..."
            className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg"
          />
        </div>
        <select
          value={collegeFilter}
          onChange={(e) => {
            setCollegeFilter(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
        >
          <option value="all">All Colleges</option>
          {colleges.map((c) => (
            <option key={c.slug} value={c.slug}>
              {c.code} — {c.name}
            </option>
          ))}
        </select>
        <select
          value={roleFilter}
          onChange={(e) => {
            setRoleFilter(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
        >
          <option value="all">All Roles</option>
          <option value="college_admin">College Admin</option>
          <option value="admin">Admin (Legacy)</option>
          <option value="user">College User</option>
        </select>
        <select
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
        >
          <option value="all">All Statuses</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
          <option value="locked">Locked</option>
        </select>
      </div>

      {/* Table */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 border-b border-slate-200 text-left text-slate-600">
              <tr>
                <th className="px-4 py-3 font-semibold">User ID</th>
                <th className="px-4 py-3 font-semibold">Full Name</th>
                <th className="px-4 py-3 font-semibold">College</th>
                <th className="px-4 py-3 font-semibold">Role</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold">Last Login</th>
                <th className="px-4 py-3 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading && users.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-slate-500">Loading users...</td>
                </tr>
              ) : users.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-slate-500">No users found.</td>
                </tr>
              ) : (
                users.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-mono font-semibold text-slate-900">{u.user_id}</td>
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">{u.full_name}</p>
                      <p className="text-[11px] text-slate-500">{u.email || '—'}</p>
                    </td>
                    <td className="px-4 py-3">
                      <span className="font-mono font-semibold text-indigo-700">{u.college_code}</span>
                      <span className="ml-1.5 text-slate-500">{u.college_status !== 'Active' ? '(Inactive)' : ''}</span>
                    </td>
                    <td className="px-4 py-3 capitalize text-slate-700">{u.role.replace('_', ' ')}</td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      {u.is_locked ? (
                        <span className="px-2 py-0.5 rounded font-semibold bg-red-100 text-red-700">Locked</span>
                      ) : !u.is_active ? (
                        <span className="px-2 py-0.5 rounded font-semibold bg-slate-200 text-slate-700">Inactive</span>
                      ) : u.must_change_password ? (
                        <span className="px-2 py-0.5 rounded font-semibold bg-amber-100 text-amber-800">PW Change Due</span>
                      ) : (
                        <span className="px-2 py-0.5 rounded font-semibold bg-emerald-100 text-emerald-800">Active</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-slate-500 whitespace-nowrap">
                      {u.last_login_at ? new Date(u.last_login_at).toLocaleString() : 'Never'}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-1">
                        <button type="button" title="Edit User" onClick={() => openEdit(u)} className="p-1.5 text-slate-600 hover:text-indigo-700 hover:bg-indigo-50 rounded cursor-pointer">
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                        <button type="button" title="Reset Password" onClick={() => handleResetPw(u)} className="p-1.5 text-slate-600 hover:text-amber-700 hover:bg-amber-50 rounded cursor-pointer">
                          <KeyRound className="w-3.5 h-3.5" />
                        </button>
                        <button type="button" title={u.is_locked ? 'Unlock Account' : 'Lock Account'} onClick={() => handleToggleLock(u)} className="p-1.5 text-slate-600 hover:text-red-700 hover:bg-red-50 rounded cursor-pointer">
                          {u.is_locked ? <Unlock className="w-3.5 h-3.5" /> : <Lock className="w-3.5 h-3.5" />}
                        </button>
                        <button type="button" title={u.is_active ? 'Deactivate User' : 'Activate User'} onClick={() => handleToggleActive(u)} className="p-1.5 text-slate-600 hover:text-emerald-700 hover:bg-emerald-50 rounded cursor-pointer">
                          <Power className="w-3.5 h-3.5" />
                        </button>
                        <button type="button" title="Revoke Active Sessions" onClick={() => handleRevoke(u)} className="p-1.5 text-slate-600 hover:text-red-700 hover:bg-red-50 rounded cursor-pointer">
                          <LogOut className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <div className="px-4 py-3 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
          <span>Showing {users.length} of {total} user(s)</span>
          <div className="flex items-center gap-2">
            <button type="button" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="p-1.5 border border-slate-300 rounded disabled:opacity-40 cursor-pointer"><ChevronLeft className="w-3.5 h-3.5" /></button>
            <span>Page {page} of {totalPages}</span>
            <button type="button" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className="p-1.5 border border-slate-300 rounded disabled:opacity-40 cursor-pointer"><ChevronRight className="w-3.5 h-3.5" /></button>
          </div>
        </div>
      </div>

      {/* Create User Modal */}
      {createOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <form onSubmit={handleCreate} className="bg-white border border-slate-200 rounded-xl w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">Create College Admin / User</h3>
              <button type="button" onClick={() => setCreateOpen(false)} className="p-1 text-slate-400 cursor-pointer"><X className="w-4 h-4" /></button>
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Assign College *</label>
                <select value={createForm.college_slug} onChange={(e) => setCreateForm({ ...createForm, college_slug: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white">
                  {colleges.map((c) => (
                    <option key={c.slug} value={c.slug}>{c.code} — {c.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Full Name *</label>
                <input type="text" value={createForm.full_name} onChange={(e) => setCreateForm({ ...createForm, full_name: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" required />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">User ID *</label>
                <input type="text" value={createForm.user_id} onChange={(e) => setCreateForm({ ...createForm, user_id: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm font-mono" required />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Email</label>
                <input type="email" value={createForm.email} onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Role</label>
                <select value={createForm.role} onChange={(e) => setCreateForm({ ...createForm, role: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white">
                  <option value="college_admin">College Admin</option>
                  <option value="user">College User</option>
                </select>
              </div>
              <label className="inline-flex items-center gap-2 font-medium text-slate-700 cursor-pointer">
                <input type="checkbox" checked={createForm.force_password_change} onChange={(e) => setCreateForm({ ...createForm, force_password_change: e.target.checked })} />
                <span>Force password change on first login</span>
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setCreateOpen(false)} className="px-4 py-2 text-xs font-semibold border border-slate-300 rounded-lg cursor-pointer">Cancel</button>
              <button type="submit" className="px-4 py-2 text-xs font-semibold text-white bg-indigo-600 rounded-lg cursor-pointer">Create Account</button>
            </div>
          </form>
        </div>
      )}

      {/* Edit User Modal */}
      {editUser && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <form onSubmit={handleSaveEdit} className="bg-white border border-slate-200 rounded-xl w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">Edit User ({editUser.user_id})</h3>
              <button type="button" onClick={() => setEditUser(null)} className="p-1 text-slate-400 cursor-pointer"><X className="w-4 h-4" /></button>
            </div>
            <div className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-slate-700 mb-1">Assigned College</label>
                <select value={editForm.college_slug} onChange={(e) => setEditForm({ ...editForm, college_slug: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white">
                  {colleges.map((c) => (
                    <option key={c.slug} value={c.slug}>{c.code} — {c.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Full Name</label>
                <input type="text" value={editForm.full_name} onChange={(e) => setEditForm({ ...editForm, full_name: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" required />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Email</label>
                <input type="email" value={editForm.email} onChange={(e) => setEditForm({ ...editForm, email: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Mobile</label>
                <input type="text" value={editForm.mobile_number} onChange={(e) => setEditForm({ ...editForm, mobile_number: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm" />
              </div>
              <div>
                <label className="block font-medium text-slate-700 mb-1">Role</label>
                <select value={editForm.role} onChange={(e) => setEditForm({ ...editForm, role: e.target.value })} className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white">
                  <option value="college_admin">College Admin</option>
                  <option value="admin">Admin</option>
                  <option value="user">College User</option>
                </select>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditUser(null)} className="px-4 py-2 text-xs font-semibold border border-slate-300 rounded-lg cursor-pointer">Cancel</button>
              <button type="submit" className="px-4 py-2 text-xs font-semibold text-white bg-indigo-600 rounded-lg cursor-pointer">Save Changes</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
