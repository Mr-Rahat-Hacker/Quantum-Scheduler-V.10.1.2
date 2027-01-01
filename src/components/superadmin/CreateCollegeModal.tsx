import React, { useState } from 'react';
import { Building2, Eye, EyeOff, KeyRound, RefreshCw, X, AlertCircle } from 'lucide-react';
import { superAdminApi, type CredentialsCardData } from '../../api';

interface CreateCollegeModalProps {
  onClose: () => void;
  onCreated: (credentials: CredentialsCardData) => void;
}

export const CreateCollegeModal: React.FC<CreateCollegeModalProps> = ({ onClose, onCreated }) => {
  // Section A: College Information
  const [collegeCode, setCollegeCode] = useState('');
  const [collegeName, setCollegeName] = useState('');
  const [universityName, setUniversityName] = useState('');
  const [address, setAddress] = useState('');
  const [city, setCity] = useState('');
  const [stateName, setStateName] = useState('');
  const [email, setEmail] = useState('');
  const [mobileNumber, setMobileNumber] = useState('');
  const [contactPerson, setContactPerson] = useState('');

  // Section B: College Admin Credentials
  const [adminFullName, setAdminFullName] = useState('');
  const [adminUserId, setAdminUserId] = useState('');
  const [adminEmail, setAdminEmail] = useState('');
  const [tempPassword, setTempPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [forcePasswordChange, setForcePasswordChange] = useState(true);

  // Section C: Configuration
  const [accountStatus, setAccountStatus] = useState<'Active' | 'Inactive'>('Active');
  const [enableDemoMode, setEnableDemoMode] = useState(true);
  const [accessExpiryDate, setAccessExpiryDate] = useState('');

  const [generating, setGenerating] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleGeneratePassword = async () => {
    setGenerating(true);
    try {
      const res = await superAdminApi.generatePassword(14);
      setTempPassword(res.password);
      setShowPassword(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not generate password.');
    } finally {
      setGenerating(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const cleanedCode = collegeCode.trim().toLowerCase();
    if (!/^[a-z0-9][a-z0-9_-]{1,31}$/.test(cleanedCode)) {
      setError('College Code must be 2–32 characters (letters, numbers, hyphens, underscores).');
      return;
    }
    if (tempPassword && tempPassword.length < 8) {
      setError('Temporary password must be at least 8 characters (or leave blank to auto-generate).');
      return;
    }
    setSubmitting(true);
    try {
      const res = await superAdminApi.createCollege({
        college_code: cleanedCode,
        college_name: collegeName.trim(),
        university_name: universityName.trim(),
        address: address.trim(),
        city: city.trim(),
        state: stateName.trim(),
        email: email.trim(),
        mobile_number: mobileNumber.trim(),
        contact_person: contactPerson.trim(),
        admin_full_name: adminFullName.trim(),
        admin_user_id: adminUserId.trim().toLowerCase(),
        admin_email: adminEmail.trim(),
        temp_password: tempPassword || undefined,
        force_password_change: forcePasswordChange,
        account_status: accountStatus,
        enable_demo_mode: enableDemoMode,
        access_expiry_date: accessExpiryDate || undefined,
      });
      onCreated(res.credentials);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to provision college.');
    } finally {
      setSubmitting(false);
    }
  };

  const inputCls =
    'w-full px-3 py-2 text-sm rounded-lg border border-slate-300 bg-white text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500';
  const labelCls = 'block text-xs font-medium text-slate-700 mb-1';

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4 overflow-y-auto">
      <div className="bg-white border border-slate-200 rounded-xl w-full max-w-3xl my-8 overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-indigo-100 text-indigo-700 flex items-center justify-center">
              <Building2 className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900">Create New College &amp; Admin</h2>
              <p className="text-xs text-slate-500">
                Automatically registers the college, provisions an isolated database, and creates its administrator.
              </p>
            </div>
          </div>
          <button type="button" onClick={onClose} className="p-1.5 text-slate-400 hover:text-slate-700 cursor-pointer">
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-6 max-h-[78vh] overflow-y-auto">
          {/* Section A */}
          <div className="space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-indigo-700 border-b border-slate-200 pb-2">
              Section A — College Information
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className={labelCls}>College Code *</label>
                <input
                  type="text"
                  value={collegeCode}
                  onChange={(e) => {
                    const v = e.target.value.toUpperCase();
                    setCollegeCode(v);
                    if (!adminUserId && v.length >= 2) {
                      setAdminUserId(`${v.replace(/[^A-Z0-9]/g, '')}001`);
                    }
                  }}
                  placeholder="ABC"
                  className={`${inputCls} font-mono uppercase`}
                  required
                />
                <p className="text-[11px] text-slate-400 mt-1">
                  DB: <span className="font-mono">quantum_{(collegeCode || 'code').toLowerCase()}</span>
                </p>
              </div>
              <div className="sm:col-span-2">
                <label className={labelCls}>College Name *</label>
                <input
                  type="text"
                  value={collegeName}
                  onChange={(e) => setCollegeName(e.target.value)}
                  placeholder="ABC Engineering College"
                  className={inputCls}
                  required
                />
              </div>
              <div className="sm:col-span-2">
                <label className={labelCls}>University Name</label>
                <input
                  type="text"
                  value={universityName}
                  onChange={(e) => setUniversityName(e.target.value)}
                  placeholder="Affiliated University"
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls}>Contact Person</label>
                <input
                  type="text"
                  value={contactPerson}
                  onChange={(e) => setContactPerson(e.target.value)}
                  placeholder="Dr. / Prof. Name"
                  className={inputCls}
                />
              </div>
              <div className="sm:col-span-3">
                <label className={labelCls}>Address</label>
                <input
                  type="text"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  placeholder="Campus street address"
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls}>City</label>
                <input type="text" value={city} onChange={(e) => setCity(e.target.value)} placeholder="Mumbai" className={inputCls} />
              </div>
              <div>
                <label className={labelCls}>State</label>
                <input type="text" value={stateName} onChange={(e) => setStateName(e.target.value)} placeholder="Maharashtra" className={inputCls} />
              </div>
              <div>
                <label className={labelCls}>Mobile Number</label>
                <input type="text" value={mobileNumber} onChange={(e) => setMobileNumber(e.target.value)} placeholder="+91 ..." className={inputCls} />
              </div>
              <div className="sm:col-span-2">
                <label className={labelCls}>College Email</label>
                <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="office@college.edu" className={inputCls} />
              </div>
            </div>
          </div>

          {/* Section B */}
          <div className="space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-indigo-700 border-b border-slate-200 pb-2">
              Section B — College Admin Credentials
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className={labelCls}>Admin Full Name *</label>
                <input
                  type="text"
                  value={adminFullName}
                  onChange={(e) => setAdminFullName(e.target.value)}
                  placeholder="Full name"
                  className={inputCls}
                  required
                />
              </div>
              <div>
                <label className={labelCls}>Admin User ID *</label>
                <input
                  type="text"
                  value={adminUserId}
                  onChange={(e) => setAdminUserId(e.target.value)}
                  placeholder="ABC001"
                  className={`${inputCls} font-mono`}
                  required
                />
              </div>
              <div>
                <label className={labelCls}>Admin Email</label>
                <input
                  type="email"
                  value={adminEmail}
                  onChange={(e) => setAdminEmail(e.target.value)}
                  placeholder="admin@college.edu"
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls}>Temporary Password</label>
                <div className="flex gap-2">
                  <div className="relative flex-1">
                    <KeyRound className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type={showPassword ? 'text' : 'password'}
                      value={tempPassword}
                      onChange={(e) => setTempPassword(e.target.value)}
                      placeholder="Auto-generate if empty"
                      className={`${inputCls} pl-8 pr-9 font-mono`}
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700 cursor-pointer"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  <button
                    type="button"
                    disabled={generating}
                    onClick={handleGeneratePassword}
                    className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-semibold text-indigo-700 bg-indigo-50 border border-indigo-200 rounded-lg hover:bg-indigo-100 whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 ${generating ? 'animate-spin' : ''}`} />
                    <span>Generate</span>
                  </button>
                </div>
              </div>
            </div>
            <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={forcePasswordChange}
                onChange={(e) => setForcePasswordChange(e.target.checked)}
                className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              <span>Force password change on first login</span>
            </label>
          </div>

          {/* Section C */}
          <div className="space-y-4">
            <h3 className="text-xs font-bold uppercase tracking-wider text-indigo-700 border-b border-slate-200 pb-2">
              Section C — Configuration
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className={labelCls}>Account Status</label>
                <select
                  value={accountStatus}
                  onChange={(e) => setAccountStatus(e.target.value as 'Active' | 'Inactive')}
                  className={inputCls}
                >
                  <option value="Active">Active</option>
                  <option value="Inactive">Inactive</option>
                </select>
              </div>
              <div>
                <label className={labelCls}>Enable Demo Mode</label>
                <select
                  value={enableDemoMode ? 'yes' : 'no'}
                  onChange={(e) => setEnableDemoMode(e.target.value === 'yes')}
                  className={inputCls}
                >
                  <option value="yes">Yes (Isolated Demo Sandbox)</option>
                  <option value="no">No (Live Mode Only)</option>
                </select>
              </div>
              <div>
                <label className={labelCls}>Access Expiry Date (Optional)</label>
                <input
                  type="date"
                  value={accessExpiryDate}
                  onChange={(e) => setAccessExpiryDate(e.target.value)}
                  className={inputCls}
                />
              </div>
            </div>
          </div>

          {error && (
            <div className="p-3 rounded-lg bg-red-50 border border-red-200 text-xs font-medium text-red-700 flex items-start gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-3 border-t border-slate-200">
            <button
              type="button"
              disabled={submitting}
              onClick={onClose}
              className="px-4 py-2 text-xs font-semibold text-slate-700 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2 text-xs font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 disabled:opacity-60 cursor-pointer"
            >
              {submitting ? 'Provisioning College & DB...' : 'Create College & Admin'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
