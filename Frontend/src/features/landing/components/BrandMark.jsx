import React from 'react';

export default function BrandMark({ className = '', markClassName = '' }) {
  return (
    <span className={`inline-flex items-center gap-3 ${className}`}>
      <svg viewBox="0 0 40 40" className={`h-8 w-8 ${markClassName}`} aria-hidden="true">
        <path
          d="M20 3.5 33.5 11v10.6c0 7.2-5.4 12.4-13.5 15.1C11.9 34 6.5 28.8 6.5 21.6V11L20 3.5Z"
          fill="rgba(85,214,232,0.06)"
          stroke="rgba(85,214,232,0.65)"
          strokeWidth="1.2"
        />
        <circle cx="20" cy="20" r="6.2" fill="none" stroke="rgba(162,240,245,0.85)" strokeWidth="1.2" />
        <circle cx="20" cy="20" r="1.9" fill="#A2F0F5" />
        <path
          d="M20 10.3v3.4M20 26.3v3.4M10.3 20h3.4M26.3 20h3.4"
          stroke="rgba(85,214,232,0.7)"
          strokeWidth="1.2"
          strokeLinecap="round"
        />
      </svg>
      <span className="flex items-baseline gap-1.5 font-display text-[15px] font-semibold uppercase tracking-[0.18em] text-white">
        <span className="text-cyan/90">AI</span>
        <span>Sentinel</span>
      </span>
    </span>
  );
}
