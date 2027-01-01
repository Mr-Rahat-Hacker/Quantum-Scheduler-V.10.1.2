import React, { useEffect, useState } from 'react';
import { Save, KeyRound, Eye, EyeOff } from 'lucide-react';
import { superAdminApi } from '../../api';

interface MyProfileViewProps {
  notify: (msg: string, tone?: 'info' | 'success' | 'error') => void;
  onProfileUpdated: (name: string) => void;
}

export const MyProfileView: React.FC<MyProfileViewProps> = ({ notify, onProfileUpdated }) => {
  const [userId, setUserId] = useState('');
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [lastLogin, setLastLogin] = useState<string | null>(null);
  const [savingProfile, setSavingProfile] = useState(false);

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [savingPw, setSavingPw] = useState(false);

  useEffect(() => {
    superAdminApi
      .me()
      .then((me) => {
        setUserId(me.user_id);
        setFullName(me.full_name);
        setEmail(me.email);
        setLastLogin(me.last_login_at);
      })
      .catch((err) => notify(err instanceof Error ? err.message : 'Failed to load profile.', 'error'));
  }, [notify]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingProfile(true);
    try {
      const updated = await superAdminApi.updateProfile(fullName, email);
      onProfileUpdated(updated.full_name);
      notify('Profile updated.', 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to update profile.', 'error');
    } finally {
      setSavingProfile(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (newPassword !== confirmPassword) {
      notify('New passwords do not match.', 'error');
      return;
    }
    if (newPassword.length < 8) {
      notify('New password must be at least 8 characters.', 'error');
      return;
    }
    setSavingPw(true);
    try {
      await superAdminApi.changePassword(currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      notify('Super Admin password updated.', 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Password update failed.', 'error');
    } finally {
      setSavingPw(false);
    }
  };

  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">My Profile</h1>
        <p className="text-sm text-slate-500 mt-0.5">
          Manage your platform owner account details and password.
        </p>
      </div>

      <form onSubmit={handleSaveProfile} className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
          <div>
            <label className="block font-medium text-slate-700 mb-1">Super Admin User ID</label>
            <input type="text" value={userId} disabled className="w-full px-3 py-2 text-sm font-mono bg-slate-50 border border-slate-200 rounded-lg text-slate-600" />
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Last Login</label>
            <input type="text" value={lastLogin ? new Date(lastLogin).toLocaleString() : '—'} disabled className="w-full px-3 py-2 text-sm bg-slate-50 border border-slate-200 rounded-lg text-slate-600" />
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Full Name</label>
            <input type="text" value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" required />
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Email</label>
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
          </div>
        </div>
        <div className="flex justify-end">
          <button type="submit" disabled={savingProfile} className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 cursor-pointer">
            <Save className="w-3.5 h-3.5" />
            <span>{savingProfile ? 'Saving...' : 'Save Profile'}</span>
          </button>
        </div>
      </form>

      <form onSubmit={handleChangePassword} className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <KeyRound className="w-4 h-4 text-slate-700" />
            <h2 className="text-sm font-bold text-slate-900">Change Password</h2>
          </div>
          <button type="button" onClick={() => setShowPw((v) => !v)} className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800 cursor-pointer">
            {showPw ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
            <span>{showPw ? 'Hide' : 'Show'}</span>
          </button>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
          <div>
            <label className="block font-medium text-slate-700 mb-1">Current Password</label>
            <input type={showPw ? 'text' : 'password'} value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" required />
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">New Password</label>
            <input type={showPw ? 'text' : 'password'} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" required />
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Confirm New Password</label>
            <input type={showPw ? 'text' : 'password'} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" required />
          </div>
        </div>
        <div className="flex justify-end">
          <button type="submit" disabled={savingPw} className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800 cursor-pointer">
            {savingPw ? 'Updating...' : 'Update Password'}
          </button>
        </div>
      </form>
    </div>
  );
};
