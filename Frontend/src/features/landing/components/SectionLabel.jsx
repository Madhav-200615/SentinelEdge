import React from 'react';

export default function SectionLabel({ index, children, className = '' }) {
  return (
    <div className={`flex items-center gap-3 ${className}`}>
      <span className="font-mono text-[10px] tracking-[0.24em] text-cyan/80">{index}</span>
      <span className="h-px w-8 bg-gradient-to-r from-cyan/60 to-transparent" aria-hidden="true" />
      <span className="font-mono text-[10px] uppercase tracking-[0.28em] text-white/45">
        {children}
      </span>
    </div>
  );
}
