/// <reference types="vite/client" />
import type {
  AppSettings,
  AuthStatus,
  CollegeSummary,
  CsvPreviewResult,
  EnvMode,
  FacultyAvailability,
  MovePreviewResult,
  OnboardingStatus,
  PrecheckResult,
  TableName,
  VersionDetail,
  VersionSummary,
} from './types';

// Configurable base URL enables reusing this exact SPA inside Tauri desktop shell later
export const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined)?.replace(/\/$/, '') || '';

// Same-origin browsers keep only non-secret handles in memory. The signed
// session stays in an HttpOnly cookie. Other API clients can still use bearer auth.
const sameOrigin = new URL(API_BASE || '/', window.location.href).origin === window.location.origin;

export async function restoreBrowserSessions() {
  if (!sameOrigin) return;
  const handles = await requestWithToken<{college_user: string | null; super_admin: string | null}>(
    '/api/auth/browser-session', null, { method: 'POST' }
  );
  setSessionToken(handles.college_user);
  setSuperAdminToken(handles.super_admin);
}

let sessionToken: string | null = null;
let superAdminToken: string | null = null;

export function setSessionToken(token: string | null) {
  sessionToken = token;
}

export function getSessionToken(): string | null {
  return sessionToken;
}

export function setSuperAdminToken(token: string | null) {
  superAdminToken = token;
}

export function getSuperAdminToken(): string | null {
  return superAdminToken;
}

async function requestWithToken<T>(
  path: string,
  token: string | null,
  init: RequestInit = {},
  timeoutMs = 20000
): Promise<T> {
  const headers = new Headers(init.headers);
  if (sameOrigin) headers.set('X-QS-Session', 'browser');
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const isUpload = init.body instanceof FormData;
  const controller = !init.signal && !isUpload ? new AbortController() : null;
  const timer = controller ? window.setTimeout(() => controller.abort(), timeoutMs) : null;
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      signal: init.signal ?? controller?.signal,
    });
    if (!res.ok) {
      let message = `Request failed (${res.status})`;
      try {
        const data = await res.json();
        if (data?.detail) message = String(data.detail);
      } catch {
        // keep fallback message
      }
      throw new Error(message);
    }
    return res.json() as Promise<T>;
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new Error('Server took too long to respond (timeout). Please check backend logs and retry.');
    }
    throw err;
  } finally {
    if (timer !== null) window.clearTimeout(timer);
  }
}

const request = <T>(path: string, init: RequestInit = {}, timeoutMs = 20000) =>
  requestWithToken<T>(path, sessionToken, init, timeoutMs);
const saRequest = <T>(path: string, init: RequestInit = {}, timeoutMs = 20000) =>
  requestWithToken<T>(path, superAdminToken, init, timeoutMs);

export const api = {
  authStatus: () => request<AuthStatus>('/api/auth/status'),
  listColleges: () => request<CollegeSummary[]>('/api/workspace/colleges'),
  authSetup: (password: string) =>
    request<{ token: string; username: string; college_slug: string; mode: EnvMode }>('/api/auth/setup', {
      method: 'POST',
      body: JSON.stringify({ password }),
    }),
  authLogin: (password: string, collegeSlug = 'mssu', username = 'admin') =>
    request<{
      token: string;
      username: string;
      college_slug: string;
      college_name: string;
      is_legacy_mssu: boolean;
      mode: EnvMode;
      demo_enabled?: boolean;
      must_change_password: boolean;
      has_completed_welcome: boolean;
    }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ password, college_slug: collegeSlug, username }),
    }),
  changePassword: (payload: { current_password?: string; new_password: string }) =>
    request<{ ok: boolean; token: string; must_change_password: boolean; has_completed_welcome: boolean }>(
      '/api/auth/change-password',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),
  authLogout: (tokenOverride?: string | null) =>
    requestWithToken<{ ok: boolean }>('/api/auth/logout', tokenOverride !== undefined ? tokenOverride : sessionToken, {
      method: 'POST',
      keepalive: true,
    }),

  switchWorkspaceMode: (mode: EnvMode, markWelcomeDone = false) =>
    request<{
      ok: boolean;
      token: string;
      college_slug: string;
      college_name: string;
      is_legacy_mssu: boolean;
      mode: EnvMode;
      db_label: string;
      has_completed_welcome: boolean;
      onboarding_skipped: boolean;
      demo_initialized: boolean;
    }>(
      '/api/workspace/mode',
      {
        method: 'POST',
        body: JSON.stringify({ mode, mark_welcome_done: markWelcomeDone }),
      },
      60000
    ),
  resetDemoData: () =>
    request<{ ok: boolean; college_slug: string; mode: EnvMode; message: string; summary: Record<string, number> }>(
      '/api/workspace/demo/reset',
      { method: 'POST' },
      60000
    ),
  getOnboarding: () => request<OnboardingStatus>('/api/workspace/onboarding'),
  setOnboardingSkipped: (skipped: boolean) =>
    request<OnboardingStatus>('/api/workspace/onboarding/skip', {
      method: 'POST',
      body: JSON.stringify({ skipped }),
    }),
  markAvailabilityReviewed: () =>
    request<OnboardingStatus>('/api/workspace/onboarding/review-availability', {
      method: 'POST',
    }),

  getTable: (table: TableName) => request<Record<string, unknown>[]>(`/api/data/${table}`),
  createRow: (table: TableName, row: Record<string, unknown>) =>
    request<{ ok: boolean; rows: Record<string, unknown>[] }>(`/api/data/${table}`, {
      method: 'POST',
      body: JSON.stringify(row),
    }),
  updateRow: (table: TableName, row: Record<string, unknown>) =>
    request<{ ok: boolean; rows: Record<string, unknown>[] }>(`/api/data/${table}`, {
      method: 'PUT',
      body: JSON.stringify(row),
    }),
  deleteRow: (table: TableName, params: Record<string, string>) => {
    const qs = new URLSearchParams(params).toString();
    return request<{ ok: boolean; rows: Record<string, unknown>[] }>(`/api/data/${table}?${qs}`, {
      method: 'DELETE',
    });
  },

  previewCsv: (table: TableName, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<CsvPreviewResult>(`/api/upload/${table}/preview`, { method: 'POST', body: fd });
  },
  uploadCsv: (table: TableName, file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{ ok: boolean; imported: number; skipped: number; warnings: string[]; rows: Record<string, unknown>[] }>(
      `/api/upload/${table}`,
      { method: 'POST', body: fd }
    );
  },
  sampleCsvUrl: (table: TableName) => `${API_BASE}/api/samples/${table}`,

  getPrecheck: () => request<PrecheckResult>('/api/precheck'),
  getSettings: () => request<AppSettings>('/api/settings'),
  saveSettings: (settings: AppSettings) =>
    request<AppSettings>('/api/settings', {
      method: 'PUT',
      body: JSON.stringify(settings),
    }),

  startSolver: (mode: 'compact' | 'flexible', label: string) =>
    request<{ job_id: string; status: string }>('/api/solver/start', {
      method: 'POST',
      body: JSON.stringify({ mode, label: label || undefined }),
    }),
  cancelSolver: (jobId: string) =>
    request<{ ok: boolean }>(`/api/solver/cancel/${jobId}`, { method: 'POST' }),
  stopAndSaveSolver: (jobId: string) =>
    request<{ ok: boolean }>(`/api/solver/stop-and-save/${jobId}`, { method: 'POST' }),
  solverStreamUrl: (jobId: string) =>
    `${API_BASE}/api/solver/stream/${jobId}?token=${encodeURIComponent(sessionToken || '')}`,

  listVersions: () => request<VersionSummary[]>('/api/versions'),
  getVersion: (id: number) => request<VersionDetail>(`/api/versions/${id}`),
  updateVersion: (id: number, patch: { label?: string; status?: 'Draft' | 'Published' }) =>
    request<VersionSummary>(`/api/versions/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  deleteVersion: (id: number) =>
    request<{ ok: boolean }>(`/api/versions/${id}`, { method: 'DELETE' }),
  restoreVersionSettings: (id: number) =>
    request<{ ok: boolean; settings: AppSettings }>(`/api/versions/${id}/restore`, { method: 'POST' }),
  saveFacultyAvailability: (facultyId: string, availability: FacultyAvailability) =>
    request<{ ok: boolean; faculty_id: string; availability: FacultyAvailability; rows: Record<string, unknown>[] }>(
      `/api/faculty/${encodeURIComponent(facultyId)}/availability`,
      { method: 'PUT', body: JSON.stringify(availability) }
    ),

  previewMove: (
    versionId: number,
    payload: {
      assignment_id: number;
      target_day: number;
      target_slot: number;
      view_kind: 'course' | 'faculty' | 'lab';
      entity_id: string;
    }
  ) =>
    request<MovePreviewResult>(`/api/versions/${versionId}/move-preview`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  applyMove: (
    versionId: number,
    payload: {
      assignment_id: number;
      target_day: number;
      target_slot: number;
      view_kind: 'course' | 'faculty' | 'lab';
      entity_id: string;
      force?: boolean;
    }
  ) =>
    request<{ ok: boolean; check: MovePreviewResult }>(`/api/versions/${versionId}/move`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  exportExcelUrl: (versionId: number, kind: 'course' | 'faculty' | 'lab') =>
    `${API_BASE}/api/versions/${versionId}/export/${kind}?token=${encodeURIComponent(sessionToken || '')}`,
};

export interface SuperAdminLoginResp {
  token: string;
  user_id: string;
  full_name: string;
  email: string;
  role: 'super_admin';
  last_login_at: string | null;
}

export interface CredentialsCardData {
  college_name: string;
  college_code: string;
  user_id: string;
  temporary_password: string;
  login_path: string;
  force_password_change: boolean;
}

export interface ManagedCollege {
  id: number;
  slug: string;
  code: string;
  name: string;
  university_name: string;
  address: string;
  city: string;
  state: string;
  email: string;
  mobile_number: string;
  contact_person: string;
  status: 'Active' | 'Inactive';
  is_expired: boolean;
  provisioning_status: 'Ready' | 'Pending' | 'Failed';
  provisioning_error: string | null;
  db_name: string;
  db_role_name: string;
  demo_enabled: boolean;
  demo_initialized: boolean;
  access_expiry_date: string | null;
  is_legacy_mssu: boolean;
  primary_admin: {
    id: number;
    user_id: string;
    full_name: string;
    email: string;
    is_active: boolean;
    is_locked: boolean;
  } | null;
  admin_count: number;
  user_count: number;
  created_at: string | null;
  last_login_at: string | null;
}

export interface ManagedUser {
  id: number;
  college_id: number;
  college_slug: string;
  college_code: string;
  college_name: string;
  college_status: string;
  user_id: string;
  full_name: string;
  email: string;
  mobile_number: string;
  role: 'college_admin' | 'admin' | 'user';
  must_change_password: boolean;
  is_active: boolean;
  is_locked: boolean;
  created_at: string | null;
  last_login_at: string | null;
}

export interface AuditLogRow {
  id: number;
  actor_type: string;
  actor_label: string;
  college_slug: string | null;
  action: string;
  target_type: string;
  target_id: string;
  status: string;
  details: Record<string, unknown>;
  ip_address: string;
  created_at: string | null;
}

export interface DatabaseRow {
  college_slug: string;
  college_code: string;
  college_name: string;
  college_status: string;
  provisioning_status: string;
  provisioning_error?: string | null;
  mode: 'live' | 'demo';
  db_name: string;
  db_role: string;
  engine: string;
  status: string;
  connected: boolean;
  size_kb: number | null;
  counts: Record<string, number>;
  is_legacy_mssu: boolean;
  error?: string;
}

export interface ActiveSessionRow {
  id: number;
  subject_type: string;
  user_label: string;
  college_slug: string | null;
  role: string;
  mode: string;
  ip_address: string;
  created_at: string | null;
  last_seen_at: string | null;
  expires_at: string | null;
}

export interface PlatformSettingsData {
  platform_name: string;
  support_email: string;
  default_session_hours: number;
  allow_demo_by_default: boolean;
  password_min_length: number;
  max_failed_logins: number;
  lockout_seconds: number;
  maintenance_mode: boolean;
  updated_at?: string | null;
  database_engine?: string;
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface SuperAdminDashboardData {
  stats: {
    total_colleges: number;
    active_colleges: number;
    inactive_colleges: number;
    total_college_admins: number;
    total_users: number;
    active_sessions: number;
  };
  database_summary: {
    engine: string;
    ready_databases: number;
    failed_databases: number;
    demo_enabled_colleges: number;
  };
  recent_logs: AuditLogRow[];
}

export const superAdminApi = {
  login: (userId: string, password: string) =>
    saRequest<SuperAdminLoginResp>('/api/super-admin/auth/login', {
      method: 'POST',
      body: JSON.stringify({ user_id: userId, password }),
    }),
  logout: (tokenOverride?: string | null) =>
    requestWithToken<{ ok: boolean }>(
      '/api/super-admin/auth/logout',
      tokenOverride !== undefined ? tokenOverride : superAdminToken,
      { method: 'POST', keepalive: true }
    ),
  me: () =>
    saRequest<{
      id: number;
      user_id: string;
      full_name: string;
      email: string;
      role: string;
      last_login_at: string | null;
      created_at: string | null;
    }>('/api/super-admin/auth/me'),
  updateProfile: (fullName: string, email: string) =>
    saRequest<{ id: number; user_id: string; full_name: string; email: string; last_login_at: string | null }>(
      '/api/super-admin/profile',
      { method: 'PUT', body: JSON.stringify({ full_name: fullName, email }) }
    ),
  changePassword: (currentPassword: string, newPassword: string) =>
    saRequest<{ ok: boolean }>('/api/super-admin/profile/change-password', {
      method: 'POST',
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),
  dashboard: () => saRequest<SuperAdminDashboardData>('/api/super-admin/dashboard'),
  generatePassword: (length = 14) =>
    saRequest<{ password: string }>('/api/super-admin/utils/generate-password', {
      method: 'POST',
      body: JSON.stringify({ length }),
    }),

  listColleges: (params: { search?: string; status_filter?: string; page?: number; page_size?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set('search', params.search);
    if (params.status_filter) qs.set('status_filter', params.status_filter);
    qs.set('page', String(params.page || 1));
    qs.set('page_size', String(params.page_size || 10));
    return saRequest<Paginated<ManagedCollege>>(`/api/super-admin/colleges?${qs.toString()}`);
  },
  getCollege: (slug: string) =>
    saRequest<ManagedCollege & { users: ManagedUser[]; databases: { live: DatabaseRow; demo: DatabaseRow | null } }>(
      `/api/super-admin/colleges/${encodeURIComponent(slug)}`
    ),
  createCollege: (payload: Record<string, unknown>) =>
    saRequest<{ ok: boolean; college: Record<string, unknown>; credentials: CredentialsCardData }>(
      '/api/super-admin/colleges',
      { method: 'POST', body: JSON.stringify(payload) },
      60000
    ),
  updateCollege: (slug: string, payload: Record<string, unknown>) =>
    saRequest<ManagedCollege>(`/api/super-admin/colleges/${encodeURIComponent(slug)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  setCollegeStatus: (slug: string, status: 'Active' | 'Inactive') =>
    saRequest<{ ok: boolean; status: string; revoked_sessions: number }>(
      `/api/super-admin/colleges/${encodeURIComponent(slug)}/status`,
      { method: 'POST', body: JSON.stringify({ status }) }
    ),
  retryProvision: (slug: string) =>
    saRequest<{ ok: boolean; summary: Record<string, unknown> }>(
      `/api/super-admin/colleges/${encodeURIComponent(slug)}/retry-provision`,
      { method: 'POST' },
      60000
    ),
  createCollegeAdmin: (slug: string, payload: Record<string, unknown>) =>
    saRequest<{ ok: boolean; user: ManagedUser; credentials: CredentialsCardData }>(
      `/api/super-admin/colleges/${encodeURIComponent(slug)}/admins`,
      { method: 'POST', body: JSON.stringify(payload) }
    ),
  testCollegeDb: (slug: string) =>
    saRequest<{ live: DatabaseRow; demo: DatabaseRow | null }>(
      `/api/super-admin/colleges/${encodeURIComponent(slug)}/test-db`,
      { method: 'POST' }
    ),

  listUsers: (
    params: { search?: string; college_slug?: string; role?: string; status_filter?: string; page?: number; page_size?: number } = {}
  ) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set('search', params.search);
    if (params.college_slug) qs.set('college_slug', params.college_slug);
    if (params.role) qs.set('role', params.role);
    if (params.status_filter) qs.set('status_filter', params.status_filter);
    qs.set('page', String(params.page || 1));
    qs.set('page_size', String(params.page_size || 12));
    return saRequest<Paginated<ManagedUser>>(`/api/super-admin/users?${qs.toString()}`);
  },
  createUser: (payload: Record<string, unknown>) =>
    saRequest<{ ok: boolean; user: ManagedUser; credentials: CredentialsCardData }>('/api/super-admin/users', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateUser: (userId: number, payload: Record<string, unknown>) =>
    saRequest<ManagedUser>(`/api/super-admin/users/${userId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  resetUserPassword: (userId: number, tempPassword?: string, forcePasswordChange = true) =>
    saRequest<{ ok: boolean; credentials: CredentialsCardData; revoked_sessions: number }>(
      `/api/super-admin/users/${userId}/reset-password`,
      {
        method: 'POST',
        body: JSON.stringify({ temp_password: tempPassword || undefined, force_password_change: forcePasswordChange }),
      }
    ),
  lockUser: (userId: number, locked: boolean) =>
    saRequest<{ ok: boolean; is_locked: boolean; revoked_sessions: number }>(
      `/api/super-admin/users/${userId}/lock`,
      { method: 'POST', body: JSON.stringify({ value: locked }) }
    ),
  setUserStatus: (userId: number, active: boolean) =>
    saRequest<{ ok: boolean; is_active: boolean; revoked_sessions: number }>(
      `/api/super-admin/users/${userId}/status`,
      { method: 'POST', body: JSON.stringify({ value: active }) }
    ),
  revokeUserSessions: (userId: number) =>
    saRequest<{ ok: boolean; revoked_sessions: number }>(`/api/super-admin/users/${userId}/revoke-sessions`, {
      method: 'POST',
    }),

  listDatabases: () => saRequest<{ engine: string; databases: DatabaseRow[] }>('/api/super-admin/databases'),
  verifyDatabase: (slug: string) =>
    saRequest<{ live: DatabaseRow; demo: DatabaseRow | null }>(
      `/api/super-admin/databases/${encodeURIComponent(slug)}/verify`,
      { method: 'POST' }
    ),
  resetCollegeDemo: (slug: string) =>
    saRequest<{ ok: boolean; college_slug: string; summary: Record<string, number> }>(
      `/api/super-admin/databases/${encodeURIComponent(slug)}/reset-demo`,
      { method: 'POST' },
      60000
    ),

  listSessions: () => saRequest<{ items: ActiveSessionRow[]; total: number }>('/api/super-admin/sessions'),
  revokeSession: (sessionId: number) =>
    saRequest<{ ok: boolean }>(`/api/super-admin/sessions/${sessionId}/revoke`, { method: 'POST' }),

  listLogs: (params: { search?: string; college_slug?: string; action?: string; page?: number; page_size?: number } = {}) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set('search', params.search);
    if (params.college_slug) qs.set('college_slug', params.college_slug);
    if (params.action) qs.set('action', params.action);
    qs.set('page', String(params.page || 1));
    qs.set('page_size', String(params.page_size || 20));
    return saRequest<Paginated<AuditLogRow>>(`/api/super-admin/logs?${qs.toString()}`);
  },

  getSettings: () => saRequest<PlatformSettingsData>('/api/super-admin/settings'),
  saveSettings: (payload: PlatformSettingsData) =>
    saRequest<PlatformSettingsData & { ok: boolean }>('/api/super-admin/settings', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
};
