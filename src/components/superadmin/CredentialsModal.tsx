import React, { useState } from 'react';
import { Check, Copy, KeyRound, ShieldAlert, X } from 'lucide-react';
import type { CredentialsCardData } from '../../api';

interface CredentialsModalProps {
  title?: string;
  credentials: CredentialsCardData;
  onClose: () => void;
}

export const CredentialsModal: React.FC<CredentialsModalProps> = ({
  title = 'Credentials Ready — Shown Only Once',
  credentials,
  onClose,
}) => {
  const [copied, setCopied] = useState(false);
  const loginUrl = `${window.location.origin}${credentials.login_path || '/login'}`;

  const handleCopy = async () => {
    const text = [
      `College Name: ${credentials.college_name}`,
      `College Code: ${credentials.college_code}`,
      `User ID: ${credentials.user_id}`,
      `Temporary Password: ${credentials.temporary_password}`,
      `Login URL: ${loginUrl}`,
      credentials.force_password_change ? 'Note: Password change required on first login.' : '',
    ]
      .filter(Boolean)
      .join('\n');

    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2500);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-900/60 flex items-center justify-center p-4">
      <div className="bg-white border border-slate-200 rounded-xl w-full max-w-lg p-6 space-y-5">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-emerald-100 text-emerald-700 flex items-center justify-center shrink-0">
              <KeyRound className="w-4 h-4" />
            </div>
            <div>
              <h3 className="text-base font-bold text-slate-900">{title}</h3>
              <p className="text-xs text-slate-500">Share these credentials securely with the college administrator.</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 text-slate-400 hover:text-slate-700 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 flex items-start gap-2 text-xs text-amber-900">
          <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-amber-700" />
          <span>
            For security, this temporary password is stored only as a cryptographic hash and will never be shown again. Use <strong>Reset Password</strong> if lost.
          </span>
        </div>

        <div className="bg-slate-50 border border-slate-200 rounded-lg divide-y divide-slate-200 text-sm">
          <div className="px-4 py-2.5 flex items-center justify-between gap-4">
            <span className="text-slate-500 text-xs font-medium">College Name</span>
            <span className="font-semibold text-slate-900 text-right">{credentials.college_name}</span>
          </div>
          <div className="px-4 py-2.5 flex items-center justify-between gap-4">
            <span className="text-slate-500 text-xs font-medium">College Code</span>
            <span className="font-mono font-bold text-indigo-700">{credentials.college_code}</span>
          </div>
          <div className="px-4 py-2.5 flex items-center justify-between gap-4">
            <span className="text-slate-500 text-xs font-medium">User ID</span>
            <span className="font-mono font-semibold text-slate-900">{credentials.user_id}</span>
          </div>
          <div className="px-4 py-2.5 flex items-center justify-between gap-4">
            <span className="text-slate-500 text-xs font-medium">Temporary Password</span>
            <span className="font-mono font-bold text-slate-900 bg-white border border-slate-300 px-2 py-0.5 rounded select-all">
              {credentials.temporary_password}
            </span>
          </div>
          <div className="px-4 py-2.5 flex items-center justify-between gap-4">
            <span className="text-slate-500 text-xs font-medium">College Login URL</span>
            <span className="font-mono text-xs text-slate-700 truncate">{loginUrl}</span>
          </div>
        </div>

        <div className="flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-indigo-700 bg-indigo-50 border border-indigo-200 rounded-lg hover:bg-indigo-100 cursor-pointer"
          >
            {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
            <span>{copied ? 'Copied' : 'Copy Credentials'}</span>
          </button>
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 text-xs font-semibold text-white bg-slate-900 rounded-lg hover:bg-slate-800 cursor-pointer"
          >
            Done
          </button>
        </div>
      </div>
    </div>
  );
};
