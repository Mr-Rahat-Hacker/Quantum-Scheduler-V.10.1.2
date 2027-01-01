import React, { useEffect, useState } from 'react';
import { Lock, ArrowRight, AlertCircle, Building2, User } from 'lucide-react';
import { api, setSessionToken } from '../api';
import type { AuthStatus, CollegeSummary } from '../types';

interface AuthGateProps {
  status: AuthStatus;
  backendError: string | null;
  onRetry: () => void;
  onAuthenticated: () => void;
}

export const AuthGate: React.FC<AuthGateProps> = ({
  status,
  backendError,
  onRetry,
  onAuthenticated,
}) => {
  const [authTab, setAuthTab] = useState<'login' | 'register'>('login');
  const [colleges, setColleges] = useState<CollegeSummary[]>([]);

  // Login fields
  const [collegeSlug, setCollegeSlug] = useState('mssu');
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  // Register college fields
  const [newCollegeName, setNewCollegeName] = useState('');
  const [newCollegeSlug, setNewCollegeSlug] = useState('');
  const [newUsername, setNewUsername] = useState('admin');
  const [tempPassword, setTempPassword] = useState('');

  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const isSetup = !status.configured && authTab === 'login';

  useEffect(() => {
    if (!backendError) {
      api
        .listColleges()
        .then((list) => {
          setColleges(list);
          if (list.length > 0 && !list.some((c) => c.slug === collegeSlug)) {
            setCollegeSlug(list[0].slug);
          }
        })
        .catch(() => {});
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [backendError]);

  const handleLoginOrSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password.length < 4) {
      setError('Password must be at least 4 characters.');
      return;
    }
    if (isSetup && password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }
    setSubmitting(true);
    try {
      const res = isSetup
        ? await api.authSetup(password)
        : await api.authLogin(password, collegeSlug.trim().toLowerCase() || 'mssu', username.trim().toLowerCase() || 'admin');
      setSessionToken(res.token);
      onAuthenticated();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRegisterCollege = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const cleanedSlug = newCollegeSlug.trim().toLowerCase();
    if (!/^[a-z0-9][a-z0-9_-]{1,31}$/.test(cleanedSlug)) {
      setError('College code must be 2–32 chars (lowercase letters, numbers, hyphens, underscores).');
      return;
    }
    if (tempPassword.length < 6) {
      setError('Temporary password must be at least 6 characters.');
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.registerCollege({
        college_name: newCollegeName.trim(),
        college_slug: cleanedSlug,
        username: newUsername.trim().toLowerCase() || 'admin',
        temp_password: tempPassword,
      });
      setSessionToken(res.token);
      onAuthenticated();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'College registration failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <div className="w-full max-w-md bg-white border border-slate-200 rounded-xl p-8">
        <div className="flex items-center gap-3 mb-6">
          <img
            src="/QuantumSchedule.png"
            alt="Quantum Scheduler"
            referrerPolicy="no-referrer"
            className="h-10 w-10 rounded-lg object-contain border border-slate-200 bg-white"
            onError={(e) => {
              (e.currentTarget as HTMLImageElement).style.display = 'none';
            }}
          />
          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-900">Quantum Scheduler</h1>
            <p className="text-xs text-slate-500">Multi-College Timetable Platform</p>
          </div>
        </div>

        {backendError ? (
          <div className="space-y-4">
            <div className="p-4 rounded-lg bg-amber-50 border border-amber-200 text-amber-900 text-sm space-y-2">
              <div className="flex items-center gap-2 font-semibold">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>Python Backend Not Connected</span>
              </div>
              <p className="text-xs leading-relaxed text-amber-800">
                This frontend connects to the FastAPI + OR-Tools backend ({backendError}). Start the server locally with{' '}
                <code className="font-mono bg-amber-100 px-1 py-0.5 rounded">uvicorn backend.main:app --port 8000</code>{' '}
                or run <code className="font-mono bg-amber-100 px-1 py-0.5 rounded">docker compose up</code>.
              </p>
            </div>
            <button
              type="button"
              onClick={onRetry}
              className="w-full py-2.5 px-4 bg-indigo-600 text-white text-sm font-semibold rounded-lg hover:bg-indigo-700 transition-colors cursor-pointer"
            >
              Retry Connection
            </button>
          </div>
        ) : (
          <div className="space-y-5">
            {status.configured && (
              <div className="grid grid-cols-2 gap-1 p-1 bg-slate-100 rounded-lg">
                <button
                  type="button"
                  onClick={() => {
                    setAuthTab('login');
                    setError(null);
                  }}
                  className={`py-1.5 text-xs font-semibold rounded-md transition-colors cursor-pointer ${
                    authTab === 'login' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  College Sign In
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAuthTab('register');
                    setError(null);
                  }}
                  className={`py-1.5 text-xs font-semibold rounded-md transition-colors cursor-pointer ${
                    authTab === 'register' ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Register College
                </button>
              </div>
            )}

            {authTab === 'login' ? (
              <form onSubmit={handleLoginOrSetup} className="space-y-4">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">
                    {isSetup ? 'Set Up MSSU Admin Password' : 'Administrator Sign In'}
                  </h2>
                  <p className="text-sm text-slate-500 mt-1">
                    {isSetup
                      ? 'First run detected. Choose an administrator password to protect schedules, settings, and exports.'
                      : 'Sign in to your college workspace with your college code and credentials.'}
                  </p>
                </div>

                {!isSetup && (
                  <>
                    <div>
                      <label htmlFor="college-code" className="block text-xs font-medium text-slate-700 mb-1.5">
                        College Code
                      </label>
                      {colleges.length > 0 ? (
                        <select
                          id="college-code"
                          value={collegeSlug}
                          onChange={(e) => setCollegeSlug(e.target.value)}
                          className="w-full px-3 py-2.5 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                        >
                          {colleges.map((c) => (
                            <option key={c.slug} value={c.slug}>
                              {c.name} ({c.slug})
                            </option>
                          ))}
                        </select>
                      ) : (
                        <div className="relative">
                          <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                          <input
                            id="college-code"
                            type="text"
                            value={collegeSlug}
                            onChange={(e) => setCollegeSlug(e.target.value)}
                            placeholder="mssu"
                            className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500"
                            required
                          />
                        </div>
                      )}
                    </div>

                    <div>
                      <label htmlFor="admin-username" className="block text-xs font-medium text-slate-700 mb-1.5">
                        Username
                      </label>
                      <div className="relative">
                        <User className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                        <input
                          id="admin-username"
                          type="text"
                          value={username}
                          onChange={(e) => setUsername(e.target.value)}
                          placeholder="admin"
                          className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                          required
                        />
                      </div>
                    </div>
                  </>
                )}

                <div>
                  <label htmlFor="admin-password" className="block text-xs font-medium text-slate-700 mb-1.5">
                    {isSetup ? 'New Admin Password' : 'Password'}
                  </label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      id="admin-password"
                      type="password"
                      autoComplete={isSetup ? 'new-password' : 'current-password'}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="Enter password"
                      className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      required
                    />
                  </div>
                </div>

                {isSetup && (
                  <div>
                    <label htmlFor="confirm-password" className="block text-xs font-medium text-slate-700 mb-1.5">
                      Confirm Password
                    </label>
                    <div className="relative">
                      <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                      <input
                        id="confirm-password"
                        type="password"
                        autoComplete="new-password"
                        value={confirmPassword}
                        onChange={(e) => setConfirmPassword(e.target.value)}
                        placeholder="Re-enter password"
                        className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                        required
                      />
                    </div>
                  </div>
                )}

                {error && (
                  <p className="text-xs font-medium text-red-600 flex items-center gap-1.5">
                    <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                    <span>{error}</span>
                  </p>
                )}

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full flex items-center justify-center gap-2 py-2.5 px-4 bg-indigo-600 text-white text-sm font-semibold rounded-lg hover:bg-indigo-700 disabled:opacity-60 transition-colors cursor-pointer"
                >
                  <span>{submitting ? 'Please wait...' : isSetup ? 'Create Admin Account' : 'Sign In'}</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </form>
            ) : (
              <form onSubmit={handleRegisterCollege} className="space-y-4">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">Register New College</h2>
                  <p className="text-sm text-slate-500 mt-1">
                    Creates an isolated workspace with its own Live database and on-demand Demo sandbox.
                  </p>
                </div>

                <div>
                  <label htmlFor="new-college-name" className="block text-xs font-medium text-slate-700 mb-1.5">
                    College Name
                  </label>
                  <input
                    id="new-college-name"
                    type="text"
                    value={newCollegeName}
                    onChange={(e) => {
                      const val = e.target.value;
                      setNewCollegeName(val);
                      if (!newCollegeSlug) {
                        const suggested = val
                          .toLowerCase()
                          .replace(/[^a-z0-9]+/g, '-')
                          .replace(/^-|-$/g, '')
                          .slice(0, 20);
                        setNewCollegeSlug(suggested);
                      }
                    }}
                    placeholder="e.g., ABC Engineering College"
                    className="w-full px-3 py-2.5 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    required
                  />
                </div>

                <div>
                  <label htmlFor="new-college-slug" className="block text-xs font-medium text-slate-700 mb-1.5">
                    College Code (Database Identifier)
                  </label>
                  <input
                    id="new-college-slug"
                    type="text"
                    value={newCollegeSlug}
                    onChange={(e) => setNewCollegeSlug(e.target.value.toLowerCase())}
                    placeholder="e.g., abc"
                    className="w-full px-3 py-2.5 text-sm font-mono rounded-lg border border-slate-300 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                    required
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label htmlFor="new-college-user" className="block text-xs font-medium text-slate-700 mb-1.5">
                      Admin Username
                    </label>
                    <input
                      id="new-college-user"
                      type="text"
                      value={newUsername}
                      onChange={(e) => setNewUsername(e.target.value)}
                      className="w-full px-3 py-2.5 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      required
                    />
                  </div>
                  <div>
                    <label htmlFor="new-college-pw" className="block text-xs font-medium text-slate-700 mb-1.5">
                      Temporary Password
                    </label>
                    <input
                      id="new-college-pw"
                      type="password"
                      value={tempPassword}
                      onChange={(e) => setTempPassword(e.target.value)}
                      placeholder="Min 6 chars"
                      className="w-full px-3 py-2.5 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      required
                    />
                  </div>
                </div>

                {error && (
                  <p className="text-xs font-medium text-red-600 flex items-center gap-1.5">
                    <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                    <span>{error}</span>
                  </p>
                )}

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full flex items-center justify-center gap-2 py-2.5 px-4 bg-indigo-600 text-white text-sm font-semibold rounded-lg hover:bg-indigo-700 disabled:opacity-60 transition-colors cursor-pointer"
                >
                  <span>{submitting ? 'Creating Workspace...' : 'Create College Workspace'}</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </form>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
