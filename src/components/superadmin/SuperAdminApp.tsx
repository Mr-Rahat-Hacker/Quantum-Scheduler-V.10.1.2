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
  ShieldCheck,
  Menu,
  X,
} from 'lucide-react';
import {
  getSuperAdminToken,
  setSuperAdminToken,
  superAdminApi,
  type CredentialsCardData,
} from '../../api';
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
  const [adminName, setAdminName] = useState('Super Admin');
  const [adminUserId, setAdminUserId] = useState('');
  const [authReady, setAuthReady] = useState(false);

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

  const handleLogout = () => {
    const token = getSuperAdminToken();
    setSuperAdminToken(null);
    onLoggedOutRef.current();
    if (token) {
      void superAdminApi.logout(token).catch(() => {
        // ignore background revoke network errors
      });
    }
  };

  if (!authReady) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center">
        <div className="w-8 h-8 border-2 border-indigo-600 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:flex-col lg:w-64 bg-slate-900 text-slate-200 shrink-0">
        <div className="h-16 px-5 border-b border-slate-800 flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-indigo-600 text-white flex items-center justify-center shrink-0">
            <ShieldCheck className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <p className="text-sm font-bold text-white leading-tight truncate">Quantum Scheduler</p>
            <p className="text-[11px] text-slate-400 truncate">Super Admin Console</p>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => {
                setTab(id);
                if (id === 'users') setUsersCollegeFilter('all');
                if (id === 'logs') setLogsCollegeFilter('all');
              }}
              className={`w-full flex items-center gap-2.5 px-3 py-2 text-sm font-medium rounded-lg transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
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

        <div className="p-3 border-t border-slate-800 space-y-2">
          <div className="px-3 py-1.5">
            <p className="text-xs font-semibold text-white truncate">{adminName}</p>
            <p className="text-[11px] font-mono text-slate-400 truncate">{adminUserId}</p>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center gap-2.5 px-3 py-2 text-sm font-medium text-slate-300 hover:bg-red-950 hover:text-red-200 rounded-lg transition-colors cursor-pointer"
          >
            <LogOut className="w-4 h-4 shrink-0" />
            <span>Logout</span>
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-64 bg-slate-900 text-slate-200 flex flex-col">
            <div className="h-16 px-5 border-b border-slate-800 flex items-center justify-between">
              <span className="text-sm font-bold text-white">Super Admin</span>
              <button type="button" onClick={() => setMobileOpen(false)} className="p-1 text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>
            <nav className="flex-1 p-3 space-y-1">
              {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => {
                    setTab(id);
                    setMobileOpen(false);
                  }}
                  className={`w-full flex items-center gap-2.5 px-3 py-2 text-sm font-medium rounded-lg ${
                    tab === id ? 'bg-indigo-600 text-white' : 'text-slate-300'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{label}</span>
                </button>
              ))}
            </nav>
            <div className="p-3 border-t border-slate-800">
              <button type="button" onClick={handleLogout} className="w-full flex items-center gap-2.5 px-3 py-2 text-sm text-slate-300">
                <LogOut className="w-4 h-4" />
                <span>Logout</span>
              </button>
            </div>
          </div>
          <div className="flex-1 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-slate-200 px-4 lg:px-8 flex items-center justify-between gap-4 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <button type="button" onClick={() => setMobileOpen(true)} className="lg:hidden p-2 -ml-2 text-slate-600">
              <Menu className="w-5 h-5" />
            </button>
            <div className="text-sm text-slate-500 flex items-center gap-2 truncate">
              <span>Platform</span>
              <span className="text-slate-300">/</span>
              <span className="font-semibold text-slate-900">
                {NAV_ITEMS.find((i) => i.id === tab)?.label}
              </span>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <span className="hidden sm:inline-flex px-2.5 py-1 text-[11px] font-bold bg-indigo-50 text-indigo-800 border border-indigo-200 rounded">
              SUPER ADMIN
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-8 max-w-7xl w-full mx-auto">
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
