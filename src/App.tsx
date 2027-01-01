import React, { useCallback, useEffect, useState } from 'react';
import {
  LayoutDashboard,
  Table2,
  SlidersHorizontal,
  PlayCircle,
  CalendarRange,
  History,
  LogOut,
  Menu,
  X,
  RotateCcw,
  AlertTriangle,
  ArrowRightLeft,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-react';
import { api, getSessionToken, getSuperAdminToken, setSessionToken } from './api';
import type {
  AuthStatus,
  EnvMode,
  NavSection,
  OnboardingStatus,
  PrecheckResult,
  TableName,
  VersionSummary,
} from './types';
import { AuthGate } from './components/AuthGate';
import { BrandLogo } from './components/BrandLogo';
import { SuperAdminLogin } from './components/superadmin/SuperAdminLogin';
import { SuperAdminApp } from './components/superadmin/SuperAdminApp';
import { ForcePasswordChangeScreen } from './components/ForcePasswordChangeScreen';
import { WelcomeScreen } from './components/WelcomeScreen';
import { OverviewView } from './components/OverviewView';
import { DataTablesView } from './components/DataTablesView';
import { SettingsView } from './components/SettingsView';
import { GeneratorView } from './components/GeneratorView';
import { TimetablePreviewView } from './components/TimetablePreviewView';
import { VersionsView } from './components/VersionsView';

const NAV_ITEMS: { id: NavSection; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'data', label: 'Data Tables', icon: Table2 },
  { id: 'settings', label: 'Settings', icon: SlidersHorizontal },
  { id: 'generator', label: 'Generator', icon: PlayCircle },
  { id: 'timetables', label: 'Timetables', icon: CalendarRange },
  { id: 'versions', label: 'Versions', icon: History },
];

const SECTION_TITLES: Record<NavSection, string> = {
  overview: 'Overview',
  data: 'Data Tables',
  settings: 'Settings',
  generator: 'Generator',
  timetables: 'Timetables',
  versions: 'Versions',
};

const EMPTY_AUTH: AuthStatus = {
  auth_enabled: true,
  configured: true,
  env_managed: false,
  authenticated: false,
  username: null,
  college_slug: 'mssu',
  college_name: 'MSSU',
  is_legacy_mssu: true,
  role: 'admin',
  mode: 'live',
  db_label: 'quantum_mssu',
  must_change_password: false,
  has_completed_welcome: true,
  onboarding_skipped: false,
  demo_initialized: false,
  demo_enabled: true,
};

export default function App() {
  const [pathname, setPathname] = useState<string>(() => window.location.pathname || '/');
  const [auth, setAuth] = useState<AuthStatus | null>(null);
  const [backendError, setBackendError] = useState<string | null>(null);
  const [section, setSection] = useState<NavSection>('overview');
  const [dataTab, setDataTab] = useState<TableName | undefined>(undefined);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [sidebarHidden, setSidebarHidden] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem('qs_sidebar_hidden') === '1';
    } catch {
      return false;
    }
  });

  const toggleSidebar = useCallback(() => {
    setSidebarHidden((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem('qs_sidebar_hidden', next ? '1' : '0');
      } catch {
        // ignore storage errors
      }
      return next;
    });
  }, []);

  const navigatePath = useCallback((nextPath: string, replace = false) => {
    if (window.location.pathname !== nextPath) {
      if (replace) {
        window.history.replaceState({}, '', nextPath);
      } else {
        window.history.pushState({}, '', nextPath);
      }
    }
    setPathname(nextPath);
  }, []);

  useEffect(() => {
    const onPop = () => setPathname(window.location.pathname || '/');
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  const [precheck, setPrecheck] = useState<PrecheckResult | null>(null);
  const [versions, setVersions] = useState<VersionSummary[]>([]);
  const [onboarding, setOnboarding] = useState<OnboardingStatus | null>(null);
  const [selectedVersionId, setSelectedVersionId] = useState<number | null>(null);
  const [loadingWorkspace, setLoadingWorkspace] = useState(false);

  // Incremented on mode switch / demo reset to guarantee all child component state clears cleanly
  const [workspaceEpoch, setWorkspaceEpoch] = useState(0);
  const [switchingMode, setSwitchingMode] = useState(false);
  const [resetModalOpen, setResetModalOpen] = useState(false);
  const [resettingDemo, setResettingDemo] = useState(false);

  const [toast, setToast] = useState<{ msg: string; tone: 'info' | 'success' | 'error' } | null>(null);

  const notify = useCallback((msg: string, tone: 'info' | 'success' | 'error' = 'info') => {
    setToast({ msg, tone });
    window.setTimeout(() => {
      setToast((prev) => (prev?.msg === msg ? null : prev));
    }, 4000);
  }, []);

  const clearWorkspaceState = useCallback(() => {
    setPrecheck(null);
    setVersions([]);
    setOnboarding(null);
    setSelectedVersionId(null);
    setDataTab(undefined);
    setSection('overview');
    setWorkspaceEpoch((n) => n + 1);
  }, []);

  const checkAuth = useCallback(async () => {
    setBackendError(null);
    try {
      const status = await api.authStatus();
      setAuth(status);
    } catch (err) {
      setBackendError(err instanceof Error ? err.message : 'Server unreachable');
      setAuth(EMPTY_AUTH);
    }
  }, []);

  const loadWorkspaceData = useCallback(
    async (modeOverride?: EnvMode) => {
      setLoadingWorkspace(true);
      try {
        const activeMode = modeOverride ?? auth?.mode ?? 'live';
        const [pc, vers, ob] = await Promise.all([
          api.getPrecheck(),
          api.listVersions(),
          activeMode === 'live' ? api.getOnboarding().catch(() => null) : Promise.resolve(null),
        ]);
        setPrecheck(pc);
        setVersions(vers);
        setOnboarding(ob);
        setSelectedVersionId((prev) => (prev && vers.some((v) => v.id === prev) ? prev : vers[0]?.id ?? null));
      } catch (err) {
        notify(err instanceof Error ? err.message : 'Failed to refresh workspace.', 'error');
      } finally {
        setLoadingWorkspace(false);
      }
    },
    [auth?.mode, notify]
  );

  useEffect(() => {
    if (!pathname.startsWith('/super-admin') && auth === null) {
      checkAuth();
    }
  }, [pathname, auth, checkAuth]);

  const canEnterWorkspace =
    Boolean(auth?.authenticated) &&
    !auth?.must_change_password &&
    (Boolean(auth?.is_legacy_mssu) || Boolean(auth?.has_completed_welcome));

  useEffect(() => {
    if (canEnterWorkspace && auth) {
      loadWorkspaceData(auth.mode);
    }
  }, [canEnterWorkspace, auth?.college_slug, auth?.mode, workspaceEpoch]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleAuthenticated = async () => {
    clearWorkspaceState();
    const status = await api.authStatus();
    setAuth(status);
  };

  const handleSuperAdminLoggedOut = useCallback(() => {
    navigatePath('/super-admin/login', true);
  }, [navigatePath]);

  const handleLogout = async () => {
    const token = getSessionToken();
    try {
      if (token) await api.authLogout(token);
    } catch {
      notify('Logout failed. Reload and retry before leaving this device.', 'error');
      return;
    }
    setSessionToken(null);
    clearWorkspaceState();
    setAuth((prev) => ({
      ...EMPTY_AUTH,
      auth_enabled: prev?.auth_enabled ?? true,
      configured: prev?.configured ?? true,
      env_managed: prev?.env_managed ?? false,
      authenticated: false,
    }));
    navigatePath('/login', true);
  };

  const handleSwitchMode = async (targetMode: EnvMode, markWelcomeDone = false) => {
    if (switchingMode) return;
    if (auth && auth.mode === targetMode && !markWelcomeDone) return;
    setSwitchingMode(true);
    try {
      const res = await api.switchWorkspaceMode(targetMode, markWelcomeDone);
      // Issue new mode-scoped session token & wipe all previous frontend state
      setSessionToken(res.token);
      clearWorkspaceState();
      const updated = await api.authStatus();
      setAuth(updated);
      notify(
        targetMode === 'demo'
          ? 'Switched to Demo Mode. Changes will not affect live college data.'
          : 'Switched to Live Mode.',
        targetMode === 'demo' ? 'info' : 'success'
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not switch workspace mode.', 'error');
    } finally {
      setSwitchingMode(false);
    }
  };

  const handleConfirmResetDemo = async () => {
    setResettingDemo(true);
    try {
      const res = await api.resetDemoData();
      setResetModalOpen(false);
      clearWorkspaceState();
      notify(res.message, 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to reset demo data.', 'error');
    } finally {
      setResettingDemo(false);
    }
  };

  const handleToggleSkipOnboarding = async (skipped: boolean) => {
    try {
      const next = await api.setOnboardingSkipped(skipped);
      setOnboarding(next);
      notify(skipped ? 'Setup checklist minimized. Resume anytime from Overview.' : 'Setup checklist resumed.', 'info');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not update checklist state.', 'error');
    }
  };

  const handleMarkAvailabilityReviewed = async () => {
    try {
      const next = await api.markAvailabilityReviewed();
      setOnboarding(next);
      notify('Faculty availability marked as reviewed.', 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Could not update checklist state.', 'error');
    }
  };

  const navigate = (next: NavSection, tab?: TableName) => {
    setSection(next);
    if (next === 'data' && tab) {
      setDataTab(tab);
    }
    setMobileMenuOpen(false);
  };

  const openVersion = (id: number) => {
    setSelectedVersionId(id);
    navigate('timetables');
  };

  // Dedicated Super Admin routes (strictly separated from college login & workspace)
  if (pathname === '/super-admin/login' && !getSuperAdminToken()) {
    return (
      <SuperAdminLogin
        onSuccess={() => navigatePath('/super-admin', true)}
        onBackToCollegeLogin={() => navigatePath('/login')}
      />
    );
  }

  if (pathname.startsWith('/super-admin')) {
    if (!getSuperAdminToken()) {
      return (
        <SuperAdminLogin
          onSuccess={() => navigatePath('/super-admin', true)}
          onBackToCollegeLogin={() => navigatePath('/login')}
        />
      );
    }
    return <SuperAdminApp onLoggedOut={handleSuperAdminLoggedOut} />;
  }

  if (pathname === '/login' && auth && (!auth.authenticated || !auth.auth_enabled)) {
    return (
      <AuthGate
        status={auth || EMPTY_AUTH}
        backendError={backendError}
        onRetry={checkAuth}
        onAuthenticated={async () => {
          await handleAuthenticated();
          navigatePath('/', true);
        }}
        onNavigateSuperAdmin={() => navigatePath('/super-admin/login')}
      />
    );
  }

  if (!auth) {
    return (
      <div className="min-h-screen bg-slate-50 flex flex-col items-center justify-center gap-3 p-6">
        <div className="w-8 h-8 border-2 border-indigo-600 border-t-transparent rounded-full animate-spin" />
        <p className="text-xs font-medium text-slate-500">Connecting to Quantum Scheduler...</p>
      </div>
    );
  }

  if (!auth.authenticated || pathname === '/login') {
    if (auth.authenticated && pathname === '/login' && !auth.auth_enabled) {
      // Allow testing explicit /login route even when AUTH_ENABLED=false
      return (
        <AuthGate
          status={auth}
          backendError={backendError}
          onRetry={checkAuth}
          onAuthenticated={async () => {
            await handleAuthenticated();
            navigatePath('/', true);
          }}
          onNavigateSuperAdmin={() => navigatePath('/super-admin/login')}
        />
      );
    }
    if (!auth.authenticated) {
      return (
        <AuthGate
          status={auth}
          backendError={backendError}
          onRetry={checkAuth}
          onAuthenticated={async () => {
            await handleAuthenticated();
            navigatePath('/', true);
          }}
          onNavigateSuperAdmin={() => navigatePath('/super-admin/login')}
        />
      );
    }
  }

  if (auth.must_change_password) {
    return (
      <ForcePasswordChangeScreen
        collegeName={auth.college_name}
        username={auth.username || 'admin'}
        onPasswordChanged={handleAuthenticated}
      />
    );
  }

  if (!auth.is_legacy_mssu && !auth.has_completed_welcome) {
    return (
      <WelcomeScreen
        collegeName={auth.college_name}
        onSelectMode={(mode) => handleSwitchMode(mode, true)}
      />
    );
  }

  const demoEnabled = auth.demo_enabled !== false;
  const isDemo = auth.mode === 'demo' && demoEnabled;
  const workspaceKey = `${auth.college_slug}:${auth.mode}:${workspaceEpoch}`;

  return (
    <div className="h-screen w-screen overflow-hidden bg-slate-50 flex">
      {/* Desktop Sidebar (Hideable for full-screen ERP view) */}
      {!sidebarHidden && (
        <aside className="hidden lg:flex lg:flex-col lg:w-56 h-screen bg-white border-r border-slate-200 shrink-0">
          <div className="h-12 px-3 border-b border-slate-200 flex items-center justify-between gap-2 shrink-0">
            <button
              type="button"
              onClick={() => navigate('overview')}
              className="flex items-center min-w-0 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 rounded"
              title="Quantum Schedulers — Overview"
            >
              <BrandLogo variant="full" className="h-7 w-auto" />
            </button>
            <button
              type="button"
              onClick={toggleSidebar}
              title="Hide sidebar"
              aria-label="Hide sidebar"
              className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-md transition-colors shrink-0 cursor-pointer"
            >
              <PanelLeftClose className="w-4 h-4" />
            </button>
          </div>

          <nav className="flex-1 overflow-y-auto p-2 space-y-0.5">
            {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => navigate(id)}
                className={`w-full flex items-center gap-2.5 px-2.5 py-2 text-[13px] font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  section === id
                    ? 'bg-indigo-50 text-indigo-700 font-semibold'
                    : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{label}</span>
              </button>
            ))}
          </nav>

          <div className="p-2 border-t border-slate-200 space-y-1 shrink-0 bg-slate-50/60">
            <div className="px-2.5 py-1 text-xs text-slate-500">
              <p className="font-semibold text-slate-800 truncate">{auth.college_name}</p>
              <p className="font-mono text-[11px] text-slate-400 truncate">
                {auth.college_slug.toUpperCase()} · {auth.username || 'admin'}
              </p>
            </div>
            {(auth.auth_enabled || !auth.is_legacy_mssu) && (
              <button
                type="button"
                onClick={handleLogout}
                className="w-full flex items-center gap-2.5 px-2.5 py-1.5 text-[13px] font-medium text-slate-600 hover:text-red-700 hover:bg-red-50 rounded-md transition-colors cursor-pointer"
              >
                <LogOut className="w-4 h-4 shrink-0" />
                <span>Sign Out</span>
              </button>
            )}
          </div>
        </aside>
      )}

      {/* Mobile Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-64 bg-white border-r border-slate-200 flex flex-col h-full">
            <div className="h-12 px-3 border-b border-slate-200 flex items-center justify-between">
              <BrandLogo variant="full" className="h-7 w-auto" />
              <button
                type="button"
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close menu"
                className="p-1.5 text-slate-500 hover:bg-slate-100 rounded-md cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <nav className="flex-1 overflow-y-auto p-2 space-y-0.5">
              {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => navigate(id)}
                  className={`w-full flex items-center gap-2.5 px-3 py-2 text-sm font-medium rounded-lg ${
                    section === id ? 'bg-indigo-50 text-indigo-700 font-semibold' : 'text-slate-600'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{label}</span>
                </button>
              ))}
            </nav>
            <div className="p-3 border-t border-slate-200 space-y-2">
              {demoEnabled && (
                <div className="grid grid-cols-2 gap-1 p-1 bg-slate-100 rounded-lg">
                  <button
                    type="button"
                    disabled={switchingMode}
                    onClick={() => handleSwitchMode('demo')}
                    className={`py-1.5 text-xs font-semibold rounded-md cursor-pointer ${
                      isDemo ? 'bg-amber-400 text-amber-950' : 'text-slate-600'
                    }`}
                  >
                    Demo Mode
                  </button>
                  <button
                    type="button"
                    disabled={switchingMode}
                    onClick={() => handleSwitchMode('live')}
                    className={`py-1.5 text-xs font-semibold rounded-md cursor-pointer ${
                      !isDemo ? 'bg-emerald-600 text-white' : 'text-slate-600'
                    }`}
                  >
                    Live Mode
                  </button>
                </div>
              )}
              <button
                type="button"
                onClick={handleLogout}
                className="w-full flex items-center gap-2.5 px-3 py-2 text-sm font-medium text-slate-600"
              >
                <LogOut className="w-4 h-4" />
                <span>Sign Out</span>
              </button>
            </div>
          </div>
          <div className="flex-1 bg-slate-900/40" onClick={() => setMobileMenuOpen(false)} />
        </div>
      )}

      {/* Main Column: Frozen Header + Optional Demo Strip + Full-Width Scrollable Workspace */}
      <div className="flex-1 flex flex-col min-w-0 h-screen overflow-hidden">
        <header className="sticky top-0 z-30 h-12 bg-white border-b border-slate-200 px-3 lg:px-4 flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open menu"
              className="lg:hidden p-1.5 -ml-1 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-md cursor-pointer"
            >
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
                  onClick={() => navigate('overview')}
                  className="hidden lg:inline-flex items-center shrink-0 cursor-pointer"
                  title="Quantum Schedulers — Overview"
                >
                  <BrandLogo variant="icon" className="h-6 w-6" />
                </button>
                <span className="hidden lg:inline text-slate-300 shrink-0">/</span>
              </>
            )}
            <div className="text-[13px] text-slate-500 truncate flex items-center gap-1.5 min-w-0">
              <span className="truncate max-w-[200px] sm:max-w-[300px]">{auth.college_name}</span>
              <span className="text-slate-300 shrink-0">/</span>
              <span className="font-semibold text-slate-900 whitespace-nowrap shrink-0">{SECTION_TITLES[section]}</span>
              <span className="hidden sm:inline text-slate-300 shrink-0">·</span>
              <span
                className={`hidden sm:inline text-xs font-medium whitespace-nowrap shrink-0 ${
                  isDemo ? 'text-amber-700' : 'text-emerald-700'
                }`}
              >
                {isDemo ? 'Demo' : 'Live'}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {/* Desktop Mode Switcher */}
            {demoEnabled && (
              <div className="hidden md:flex items-center gap-0.5 p-0.5 bg-slate-100 rounded-md">
                <button
                  type="button"
                  disabled={switchingMode}
                  onClick={() => handleSwitchMode('demo')}
                  className={`px-2.5 py-1 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                    isDemo
                      ? 'bg-amber-400 text-amber-950 font-semibold shadow-sm'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Demo
                </button>
                <button
                  type="button"
                  disabled={switchingMode}
                  onClick={() => handleSwitchMode('live')}
                  className={`px-2.5 py-1 text-xs font-medium rounded transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                    !isDemo
                      ? 'bg-emerald-600 text-white font-semibold shadow-sm'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Live
                </button>
              </div>
            )}

            {isDemo && (
              <button
                type="button"
                onClick={() => setResetModalOpen(true)}
                title="Reset Demo Data"
                className="hidden sm:inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-amber-900 bg-amber-50 border border-amber-300 rounded-md hover:bg-amber-100 whitespace-nowrap shrink-0 cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Reset Demo</span>
              </button>
            )}

            <button
              type="button"
              onClick={() => navigate('generator')}
              className="px-3 py-1.5 text-xs font-semibold text-white bg-indigo-600 rounded-md hover:bg-indigo-700 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              Generate Schedule
            </button>

            {sidebarHidden && (auth.auth_enabled || !auth.is_legacy_mssu) && (
              <button
                type="button"
                onClick={handleLogout}
                title="Sign Out"
                aria-label="Sign Out"
                className="hidden lg:inline-flex items-center justify-center p-1.5 text-slate-500 hover:text-red-700 hover:bg-red-50 rounded-md transition-colors cursor-pointer shrink-0"
              >
                <LogOut className="w-4 h-4" />
              </button>
            )}
          </div>
        </header>

        {/* Compact Amber Demo Mode Strip */}
        {isDemo && (
          <div className="bg-amber-100 border-b border-amber-300 px-3 lg:px-4 py-1.5 flex flex-wrap items-center justify-between gap-2 text-amber-950 shrink-0">
            <div className="flex items-center gap-1.5 text-xs font-medium">
              <AlertTriangle className="w-3.5 h-3.5 text-amber-700 shrink-0" />
              <span>Demo Mode active — changes do not affect live college data.</span>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={() => setResetModalOpen(true)}
                className="sm:hidden inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-semibold text-amber-950 bg-white border border-amber-300 rounded hover:bg-amber-50 whitespace-nowrap cursor-pointer"
              >
                <RotateCcw className="w-3 h-3" />
                <span>Reset</span>
              </button>
              <button
                type="button"
                disabled={switchingMode}
                onClick={() => handleSwitchMode('live')}
                className="inline-flex items-center gap-1 px-2.5 py-0.5 text-[11px] font-semibold text-white bg-emerald-700 rounded hover:bg-emerald-800 whitespace-nowrap cursor-pointer"
              >
                <ArrowRightLeft className="w-3 h-3" />
                <span>Switch to Live</span>
              </button>
            </div>
          </div>
        )}

        <main key={workspaceKey} className="flex-1 overflow-y-auto overflow-x-hidden w-full px-3 py-3 lg:px-4 lg:py-3.5">
          {section === 'overview' && (
            <OverviewView
              mode={auth.mode}
              precheck={precheck}
              versions={versions}
              onboarding={onboarding}
              loading={loadingWorkspace}
              onNavigate={navigate}
              onOpenVersion={openVersion}
              onToggleSkipOnboarding={handleToggleSkipOnboarding}
              onMarkAvailabilityReviewed={handleMarkAvailabilityReviewed}
            />
          )}
          {section === 'data' && (
            <DataTablesView
              initialTab={dataTab}
              onDataChanged={() => loadWorkspaceData(auth.mode)}
              notify={notify}
            />
          )}
          {section === 'settings' && (
            <SettingsView onSaved={() => loadWorkspaceData(auth.mode)} notify={notify} />
          )}
          {section === 'generator' && (
            <GeneratorView
              precheck={precheck}
              onVersionCreated={async (versionId) => {
                await loadWorkspaceData(auth.mode);
                openVersion(versionId);
              }}
              notify={notify}
            />
          )}
          {section === 'timetables' && (
            <TimetablePreviewView
              versions={versions}
              selectedVersionId={selectedVersionId}
              onSelectVersion={setSelectedVersionId}
              isDemo={isDemo}
              notify={notify}
            />
          )}
          {section === 'versions' && (
            <VersionsView
              versions={versions}
              isDemo={isDemo}
              onRefresh={() => loadWorkspaceData(auth.mode)}
              onOpenVersion={openVersion}
              onSettingsRestored={() => loadWorkspaceData(auth.mode)}
              notify={notify}
            />
          )}
        </main>
      </div>

      {/* Reset Demo Data Confirmation Modal */}
      {resetModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white border border-slate-200 rounded-xl w-full max-w-md p-6 space-y-5">
            <div className="flex items-start gap-3">
              <div className="w-9 h-9 rounded-lg bg-amber-100 flex items-center justify-center shrink-0">
                <RotateCcw className="w-4 h-4 text-amber-800" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-slate-900">Reset Demo Data?</h3>
                <p className="text-sm text-slate-600 mt-1 leading-relaxed">
                  This restores <strong>{auth.college_name}</strong>’s demo environment back to the original sample engineering college dataset and sample timetable versions.
                </p>
                <p className="text-xs font-medium text-emerald-700 mt-2">
                  Your live college database will not be modified or deleted.
                </p>
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                disabled={resettingDemo}
                onClick={() => setResetModalOpen(false)}
                className="px-4 py-2 text-xs font-semibold text-slate-700 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 cursor-pointer"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={resettingDemo}
                onClick={handleConfirmResetDemo}
                className="px-4 py-2 text-xs font-semibold text-amber-950 bg-amber-400 hover:bg-amber-500 rounded-lg disabled:opacity-60 cursor-pointer"
              >
                {resettingDemo ? 'Resetting...' : 'Reset Demo Data'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Toast Notification */}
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
}
