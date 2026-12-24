import React from 'react';

interface BrandLogoProps {
  compact?: boolean;
  subtitle?: string;
  tone?: 'dark' | 'adaptive';
}

export const BrandLogo: React.FC<BrandLogoProps> = ({
  compact = false,
  subtitle = 'AI-Powered Cyberbullying Detection & Prevention',
  tone = 'dark',
}) => {
  const titleClass = tone === 'adaptive' ? 'text-[var(--hl-text)]' : 'text-white';
  const subClass = tone === 'adaptive' ? 'text-[var(--hl-text-secondary)]' : 'text-slate-400';
  return (
    <div className="inline-flex items-center gap-3 select-none">
      <div className="relative shrink-0">
        <svg
          width="34"
          height="34"
          viewBox="0 0 36 36"
          fill="none"
          aria-hidden="true"
          className="block"
        >
          <defs>
            <linearGradient id="hlShieldBorder" x1="4" y1="3" x2="32" y2="33" gradientUnits="userSpaceOnUse">
              <stop stopColor="#60A5FA" />
              <stop offset="1" stopColor="#8B5CF6" />
            </linearGradient>
          </defs>
          <path
            d="M18 2.75L5 8.1V17.4C5 25.3 10.55 32.35 18 34.15C25.45 32.35 31 25.3 31 17.4V8.1L18 2.75Z"
            fill="#0D172B"
            stroke="url(#hlShieldBorder)"
            strokeWidth="2"
          />
          {/* Comment bubble & protective lock inside shield */}
          <rect x="11.5" y="11" width="13" height="9" rx="2.2" fill="#17294A" stroke="#60A5FA" strokeWidth="1.4" />
          <path d="M14.5 14.5H21.5M14.5 17H19" stroke="#93C5FD" strokeWidth="1.3" strokeLinecap="round" />
          <rect x="13.5" y="21.5" width="9" height="6.2" rx="1.4" fill="url(#hlShieldBorder)" />
          <path d="M15.8 21.5V19.9C15.8 18.7 16.8 17.7 18 17.7C19.2 17.7 20.2 18.7 20.2 19.9V21.5" stroke="#E0E7FF" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
      </div>
      {!compact && (
        <div className="flex flex-col leading-tight min-w-0">
          <span className={`text-[16px] font-bold tracking-tight ${titleClass}`}>HarmLock</span>
          <span className={`text-[10.5px] font-medium leading-snug line-clamp-2 max-w-[170px] ${subClass}`}>
            {subtitle}
          </span>
        </div>
      )}
    </div>
  );
};
