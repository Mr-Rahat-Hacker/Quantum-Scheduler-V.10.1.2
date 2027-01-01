import React, { useState } from 'react';

interface BrandLogoProps {
  variant?: 'full' | 'icon' | 'wordmark';
  className?: string;
}

const LOGO_ASSETS = {
  full: '/assets/aistudio/5b8d6f81-46d1-4ce2-b605-f018a62fdaa3_22da943f.png',
  icon: '/assets/aistudio/LOGO_665f1222.png',
  wordmark: '/assets/aistudio/LOGO1_42123741.png',
} as const;

export const BrandLogo: React.FC<BrandLogoProps> = ({ variant = 'full', className = '' }) => {
  const [failed, setFailed] = useState(false);

  if (failed) {
    if (variant === 'icon') {
      return (
        <span
          className={`inline-flex items-center justify-center w-8 h-8 rounded-md bg-sky-800 text-white font-bold text-xs tracking-tight shrink-0 ${className}`}
          aria-label="Quantum Schedulers"
        >
          QS
        </span>
      );
    }
    return (
      <span
        className={`inline-flex items-center font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0 ${className}`}
      >
        Quantum Schedulers
      </span>
    );
  }

  const defaultSizing =
    variant === 'icon'
      ? 'h-8 w-8 object-contain shrink-0'
      : variant === 'wordmark'
        ? 'h-7 w-auto object-contain shrink-0'
        : 'h-8 w-auto max-w-full object-contain shrink-0';

  return (
    <img
      src={LOGO_ASSETS[variant]}
      alt="Quantum Schedulers"
      referrerPolicy="no-referrer"
      onError={() => setFailed(true)}
      className={`${defaultSizing} ${className}`}
    />
  );
};
