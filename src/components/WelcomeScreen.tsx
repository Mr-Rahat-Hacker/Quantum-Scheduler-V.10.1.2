import React, { useState } from 'react';
import { ArrowRight, FlaskConical, Rocket } from 'lucide-react';
import type { EnvMode } from '../types';

interface WelcomeScreenProps {
  collegeName: string;
  onSelectMode: (mode: EnvMode) => Promise<void>;
}

export const WelcomeScreen: React.FC<WelcomeScreenProps> = ({ collegeName, onSelectMode }) => {
  const [busyMode, setBusyMode] = useState<EnvMode | null>(null);

  const choose = async (mode: EnvMode) => {
    setBusyMode(mode);
    try {
      await onSelectMode(mode);
    } finally {
      setBusyMode(null);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
      <div className="w-full max-w-4xl space-y-8">
        <div className="text-center space-y-3 max-w-xl mx-auto">
          <div className="inline-flex items-center justify-center gap-2.5">
            <img
              src="/QuantumSchedule.png"
              alt="Quantum Scheduler"
              referrerPolicy="no-referrer"
              className="w-9 h-9 rounded-lg object-contain border border-slate-200 bg-white"
              onError={(e) => {
                (e.currentTarget as HTMLImageElement).style.display = 'none';
              }}
            />
            <span className="text-sm font-semibold text-slate-600">{collegeName}</span>
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-slate-900">
            Welcome to Quantum Scheduler
          </h1>
          <p className="text-base text-slate-600 leading-relaxed">
            Explore the platform with sample data or start setting up your own college.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-stretch">
          {/* Option 1: Explore Demo Data */}
          <div className="bg-white border border-slate-200 rounded-xl p-7 flex flex-col justify-between gap-6">
            <div className="space-y-4">
              <div className="w-10 h-10 rounded-lg bg-amber-50 border border-amber-200 flex items-center justify-center">
                <FlaskConical className="w-5 h-5 text-amber-700" />
              </div>
              <div>
                <p className="text-xs font-medium text-amber-800">Option 1 · Sandbox Environment</p>
                <h2 className="text-xl font-semibold text-slate-900 mt-1">Explore Demo Data</h2>
                <p className="text-sm text-slate-600 mt-2 leading-relaxed">
                  Practice with a complete fictional engineering college in your own isolated demo database. Changes never affect your live college data.
                </p>
              </div>
              <ul className="text-xs text-slate-600 space-y-1.5 pt-2 border-t border-slate-100">
                <li>3 departments · 6 courses · 36 subjects</li>
                <li>20 fictional faculty members (regular &amp; visiting timings)</li>
                <li>8 classrooms · 4 laboratories · Mon–Sat with breaks</li>
                <li>Pre-generated Draft &amp; Published clash-free timetables</li>
              </ul>
            </div>

            <button
              type="button"
              disabled={busyMode !== null}
              onClick={() => choose('demo')}
              className="w-full inline-flex items-center justify-center gap-2 px-5 py-2.5 text-sm font-semibold text-amber-950 bg-amber-400 hover:bg-amber-500 rounded-lg transition-colors disabled:opacity-60 whitespace-nowrap cursor-pointer"
            >
              <span>{busyMode === 'demo' ? 'Preparing Demo Sandbox...' : 'Explore Demo Data'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>

          {/* Option 2: Start Fresh */}
          <div className="bg-white border border-slate-200 rounded-xl p-7 flex flex-col justify-between gap-6">
            <div className="space-y-4">
              <div className="w-10 h-10 rounded-lg bg-indigo-50 border border-indigo-100 flex items-center justify-center">
                <Rocket className="w-5 h-5 text-indigo-600" />
              </div>
              <div>
                <p className="text-xs font-medium text-indigo-700">Option 2 · Live College Workspace</p>
                <h2 className="text-xl font-semibold text-slate-900 mt-1">Start Fresh</h2>
                <p className="text-sm text-slate-600 mt-2 leading-relaxed">
                  Go straight to your clean live database with a guided 9-step setup checklist and downloadable CSV templates.
                </p>
              </div>
              <ul className="text-xs text-slate-600 space-y-1.5 pt-2 border-t border-slate-100">
                <li>Step-by-step setup with progress tracking</li>
                <li>Sample CSV templates for instant import</li>
                <li>Skip anytime and resume later from Overview</li>
                <li>Switch to Demo Mode later from the header</li>
              </ul>
            </div>

            <button
              type="button"
              disabled={busyMode !== null}
              onClick={() => choose('live')}
              className="w-full inline-flex items-center justify-center gap-2 px-5 py-2.5 text-sm font-semibold text-white bg-indigo-600 hover:bg-indigo-700 rounded-lg transition-colors disabled:opacity-60 whitespace-nowrap cursor-pointer"
            >
              <span>{busyMode === 'live' ? 'Opening Live Workspace...' : 'Start Fresh'}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>

        <p className="text-center text-xs text-slate-500">
          You can switch between Demo Mode and Live Mode at any time from the application header.
        </p>
      </div>
    </div>
  );
};
