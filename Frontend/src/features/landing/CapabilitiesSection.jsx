import React from 'react';
import { HardHat } from 'lucide-react';
import Reveal from '../../components/ui/Reveal';
import SectionLabel from './components/SectionLabel';
import { CAPABILITIES } from './data';

function CapabilityCard({ capability }) {
  const Icon = capability.icon;

  return (
    <article className="lp-card lp-lift group relative flex h-full min-h-[286px] flex-col overflow-hidden rounded-2xl p-6 md:p-7">
      <span
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-8 top-0 h-px bg-gradient-to-r from-transparent via-cyan/40 to-transparent opacity-0 transition-opacity duration-500 group-hover:opacity-100"
      />
      <div className="flex items-start justify-between">
        <div className="relative flex h-11 w-11 items-center justify-center rounded-xl border border-cyan/15 bg-cyan/[0.05]">
          <Icon className="h-5 w-5 text-cyan/85" />
          <span className="absolute inset-0 rounded-xl ring-1 ring-inset ring-white/[0.04]" />
        </div>
        <span className="font-mono text-[10px] tracking-[0.2em] text-white/20 transition-colors duration-300 group-hover:text-cyan/50">
          {capability.index}
        </span>
      </div>

      <h3 className="mt-7 font-display text-xl font-medium tracking-[-0.01em] text-white/90 md:text-[22px]">
        {capability.title}
      </h3>
      <p className="mt-3 text-[14px] leading-relaxed text-white/50">{capability.body}</p>

      {capability.feature ? (
        <div className="mt-auto pt-8">
          <div className="flex items-center gap-4 rounded-xl border border-white/[0.06] bg-white/[0.02] p-4">
            <div className="relative flex h-14 w-14 shrink-0 items-center justify-center rounded-lg border border-cyan/20 bg-cyan/[0.04]">
              <HardHat className="h-6 w-6 text-cyan/80" />
              <span className="absolute left-1.5 top-1.5 h-1.5 w-1.5 border-l border-t border-cyan/50" />
              <span className="absolute bottom-1.5 right-1.5 h-1.5 w-1.5 border-b border-r border-cyan/50" />
            </div>
            <div>
              <p className="font-mono text-[9px] uppercase tracking-[0.2em] text-white/35">
                PPE categories
              </p>
              <p className="mt-1.5 text-sm text-white/60">
                Helmets · safety vests · configured categories
              </p>
            </div>
          </div>
        </div>
      ) : (
        <div className="mt-auto flex items-center gap-4 pt-7">
          <span className="h-px flex-1 bg-gradient-to-r from-white/10 to-transparent" aria-hidden="true" />
          <span className="font-mono text-[9px] uppercase tracking-[0.18em] text-white/25">
            Capability / {capability.index}
          </span>
        </div>
      )}
    </article>
  );
}

export default function CapabilitiesSection() {
  return (
    <section
      id="capabilities"
      aria-labelledby="capabilities-heading"
      className="relative overflow-hidden py-24 md:py-32 lg:py-36"
    >
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="lp-grid absolute inset-0 opacity-[0.3]" />
        <div className="absolute left-1/2 top-0 h-[480px] w-[760px] -translate-x-1/2 rounded-full bg-cyan/[0.055] blur-[150px]" />
        <div className="absolute -right-24 bottom-0 h-[360px] w-[360px] rounded-full bg-info/[0.05] blur-[130px]" />
      </div>

      <div className="relative mx-auto max-w-7xl px-6 lg:px-8">
        <Reveal>
          <SectionLabel index="02">Capabilities</SectionLabel>
          <div className="mt-6 grid gap-8 lg:grid-cols-12 lg:items-end">
            <h2
              id="capabilities-heading"
              className="lp-balance font-display text-[clamp(2.2rem,4.8vw,4.3rem)] font-semibold leading-[1.02] tracking-[-0.035em] text-white lg:col-span-7"
            >
              Safety Intelligence, <span className="lp-text-gradient">Connected.</span>
            </h2>
            <p className="max-w-xl text-[15px] leading-relaxed text-white/50 lg:col-span-5 lg:justify-self-end">
              AI Sentinel brings workplace video analysis, worker tracking and safety intelligence
              into one monitoring workflow.
            </p>
          </div>
        </Reveal>

        <div className="mt-14 grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-6">
          {CAPABILITIES.map((capability, index) => (
            <Reveal
              key={capability.id}
              className={capability.span}
              delay={index * 0.055}
              y={24}
              amount={0.12}
            >
              <CapabilityCard capability={capability} />
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}
