import React from 'react';

interface CyberBackgroundProps {
  variant?: 'auth' | 'panel' | 'empty';
  className?: string;
}

/**
 * Subtle cybersecurity SVG backdrop featuring abstract digital shields,
 * network nodes/connections, message bubbles, warning markers, and cyber grid.
 */
export const CyberBackground: React.FC<CyberBackgroundProps> = ({
  variant = 'auth',
  className = '',
}) => {
  if (variant === 'empty') {
    return (
      <svg
        viewBox="0 0 360 180"
        fill="none"
        aria-hidden="true"
        className={`pointer-events-none select-none ${className}`}
      >
        <defs>
          <linearGradient id="hlEmptyShield" x1="120" y1="20" x2="240" y2="160" gradientUnits="userSpaceOnUse">
            <stop stopColor="#3B82F6" stopOpacity="0.28" />
            <stop offset="1" stopColor="#7C3AED" stopOpacity="0.16" />
          </linearGradient>
        </defs>
        {/* Subtle cyber grid */}
        <path
          d="M20 40H340M20 90H340M20 140H340M80 16V164M180 16V164M280 16V164"
          stroke="#3B82F6"
          strokeOpacity="0.09"
          strokeDasharray="3 4"
        />
        {/* Network nodes */}
        <path
          d="M54 118L118 68L180 90L242 62L306 112"
          stroke="#60A5FA"
          strokeOpacity="0.26"
          strokeWidth="1.25"
        />
        <circle cx="54" cy="118" r="3.5" fill="#3B82F6" fillOpacity="0.5" />
        <circle cx="118" cy="68" r="4" fill="#8B5CF6" fillOpacity="0.55" />
        <circle cx="242" cy="62" r="4" fill="#3B82F6" fillOpacity="0.55" />
        <circle cx="306" cy="112" r="3.5" fill="#8B5CF6" fillOpacity="0.5" />
        {/* Message bubble left */}
        <rect x="44" y="42" width="46" height="28" rx="7" stroke="#60A5FA" strokeOpacity="0.28" strokeWidth="1.2" />
        <path d="M54 53H78M54 60H70" stroke="#60A5FA" strokeOpacity="0.28" strokeWidth="1.4" strokeLinecap="round" />
        {/* Warning triangle right */}
        <path
          d="M294 42L310 70H278L294 42Z"
          stroke="#F59E0B"
          strokeOpacity="0.32"
          strokeWidth="1.3"
          strokeLinejoin="round"
        />
        <path d="M294 52V60" stroke="#F59E0B" strokeOpacity="0.4" strokeWidth="1.5" strokeLinecap="round" />
        {/* Center digital shield */}
        <path
          d="M180 28L136 46V84C136 115.5 155 142 180 152C205 142 224 115.5 224 84V46L180 28Z"
          fill="url(#hlEmptyShield)"
          stroke="#60A5FA"
          strokeOpacity="0.42"
          strokeWidth="1.5"
        />
        <path
          d="M167 86L176 95L195 76"
          stroke="#93C5FD"
          strokeOpacity="0.7"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    );
  }

  if (variant === 'panel') {
    return (
      <svg
        viewBox="0 0 800 220"
        fill="none"
        preserveAspectRatio="xMidYMid slice"
        aria-hidden="true"
        className={`pointer-events-none select-none ${className}`}
      >
        <path
          d="M0 55H800M0 110H800M0 165H800M160 0V220M320 0V220M480 0V220M640 0V220"
          stroke="#3B82F6"
          strokeOpacity="0.06"
        />
        <path
          d="M40 160L170 90L310 135L475 55L630 120L760 45"
          stroke="#6366F1"
          strokeOpacity="0.2"
          strokeWidth="1.2"
          strokeDasharray="4 4"
        />
        <circle cx="170" cy="90" r="3.5" fill="#3B82F6" fillOpacity="0.35" />
        <circle cx="310" cy="135" r="3" fill="#8B5CF6" fillOpacity="0.35" />
        <circle cx="475" cy="55" r="4" fill="#3B82F6" fillOpacity="0.4" />
        <circle cx="630" cy="120" r="3.5" fill="#8B5CF6" fillOpacity="0.35" />
        <path
          d="M695 40L655 56V90C655 117 672 139 695 148C718 139 735 117 735 90V56L695 40Z"
          stroke="#3B82F6"
          strokeOpacity="0.18"
          strokeWidth="1.5"
        />
      </svg>
    );
  }

  return (
    <svg
      viewBox="0 0 900 760"
      fill="none"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
      className={`pointer-events-none select-none ${className}`}
    >
      <defs>
        <radialGradient id="hlAuthGlowA" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(220 180) rotate(45) scale(340)">
          <stop stopColor="#3B82F6" stopOpacity="0.22" />
          <stop offset="1" stopColor="#3B82F6" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="hlAuthGlowB" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(690 540) rotate(45) scale(320)">
          <stop stopColor="#7C3AED" stopOpacity="0.2" />
          <stop offset="1" stopColor="#7C3AED" stopOpacity="0" />
        </radialGradient>
      </defs>

      <rect width="900" height="760" fill="url(#hlAuthGlowA)" />
      <rect width="900" height="760" fill="url(#hlAuthGlowB)" />

      {/* Abstract Cyber Grid */}
      <g stroke="#60A5FA" strokeOpacity="0.07" strokeWidth="1">
        <path d="M0 120H900M0 240H900M0 360H900M0 480H900M0 600H900" />
        <path d="M150 0V760M300 0V760M450 0V760M600 0V760M750 0V760" />
      </g>

      {/* Network connection lines & nodes */}
      <g stroke="#60A5FA" strokeOpacity="0.2" strokeWidth="1.2">
        <path d="M90 150L230 95L385 185L545 105L735 190L830 115" />
        <path d="M120 560L265 495L430 590L610 510L785 605" />
        <path d="M230 95L265 495M545 105L610 510" strokeDasharray="4 6" />
      </g>
      <g fill="#60A5FA" fillOpacity="0.45">
        <circle cx="90" cy="150" r="4" />
        <circle cx="230" cy="95" r="5" />
        <circle cx="385" cy="185" r="4" />
        <circle cx="545" cy="105" r="5" />
        <circle cx="735" cy="190" r="4" />
        <circle cx="265" cy="495" r="4.5" />
        <circle cx="610" cy="510" r="4.5" />
      </g>

      {/* Subtle floating comment bubbles */}
      <g stroke="#8B5CF6" strokeOpacity="0.24" strokeWidth="1.3">
        <rect x="78" y="295" width="96" height="52" rx="12" />
        <path d="M96 315H152M96 328H134" strokeLinecap="round" />
        <rect x="695" y="290" width="110" height="56" rx="12" />
        <path d="M715 312H782M715 325H758" strokeLinecap="round" />
      </g>

      {/* Subtle warning symbols */}
      <g stroke="#F59E0B" strokeOpacity="0.22" strokeWidth="1.4" strokeLinejoin="round">
        <path d="M720 445L742 483H698L720 445Z" />
        <path d="M720 459V470" strokeLinecap="round" />
      </g>

      {/* Subtle digital shield watermark */}
      <path
        d="M450 225L365 260V345C365 410 403 465 450 486C497 465 535 410 535 345V260L450 225Z"
        stroke="#3B82F6"
        strokeOpacity="0.16"
        strokeWidth="1.8"
      />
      <path
        d="M450 250L385 277V342C385 394 414 438 450 455C486 438 515 394 515 342V277L450 250Z"
        stroke="#8B5CF6"
        strokeOpacity="0.12"
        strokeWidth="1.2"
        strokeDasharray="5 5"
      />
    </svg>
  );
};
