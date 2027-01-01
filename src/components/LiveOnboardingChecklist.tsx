import React, { useState } from 'react';
import {
  CheckCircle2,
  Circle,
  Download,
  HelpCircle,
  ArrowRight,
  SkipForward,
  RotateCcw,
} from 'lucide-react';
import { api } from '../api';
import type { NavSection, OnboardingStatus, OnboardingStep, TableName } from '../types';

interface LiveOnboardingChecklistProps {
  onboarding: OnboardingStatus;
  onNavigate: (section: NavSection, tab?: TableName) => void;
  onToggleSkip: (skipped: boolean) => Promise<void>;
  onMarkAvailabilityReviewed: () => Promise<void>;
}

export const LiveOnboardingChecklist: React.FC<LiveOnboardingChecklistProps> = ({
  onboarding,
  onNavigate,
  onToggleSkip,
  onMarkAvailabilityReviewed,
}) => {
  const [openTooltipId, setOpenTooltipId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const handleAction = async (step: OnboardingStep) => {
    onNavigate(step.target_section, step.target_tab);
  };

  if (onboarding.all_completed && onboarding.skipped) {
    return null;
  }

  if (onboarding.skipped) {
    return (
      <div className="bg-white border border-slate-200 rounded-xl px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="text-sm text-slate-700">
          <span className="font-semibold text-slate-900">College Setup Checklist</span>
          <span className="mx-2 text-slate-300">·</span>
          <span className="font-mono tabular-nums text-xs text-slate-600">
            {onboarding.completed_count}/{onboarding.total_steps} completed ({onboarding.progress_pct}%)
          </span>
        </div>
        <button
          type="button"
          onClick={async () => {
            setBusy(true);
            try {
              await onToggleSkip(false);
            } finally {
              setBusy(false);
            }
          }}
          disabled={busy}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-indigo-700 bg-indigo-50 rounded-lg hover:bg-indigo-100 whitespace-nowrap shrink-0 cursor-pointer"
        >
          <RotateCcw className="w-3.5 h-3.5" />
          <span>Resume Setup</span>
        </button>
      </div>
    );
  }

  return (
    <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
      <div className="px-6 py-4 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-slate-900">Live Mode Setup Checklist</h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Complete these steps to configure your college and generate your first clash-free timetable.
          </p>
        </div>
        <div className="flex items-center gap-4 shrink-0">
          <div className="text-right">
            <p className="text-xs font-mono tabular-nums font-semibold text-slate-900">
              {onboarding.progress_pct}% Complete
            </p>
            <p className="text-[11px] font-mono tabular-nums text-slate-500">
              {onboarding.completed_count} of {onboarding.total_steps} steps
            </p>
          </div>
          {!onboarding.all_completed && (
            <button
              type="button"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await onToggleSkip(true);
                } finally {
                  setBusy(false);
                }
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-slate-600 bg-slate-100 hover:bg-slate-200 rounded-lg whitespace-nowrap shrink-0 cursor-pointer"
            >
              <SkipForward className="w-3.5 h-3.5" />
              <span>Skip for Now</span>
            </button>
          )}
        </div>
      </div>

      {/* Progress Bar */}
      <div className="h-1.5 bg-slate-100 w-full">
        <div
          className="h-full bg-indigo-600 transition-all duration-300"
          style={{ width: `${onboarding.progress_pct}%` }}
        />
      </div>

      <ul className="divide-y divide-slate-100">
        {onboarding.steps.map((step) => {
          const tipOpen = openTooltipId === step.id;
          return (
            <li key={step.id} className="px-6 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 hover:bg-slate-50/70">
              <div className="flex items-start gap-3 min-w-0">
                {step.completed ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 mt-0.5 shrink-0" />
                ) : (
                  <Circle className="w-4 h-4 text-slate-300 mt-0.5 shrink-0" />
                )}
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <span className="text-xs font-mono text-slate-400">Step {step.step}</span>
                    <span
                      className={`text-sm font-medium ${
                        step.completed ? 'text-slate-500 line-through' : 'text-slate-900'
                      }`}
                    >
                      {step.title}
                    </span>
                    <button
                      type="button"
                      onClick={() => setOpenTooltipId(tipOpen ? null : step.id)}
                      title={step.tooltip}
                      aria-label={`Help for ${step.title}`}
                      className="text-slate-400 hover:text-indigo-600 cursor-pointer"
                    >
                      <HelpCircle className="w-3.5 h-3.5" />
                    </button>
                  </div>
                  {tipOpen && (
                    <p className="text-xs text-slate-600 mt-1 max-w-xl">{step.tooltip}</p>
                  )}
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0 pl-7 sm:pl-0">
                {step.csv_table && (
                  <a
                    href={api.sampleCsvUrl(step.csv_table)}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-slate-600 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 whitespace-nowrap"
                  >
                    <Download className="w-3 h-3" />
                    <span>Template CSV</span>
                  </a>
                )}
                {step.id === 'availability' && !step.completed && (
                  <button
                    type="button"
                    disabled={busy}
                    onClick={async () => {
                      setBusy(true);
                      try {
                        await onMarkAvailabilityReviewed();
                      } finally {
                        setBusy(false);
                      }
                    }}
                    className="px-2.5 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-lg hover:bg-slate-50 whitespace-nowrap cursor-pointer"
                  >
                    All Full-Time
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => handleAction(step)}
                  className={`inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-lg whitespace-nowrap cursor-pointer ${
                    step.completed
                      ? 'text-slate-600 bg-slate-100 hover:bg-slate-200'
                      : 'text-indigo-700 bg-indigo-50 hover:bg-indigo-100'
                  }`}
                >
                  <span>{step.completed ? 'Review' : 'Open'}</span>
                  <ArrowRight className="w-3 h-3" />
                </button>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
};
