import React from 'react';

export default function HeroTechVisual() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute -right-28 bottom-[2%] z-0 hidden h-[620px] w-[620px] opacity-[0.62] [mask-image:radial-gradient(closest-side,black_38%,transparent_80%)] xl:block"
    >
      <div
        className="relative h-full w-full"
        style={{ transform: 'rotateX(58deg) rotateZ(-18deg)', transformStyle: 'preserve-3d' }}
      >
        <svg viewBox="0 0 600 600" className="h-full w-full overflow-visible">
          <defs>
            <linearGradient id="lp-ring-gradient" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#A2F0F5" stopOpacity="0.95" />
              <stop offset="55%" stopColor="#55D6E8" stopOpacity="0.55" />
              <stop offset="100%" stopColor="#78AFFF" stopOpacity="0.1" />
            </linearGradient>
            <radialGradient id="lp-ring-core" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#55D6E8" stopOpacity="0.28" />
              <stop offset="100%" stopColor="#55D6E8" stopOpacity="0" />
            </radialGradient>
          </defs>

          <circle cx="300" cy="300" r="230" fill="url(#lp-ring-core)" />

          <g className="lp-ring-slow">
            <circle
              cx="300"
              cy="300"
              r="248"
              fill="none"
              stroke="rgba(85,214,232,0.16)"
              strokeWidth="1"
              strokeDasharray="2 13"
            />
            <circle
              cx="300"
              cy="300"
              r="248"
              fill="none"
              stroke="url(#lp-ring-gradient)"
              strokeWidth="1.6"
              strokeDasharray="128 530"
              strokeLinecap="round"
            />
            <circle
              cx="300"
              cy="300"
              r="258"
              fill="none"
              stroke="rgba(85,214,232,0.1)"
              strokeWidth="1"
              strokeDasharray="1 7"
            />
          </g>

          <g className="lp-ring-reverse">
            <circle
              cx="300"
              cy="300"
              r="186"
              fill="none"
              stroke="rgba(162,240,245,0.22)"
              strokeWidth="1"
              strokeDasharray="3 14"
            />
            <path
              d="M300 114 A186 186 0 0 1 486 300"
              fill="none"
              stroke="url(#lp-ring-gradient)"
              strokeWidth="2"
              strokeLinecap="round"
              opacity="0.8"
            />
          </g>

          <g className="lp-arc">
            <path
              d="M300 66 A234 234 0 0 1 534 300"
              fill="none"
              stroke="url(#lp-ring-gradient)"
              strokeWidth="1.4"
              strokeLinecap="round"
              opacity="0.6"
            />
          </g>

          <g stroke="rgba(162,240,245,0.42)" strokeWidth="1" fill="none">
            <path d="M300 38v30M300 532v30M38 300h30M532 300h30" />
            <path d="M300 300 L442 158" strokeDasharray="3 6" opacity="0.55" />
            <circle cx="300" cy="300" r="7" />
            <circle cx="300" cy="300" r="2.5" fill="#A2F0F5" stroke="none" />
          </g>

          <g opacity="0.55">
            <path
              d="M202 336 L292 252 L408 300 L382 418 L246 424 Z"
              fill="rgba(85,214,232,0.04)"
              stroke="rgba(85,214,232,0.4)"
              strokeWidth="1"
              strokeDasharray="7 7"
            />
            <circle cx="302" cy="342" r="4" fill="#55D6E8" />
            <circle cx="302" cy="342" r="13" fill="none" stroke="rgba(85,214,232,0.4)" />
          </g>

          <g stroke="rgba(85,214,232,0.2)" strokeWidth="1" fill="none" opacity="0.7">
            <path d="M356 126h86v66M356 192h-14M442 126h14" />
            <path d="M184 208h-70v54M184 262h12M114 208v-14" />
          </g>
        </svg>
      </div>

      <div className="absolute bottom-[20%] right-[13%] rounded-md border border-cyan/20 bg-[#061019]/70 px-3.5 py-2.5 backdrop-blur-sm">
        <div className="flex items-center gap-2">
          <span className="h-1.5 w-1.5 rounded-full bg-cyan shadow-[0_0_10px_rgba(85,214,232,0.9)]" />
          <span className="font-mono text-[9px] uppercase tracking-[0.22em] text-cyan/75">
            Hazard-Zone Geometry
          </span>
        </div>
        <div className="mt-1.5 font-mono text-[8px] uppercase tracking-[0.2em] text-white/30">
          Configured areas · recorded video
        </div>
      </div>
    </div>
  );
}
