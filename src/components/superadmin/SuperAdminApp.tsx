import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  LayoutDashboard,
  Building2,
  Users,
  Database,
  ScrollText,
  Settings,
  UserCircle,
  LogOut,
  Menu,
  X,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-react';
import {
  getSuperAdminToken,
  setSuperAdminToken,
  superAdminApi,
  type CredentialsCardData,
} from '../../api';
import { BrandLogo } from '../BrandLogo';
import { SuperAdminDashboardView } from './SuperAdminDashboardView';
import { CollegeManagementView } from './CollegeManagementView';
import { UserManagementView } from './UserManagementView';
import { DatabaseManagementView } from './DatabaseManagementView';
import { ActivityLogsView } from './ActivityLogsView';
import { SystemSettingsView } from './SystemSettingsView';
import { MyProfileView } from './MyProfileView';
import { CreateCollegeModal } from './CreateCollegeModal';
import { CredentialsModal } from './CredentialsModal';

type SATab = 'dashboard' | 'colleges' | 'users' | 'databases' | 'logs' | 'settings' | 'profile';

const NAV_ITEMS: { id: SATab; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { id: 'colleges', label: 'College Management', icon: Building2 },
  { id: 'users', label: 'User Management', icon: Users },
  { id: 'databases', label: 'Database Management', icon: Database },
  { id: 'logs', label: 'Activity Logs', icon: ScrollText },
  { id: 'settings', label: 'System Settings', icon: Settings },
  { id: 'profile', label: 'My Profile', icon: UserCircle },
];

interface SuperAdminAppProps {
  onLoggedOut: () => void;
}

export const SuperAdminApp: React.FC<SuperAdminAppProps> = ({ onLoggedOut }) => {
  const [tab, setTab] = useState<SATab>('dashboard');
  const [mobileOpen, setMobileOpen] = useState(false);
  const [sidebarHidden, setSidebarHidden] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem('qs_sa_sidebar_hidden') === '1';
    } catch {
      return false;
    }
  });
  const [adminName, setAdminName] = useState('Super Admin');
  const [adminUserId, setAdminUserId] = useState('');
  const [authReady, setAuthReady] = useState(false);

  const toggleSidebar = useCallback(() => {
    setSidebarHidden((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem('qs_sa_sidebar_hidden', next ? '1' : '0');
      } catch {
        // ignore storage errors
      }
      return next;
    });
  }, []);

  const [createCollegeOpen, setCreateCollegeOpen] = useState(false);
  const [credentialsModal, setCredentialsModal] = useState<{ title?: string; data: CredentialsCardData } | null>(null);
  const [usersCollegeFilter, setUsersCollegeFilter] = useState('all');
  const [logsCollegeFilter, setLogsCollegeFilter] = useState('all');
  const [refreshTick, setRefreshTick] = useState(0);

  const [toast, setToast] = useState<{ msg: string; tone: 'info' | 'success' | 'error' } | null>(null);

  const notify = useCallback((msg: string, tone: 'info' | 'success' | 'error' = 'info') => {
    setToast({ msg, tone });
    window.setTimeout(() => {
      setToast((prev) => (prev?.msg === msg ? null : prev));
    }, 4500);
  }, []);

  const onLoggedOutRef = useRef(onLoggedOut);
  useEffect(() => {
    onLoggedOutRef.current = onLoggedOut;
  }, [onLoggedOut]);

  useEffect(() => {
    let active = true;
    superAdminApi
      .me()
      .then((me) => {
        if (!active) return;
        setAdminName(me.full_name || me.user_id);
        setAdminUserId(me.user_id);
        setAuthReady(true);
      })
      .catch(() => {
        if (!active) return;
        setSuperAdminToken(null);
        onLoggedOutRef.current();
      });
    return () => {
      active = false;
    };
  }, []);

  const handleLogout = async () => {
    const token = getSuperAdminToken();
    try {
      if (token) await superAdminApi.logout(token);
    } catch {
      notify('Logout failed. Reload and retry before leaving this device.', 'error');
      return;
    }
    setSuperAdminToken(null);
    onLoggedOutRef.current();
  };

  if (!authReady) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center">
        <div className="w-8 h-8 border-2 border-indigo-600 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <div className="h-screen w-screen overflow-hidden bg-slate-50 flex">
      {/* Desktop Sidebar (Hideable for full-screen ERP view) */}
      {!sidebarHidden && (
        <aside className="hidden lg:flex lg:flex-col lg:w-56 h-screen bg-slate-900 text-slate-200 shrink-0">
          <div className="h-12 px-2.5 border-b border-slate-800 flex items-center justify-between gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setTab('dashboard')}
              className="bg-white rounded px-2 py-1 flex items-center min-w-0 cursor-pointer"
              title="Quantum Schedulers — Super Admin"
            >
              <BrandLogo variant="full" className="h-5 w-auto" />
            </button>
            <button
              type="button"
              onClick={toggleSidebar}
              title="Hide sidebar"
              aria-label="Hide sidebar"
              className="p-1.5 text-slate-400 hover:text-white hover:bg-slate-800 rounded-md transition-colors shrink-0 cursor-pointer"
            >
              <PanelLeftClose className="w-4 h-4" />
            </button>
          </div>

          <nav className="flex-1 overflow-y-auto p-2 space-y-0.5">
            {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => {
                  setTab(id);
                  if (id === 'users') setUsersCollegeFilter('all');
                  if (id === 'logs') setLogsCollegeFilter('all');
                }}
                className={`w-full flex items-center gap-2.5 px-2.5 py-2 text-[13px] font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  tab === id
                    ? 'bg-indigo-600 text-white font-semibold'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{label}</span>
              </button>
            ))}
          </nav>

          <div className="p-2 border-t border-slate-800 space-y-1 shrink-0">
            <div className="px-2.5 py-1">
              <p className="text-xs font-semibold text-white truncate">{adminName}</p>
              <p className="text-[11px] font-mono text-slate-400 truncate">{adminUserId}</p>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              className="w-full flex items-center gap-2.5 px-2.5 py-1.5 text-[13px] font-medium text-slate-300 hover:bg-red-950 hover:text-red-200 rounded-md transition-colors cursor-pointer"
            >
              <LogOut className="w-4 h-4 shrink-0" />
              <span>Logout</span>
            </button>
          </div>
        </aside>
      )}

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-64 bg-slate-900 text-slate-200 flex flex-col h-full">
            <div className="h-12 px-3 border-b border-slate-800 flex items-center justify-between">
              <div className="bg-white rounded px-2 py-1 flex items-center">
                <BrandLogo variant="full" className="h-5 w-auto" />
              </div>
              <button type="button" onClick={() => setMobileOpen(false)} aria-label="Close menu" className="p-1.5 text-slate-400 cursor-pointer">
                <X className="w-4 h-4" />
              </button>
            </div>
            <nav className="flex-1 overflow-y-auto p-2 space-y-0.5">
              {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => {
                    setTab(id);
                    setMobileOpen(false);
                  }}
                  className={`w-full flex items-center gap-2.5 px-2.5 py-2 text-[13px] font-medium rounded-md ${
                    tab === id ? 'bg-indigo-600 text-white' : 'text-slate-300'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{label}</span>
                </button>
              ))}
            </nav>
            <div className="p-2 border-t border-slate-800">
              <button type="button" onClick={handleLogout} className="w-full flex items-center gap-2.5 px-2.5 py-1.5 text-[13px] text-slate-300 cursor-pointer">
                <LogOut className="w-4 h-4" />
                <span>Logout</span>
              </button>
            </div>
          </div>
          <div className="flex-1 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Column: Frozen Header + Full-Width Scrollable Content */}
      <div className="flex-1 flex flex-col min-w-0 h-screen overflow-hidden">
        <header className="sticky top-0 z-30 h-12 bg-white border-b border-slate-200 px-3 lg:px-4 flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <button type="button" onClick={() => setMobileOpen(true)} aria-label="Open menu" className="lg:hidden p-1.5 -ml-1 text-slate-600 hover:bg-slate-100 rounded-md cursor-pointer">
              <Menu className="w-4 h-4" />
            </button>
            {sidebarHidden && (
              <>
                <button
                  type="button"
                  onClick={toggleSidebar}
                  title="Show sidebar"
                  aria-label="Show sidebar"
                  className="hidden lg:inline-flex items-center justify-center p-1.5 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-md transition-colors cursor-pointer shrink-0"
                >
                  <PanelLeftOpen className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setTab('dashboard')}
                  className="hidden lg:inline-flex items-center shrink-0 cursor-pointer"
                  title="Quantum Schedulers — Super Admin"
                >
                  <BrandLogo variant="icon" className="h-6 w-6" />
                </button>
                <span className="hidden lg:inline text-slate-300 shrink-0">/</span>
              </>
            )}
            <div className="text-[13px] text-slate-500 flex items-center gap-1.5 truncate">
              <span>Platform</span>
              <span className="text-slate-300">/</span>
              <span className="font-semibold text-slate-900 whitespace-nowrap">
                {NAV_ITEMS.find((i) => i.id === tab)?.label}
              </span>
              <span className="hidden sm:inline text-slate-300">·</span>
              <span className="hidden sm:inline text-xs font-medium text-indigo-700 whitespace-nowrap">Super Admin</span>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setCreateCollegeOpen(true)}
              className="px-3 py-1.5 text-xs font-semibold text-white bg-indigo-600 rounded-md hover:bg-indigo-700 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              + New College
            </button>
            {sidebarHidden && (
              <button
                type="button"
                onClick={handleLogout}
                title="Logout"
                aria-label="Logout"
                className="hidden lg:inline-flex items-center justify-center p-1.5 text-slate-500 hover:text-red-700 hover:bg-red-50 rounded-md transition-colors cursor-pointer shrink-0"
              >
                <LogOut className="w-4 h-4" />
              </button>
            )}
          </div>
        </header>

        <main className="flex-1 overflow-y-auto overflow-x-hidden w-full px-3 py-3 lg:px-4 lg:py-3.5">
          {tab === 'dashboard' && (
            <SuperAdminDashboardView
              onOpenCreateCollege={() => setCreateCollegeOpen(true)}
              onNavigate={(next) => setTab(next)}
            />
          )}
          {tab === 'colleges' && (
            <CollegeManagementView
              onOpenCreateCollege={() => setCreateCollegeOpen(true)}
              onShowCredentials={(data, title) => setCredentialsModal({ data, title })}
              onViewUsers={(slug) => {
                setUsersCollegeFilter(slug);
                setTab('users');
              }}
              onViewLogs={(slug) => {
                setLogsCollegeFilter(slug);
                setTab('logs');
              }}
              notify={notify}
              refreshTick={refreshTick}
            />
          )}
          {tab === 'users' && (
            <UserManagementView
              initialCollegeSlug={usersCollegeFilter}
              onShowCredentials={(data, title) => setCredentialsModal({ data, title })}
              notify={notify}
            />
          )}
          {tab === 'databases' && <DatabaseManagementView notify={notify} />}
          {tab === 'logs' && <ActivityLogsView initialCollegeSlug={logsCollegeFilter} notify={notify} />}
          {tab === 'settings' && <SystemSettingsView notify={notify} />}
          {tab === 'profile' && (
            <MyProfileView
              notify={notify}
              onProfileUpdated={(name) => setAdminName(name)}
            />
          )}
        </main>
      </div>

      {createCollegeOpen && (
        <CreateCollegeModal
          onClose={() => setCreateCollegeOpen(false)}
          onCreated={(creds) => {
            setCreateCollegeOpen(false);
            setCredentialsModal({
              title: 'College Provisioned — Credentials Shown Only Once',
              data: creds,
            });
            setRefreshTick((n) => n + 1);
            notify(`College ${creds.college_code} provisioned successfully.`, 'success');
          }}
        />
      )}

      {credentialsModal && (
        <CredentialsModal
          title={credentialsModal.title}
          credentials={credentialsModal.data}
          onClose={() => setCredentialsModal(null)}
        />
      )}

      {toast && (
        <div
          className={`fixed bottom-5 right-5 z-50 px-4 py-3 rounded-lg border text-sm font-medium shadow-lg max-w-sm ${
            toast.tone === 'success'
              ? 'bg-emerald-900 text-white border-emerald-800'
              : toast.tone === 'error'
                ? 'bg-red-900 text-white border-red-800'
                : 'bg-slate-900 text-white border-slate-800'
          }`}
        >
          {toast.msg}
        </div>
      )}
    </div>
  );
};
