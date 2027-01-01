import React, { useEffect, useState } from 'react';
import { Save } from 'lucide-react';
import { superAdminApi, type PlatformSettingsData } from '../../api';

interface SystemSettingsViewProps {
  notify: (msg: string, tone?: 'info' | 'success' | 'error') => void;
}

export const SystemSettingsView: React.FC<SystemSettingsViewProps> = ({ notify }) => {
  const [form, setForm] = useState<PlatformSettingsData | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    superAdminApi
      .getSettings()
      .then(setForm)
      .catch((err) => notify(err instanceof Error ? err.message : 'Failed to load settings.', 'error'));
  }, [notify]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form) return;
    setSaving(true);
    try {
      const updated = await superAdminApi.saveSettings(form);
      setForm({ ...form, ...updated });
      notify('Platform settings saved.', 'success');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to save settings.', 'error');
    } finally {
      setSaving(false);
    }
  };

  if (!form) {
    return (
      <div className="py-12 flex justify-center">
        <div className="w-6 h-6 border-2 border-indigo-600 border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  const inputCls = 'w-full px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white';

  return (
    <form onSubmit={handleSave} className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">System Settings</h1>
        <p className="text-sm text-slate-500 mt-0.5">
          Global platform security, session duration, and provisioning defaults ({form.database_engine || 'SQL'}).
        </p>
      </div>

      <div className="bg-white border border-slate-200 rounded-xl p-6 space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
          <div>
            <label className="block font-medium text-slate-700 mb-1">Platform Name</label>
            <input type="text" value={form.platform_name} onChange={(e) => setForm({ ...form, platform_name: e.target.value })} className={inputCls} required />
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Support Email</label>
            <input type="email" value={form.support_email} onChange={(e) => setForm({ ...form, support_email: e.target.value })} className={inputCls} />
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Default Session Duration (Hours)</label>
            <input type="number" min={1} max={168} value={form.default_session_hours} onChange={(e) => setForm({ ...form, default_session_hours: Number(e.target.value) })} className={inputCls} />
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Minimum Password Length</label>
            <input type="number" min={6} max={32} value={form.password_min_length} onChange={(e) => setForm({ ...form, password_min_length: Number(e.target.value) })} className={inputCls} />
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Max Failed Logins (Before Lockout)</label>
            <input type="number" min={3} max={20} value={form.max_failed_logins} onChange={(e) => setForm({ ...form, max_failed_logins: Number(e.target.value) })} className={inputCls} />
          </div>
          <div>
            <label className="block font-medium text-slate-700 mb-1">Lockout Duration (Seconds)</label>
            <input type="number" min={15} max={3600} value={form.lockout_seconds} onChange={(e) => setForm({ ...form, lockout_seconds: Number(e.target.value) })} className={inputCls} />
          </div>
        </div>

        <div className="pt-2 space-y-2.5 text-xs">
          <label className="flex items-center gap-2 font-medium text-slate-700 cursor-pointer">
            <input type="checkbox" checked={form.allow_demo_by_default} onChange={(e) => setForm({ ...form, allow_demo_by_default: e.target.checked })} />
            <span>Enable Demo Mode by default when provisioning new colleges</span>
          </label>
          <label className="flex items-center gap-2 font-medium text-slate-700 cursor-pointer">
            <input type="checkbox" checked={form.maintenance_mode} onChange={(e) => setForm({ ...form, maintenance_mode: e.target.checked })} />
            <span>Maintenance mode flag</span>
          </label>
        </div>

        <div className="pt-3 border-t border-slate-100 flex justify-end">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-indigo-600 rounded-lg hover:bg-indigo-700 disabled:opacity-60 cursor-pointer"
          >
            <Save className="w-3.5 h-3.5" />
            <span>{saving ? 'Saving...' : 'Save Settings'}</span>
          </button>
        </div>
      </div>
    </form>
  );
};
