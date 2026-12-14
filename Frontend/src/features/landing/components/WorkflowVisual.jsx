import React from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { Check, FileText, FileVideo, Upload } from 'lucide-react';
import { STAGES } from '../data';

const EASE = [0.22, 1, 0.36, 1];

function UploadVisual() {
  return (
    <div className="w-full max-w-[300px]">
      <div className="rounded-xl border border-dashed border-cyan/25 bg-cyan/[0.03] p-6">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full border border-cyan/20 bg-[#081019]">
          <Upload className="h-5 w-5 text-cyan/80" />
        </div>
        <div className="mt-5 text-center">
          <div className="font-mono text-[9px] uppercase tracking-[0.24em] text-cyan/60">
            Recorded video
          </div>
          <div className="mt-2 font-display text-lg text-white/80">Workplace footage</div>
          <div className="mt-1 text-xs text-white/45">Analysis source</div>
        </div>
        <div className="mt-5 space-y-2">
          <div className="h-1 w-full rounded-full bg-white/[0.07]" />
          <div className="h-1 w-[72%] rounded-full bg-white/[0.05]" />
          <div className="h-1 w-[48%] rounded-full bg-white/[0.04]" />
        </div>
      </div>
      <div className="mt-4 flex items-center justify-center gap-2 font-mono text-[8px] uppercase tracking-[0.22em] text-white/25">
        <FileVideo className="h-3 w-3 text-cyan/40" />
        Source · recorded video
      </div>
    </div>
  );
}

function DetectionVisual() {
  return (
    <div className="relative h-[220px] w-full max-w-[330px] overflow-hidden rounded-lg border border-white/10 bg-[#050a10]">
      <div className="lp-grid absolute inset-0 opacity-40" />
      <div className="absolute inset-x-0 top-1/2 h-px bg-gradient-to-r from-transparent via-cyan/40 to-transparent" />
      <div className="absolute left-[12%] top-[24%] h-[42%] w-[21%] border border-cyan/45">
        <span className="absolute left-1 top-1 h-1.5 w-1.5 border-l border-t border-cyan/70" />
        <span className="absolute -top-4 left-0 font-mono text-[7px] uppercase tracking-[0.16em] text-cyan/60">
          Worker
        </span>
      </div>
      <div className="absolute left-[44%] top-[30%] h-[36%] w-[19%] border border-cyan/30">
        <span className="absolute right-1 top-1 h-1.5 w-1.5 border-r border-t border-cyan/60" />
      </div>
      <div className="absolute right-[12%] top-[18%] h-[31%] w-[17%] border border-cyan/60">
        <span className="absolute -top-4 left-0 font-mono text-[7px] uppercase tracking-[0.16em] text-cyan/70">
          PPE
        </span>
        <span className="absolute bottom-1 right-1 h-1.5 w-1.5 border-b border-r border-cyan/70" />
      </div>
      <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2">
        <span className="block h-4 w-px bg-cyan/30" />
        <span className="absolute left-1/2 top-1/2 h-px w-4 -translate-x-1/2 -translate-y-1/2 bg-cyan/30" />
      </div>
      <div className="absolute bottom-3 left-3 font-mono text-[7px] uppercase tracking-[0.2em] text-white/30">
        Detection frame
      </div>
      <div className="absolute bottom-3 right-3 font-mono text-[7px] uppercase tracking-[0.2em] text-white/30">
        Recorded video
      </div>
    </div>
  );
}

function HazardVisual() {
  return (
    <div className="w-full max-w-[330px]">
      <svg viewBox="0 0 330 230" className="w-full" role="presentation">
        <defs>
          <pattern id="lp-zone-grid" width="26" height="26" patternUnits="userSpaceOnUse">
            <path d="M26 0H0v26" fill="none" stroke="rgba(255,255,255,0.05)" strokeWidth="1" />
          </pattern>
          <linearGradient id="lp-zone-fill" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#55D6E8" stopOpacity="0.12" />
            <stop offset="100%" stopColor="#55D6E8" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        <rect width="330" height="230" fill="#050a10" />
        <rect width="330" height="230" fill="url(#lp-zone-grid)" />
        <polygon
          points="72,182 118,64 252,82 268,190"
          fill="url(#lp-zone-fill)"
          stroke="rgba(85,214,232,0.55)"
          strokeWidth="1.2"
          strokeDasharray="7 7"
        />
        <circle cx="174" cy="132" r="7" fill="#55D6E8" />
        <circle cx="174" cy="132" r="19" fill="none" stroke="rgba(85,214,232,0.35)" />
        <path d="M174 98v16M174 150v16M140 132h16M192 132h16" stroke="rgba(85,214,232,0.35)" />
        <path d="M72 182h196M72 182V64" stroke="rgba(255,255,255,0.08)" />
      </svg>
      <div className="mt-3 flex items-center justify-between font-mono text-[8px] uppercase tracking-[0.2em] text-white/30">
        <span>Configured hazard zone</span>
        <span className="text-cyan/50">Geometry</span>
      </div>
    </div>
  );
}

function ReportVisual() {
  return (
    <div className="w-full max-w-[290px] rounded-xl border border-white/10 bg-[#080d13] p-5">
      <div className="flex items-center justify-between">
        <span className="font-mono text-[8px] uppercase tracking-[0.22em] text-cyan/60">
          Safety report
        </span>
        <FileText className="h-4 w-4 text-cyan/60" />
      </div>
      <div className="mt-4 h-px bg-white/10" />
      <div className="mt-4 space-y-2">
        <div className="h-1.5 w-[78%] rounded-full bg-white/[0.12]" />
        <div className="h-1 w-full rounded-full bg-white/[0.05]" />
        <div className="h-1 w-[86%] rounded-full bg-white/[0.05]" />
        <div className="h-1 w-[62%] rounded-full bg-white/[0.04]" />
      </div>
      <div className="mt-4 rounded-md border border-white/[0.06] bg-white/[0.02] p-3">
        <svg viewBox="0 0 220 48" className="w-full" role="presentation">
          <path
            d="M2 38 34 30 66 34 98 18 130 26 162 12 194 20 218 8"
            fill="none"
            stroke="rgba(85,214,232,0.7)"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
          <path
            d="M2 38 34 30 66 34 98 18 130 26 162 12 194 20 218 8V48H2Z"
            fill="rgba(85,214,232,0.07)"
          />
        </svg>
      </div>
      <div className="mt-3 flex items-center gap-2 font-mono text-[8px] uppercase tracking-[0.18em] text-white/35">
        <Check className="h-3 w-3 text-safe/70" />
        Processed results
      </div>
    </div>
  );
}

const VISUALS = [UploadVisual, DetectionVisual, HazardVisual, ReportVisual];

export default function WorkflowVisual({ active }) {
  const reduceMotion = useReducedMotion();
  const ActiveVisual = VISUALS[active] || UploadVisual;

  return (
    <div className="relative rounded-2xl border border-white/[0.08] bg-[#0a1017] p-2 shadow-[0_40px_100px_-60px_rgba(0,0,0,0.95)]">
      <div className="flex items-center justify-between px-3 py-2.5">
        <div className="flex gap-1.5" aria-hidden="true">
          <span className="h-1.5 w-1.5 rounded-full bg-white/20" />
          <span className="h-1.5 w-1.5 rounded-full bg-white/10" />
          <span className="h-1.5 w-1.5 rounded-full bg-white/5" />
        </div>
        <span className="font-mono text-[9px] tracking-[0.24em] text-white/35">
          AI SENTINEL / WORKFLOW
        </span>
        <span className="font-mono text-[9px] text-cyan/70">{String(active + 1).padStart(2, '0')} / 04</span>
      </div>

      <div className="relative aspect-[4/3] overflow-hidden rounded-xl border border-white/[0.06] bg-[#070c12]">
        <div className="lp-grid absolute inset-0 opacity-30" />
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_45%,rgba(85,214,232,0.07),transparent_62%)]" />
        <AnimatePresence mode="wait">
          <motion.div
            key={active}
            className="absolute inset-0 flex items-center justify-center p-8"
            initial={reduceMotion ? false : { opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            exit={reduceMotion ? { opacity: 0 } : { opacity: 0, y: -12 }}
            transition={{ duration: reduceMotion ? 0 : 0.45, ease: EASE }}
          >
            <ActiveVisual />
          </motion.div>
        </AnimatePresence>

        <div aria-hidden="true" className="pointer-events-none absolute left-3 top-3 h-4 w-4 border-l border-t border-cyan/35" />
        <div aria-hidden="true" className="pointer-events-none absolute right-3 top-3 h-4 w-4 border-r border-t border-cyan/35" />
        <div aria-hidden="true" className="pointer-events-none absolute bottom-3 left-3 h-4 w-4 border-b border-l border-cyan/35" />
        <div aria-hidden="true" className="pointer-events-none absolute bottom-3 right-3 h-4 w-4 border-b border-r border-cyan/35" />

        <div className="absolute bottom-2.5 left-5 right-5 flex items-center justify-between font-mono text-[8px] uppercase tracking-[0.18em] text-white/35">
          <span>{STAGES[active].meta}</span>
          <span>{STAGES[active].num}</span>
        </div>
      </div>
    </div>
  );
}
