import React, { useState } from 'react';
import { Lock, ArrowRight, AlertCircle, Building2, User, Eye, EyeOff, ShieldCheck } from 'lucide-react';
import { api, setSessionToken } from '../api';
import type { AuthStatus } from '../types';

interface AuthGateProps {
  status: AuthStatus;
  backendError: string | null;
  onRetry: () => void;
  onAuthenticated: () => void;
  onNavigateSuperAdmin: () => void;
}

export const AuthGate: React.FC<AuthGateProps> = ({
  status,
  backendError,
  onRetry,
  onAuthenticated,
  onNavigateSuperAdmin,
}) => {
  const [collegeCode, setCollegeCode] = useState('MSSU');
  const [userId, setUserId] = useState('admin');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const isSetup = !status.configured;

  const handleLoginOrSetup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!isSetup && collegeCode.trim().length < 2) {
      setError('Please enter your College Code.');
      return;
    }
    if (!isSetup && userId.trim().length < 2) {
      setError('Please enter your User ID.');
      return;
    }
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
        : await api.authLogin(
            password,
            collegeCode.trim().toLowerCase(),
            userId.trim().toLowerCase()
          );
      setSessionToken(res.token);
      onAuthenticated();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <div className="w-full max-w-md bg-white border border-slate-200 rounded-xl p-8 space-y-6">
        <div className="flex items-center gap-3">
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
            <p className="text-xs text-slate-500">College Workspace Sign In</p>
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
          <form onSubmit={handleLoginOrSetup} className="space-y-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                {isSetup ? 'Set Up MSSU Admin Password' : 'Sign In to Your College'}
              </h2>
              <p className="text-sm text-slate-500 mt-1">
                {isSetup
                  ? 'First run detected. Choose an administrator password to protect schedules, settings, and exports.'
                  : 'Enter your assigned College Code, User ID, and password. Contact the platform Super Admin if you need access.'}
              </p>
            </div>

            {!isSetup && (
              <>
                <div>
                  <label htmlFor="college-code" className="block text-xs font-medium text-slate-700 mb-1.5">
                    College Code
                  </label>
                  <div className="relative">
                    <Building2 className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      id="college-code"
                      type="text"
                      value={collegeCode}
                      onChange={(e) => setCollegeCode(e.target.value.toUpperCase())}
                      placeholder="e.g., MSSU or ABC"
                      autoComplete="organization"
                      className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 font-mono uppercase focus:outline-none focus:ring-2 focus:ring-indigo-500"
                      required
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="admin-user-id" className="block text-xs font-medium text-slate-700 mb-1.5">
                    User ID
                  </label>
                  <div className="relative">
                    <User className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      id="admin-user-id"
                      type="text"
                      value={userId}
                      onChange={(e) => setUserId(e.target.value)}
                      placeholder="e.g., ABC001 or admin"
                      autoComplete="username"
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
                  type={showPassword ? 'text' : 'password'}
                  autoComplete={isSetup ? 'new-password' : 'current-password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                  className="w-full pl-9 pr-10 py-2.5 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                >
                  {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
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
                    type={showPassword ? 'text' : 'password'}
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
              <p className="text-xs font-medium text-red-600 flex items-center gap-1.5 bg-red-50 border border-red-200 rounded-lg px-3 py-2">
                <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                <span>{error}</span>
              </p>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 bg-indigo-600 text-white text-sm font-semibold rounded-lg hover:bg-indigo-700 disabled:opacity-60 transition-colors cursor-pointer"
            >
              <span>{submitting ? 'Signing in...' : isSetup ? 'Create Admin Account' : 'Sign In'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>
        )}

        <div className="pt-4 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
          <span>New colleges are provisioned by admin.</span>
          <button
            type="button"
            onClick={onNavigateSuperAdmin}
            className="inline-flex items-center gap-1 font-semibold text-indigo-700 hover:text-indigo-900 cursor-pointer"
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Super Admin</span>
          </button>
        </div>
      </div>
    </div>
  );
};
