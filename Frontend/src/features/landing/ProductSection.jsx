import React, { useRef } from 'react';
import { motion, useReducedMotion, useScroll, useTransform } from 'framer-motion';
import { Check, Info, LockKeyhole, ScanEye } from 'lucide-react';
import Reveal from '../../components/ui/Reveal';
import SectionLabel from './components/SectionLabel';
import { PRODUCT_POINTS } from './data';

function BrowserFrame() {
  return (
    <figure className="relative">
      <div className="overflow-hidden rounded-2xl border border-white/[0.09] bg-gradient-to-b from-[#18222e] to-[#0a0f15] p-2 shadow-[0_60px_140px_-60px_rgba(0,0,0,0.95)]">
        <div className="flex items-center gap-3 border-b border-white/[0.06] px-3 pb-2.5">
          <div className="flex gap-1.5" aria-hidden="true">
            <span className="h-2 w-2 rounded-full bg-white/15" />
            <span className="h-2 w-2 rounded-full bg-white/10" />
            <span className="h-2 w-2 rounded-full bg-white/[0.07]" />
          </div>
          <div className="mx-auto flex items-center gap-2 rounded-md border border-white/[0.05] bg-black/25 px-4 py-1.5 font-mono text-[9px] tracking-[0.06em] text-white/35">
            <LockKeyhole className="h-2.5 w-2.5 text-cyan/50" />
            ai-sentinel / command-center
          </div>
          <span className="w-10" aria-hidden="true" />
        </div>

        <div className="relative aspect-[16/10] overflow-hidden rounded-lg border border-white/[0.05] bg-[#060a0f]">
          <div className="lp-grid absolute inset-0 opacity-30" />
          <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_42%,rgba(85,214,232,0.09),transparent_58%)]" />
          <div aria-hidden="true" className="absolute left-4 top-4 h-5 w-5 border-l border-t border-cyan/30" />
          <div aria-hidden="true" className="absolute right-4 top-4 h-5 w-5 border-r border-t border-cyan/30" />
          <div aria-hidden="true" className="absolute bottom-4 left-4 h-5 w-5 border-b border-l border-cyan/30" />
          <div aria-hidden="true" className="absolute bottom-4 right-4 h-5 w-5 border-b border-r border-cyan/30" />

          <div className="relative flex h-full flex-col items-center justify-center px-8 text-center">
            <div className="relative flex h-16 w-16 items-center justify-center rounded-2xl border border-cyan/20 bg-cyan/[0.05]">
              <ScanEye className="h-7 w-7 text-cyan/70" />
              <span className="absolute inset-[-10px] rounded-[22px] border border-cyan/[0.08]" />
            </div>
            <p className="mt-6 font-mono text-[9px] uppercase tracking-[0.28em] text-cyan/60">
              Command Center preview
            </p>
            <h3 className="mt-3 font-display text-xl font-medium text-white/85 md:text-2xl">
              Product capture coming soon
            </h3>
            <p className="mt-3 max-w-md text-xs leading-relaxed text-white/40 md:text-sm">
              A genuine screenshot of the AI Sentinel Command Center will appear here. No simulated
              detections, incidents or metrics are shown.
            </p>
            <span className="mt-6 rounded-full border border-white/10 bg-white/[0.03] px-3 py-1 font-mono text-[8px] uppercase tracking-[0.2em] text-white/30">
              Awaiting genuine capture
            </span>
          </div>

          <div className="absolute bottom-3 left-5 font-mono text-[7px] tracking-[0.18em] text-white/20">
            AI-SENTINEL / UI
          </div>
          <div className="absolute bottom-3 right-5 font-mono text-[7px] tracking-[0.18em] text-white/20">
            RECORDED VIDEO WORKFLOW
          </div>
        </div>
      </div>

      <figcaption className="mt-4 flex items-center justify-between gap-4 font-mono text-[8px] uppercase tracking-[0.18em] text-white/30 md:text-[9px]">
        <span>Command Center — supervisor workspace</span>
        <span className="text-cyan/45">Screenshot slot pending</span>
      </figcaption>
    </figure>
  );
}

export default function ProductSection() {
  const frameRef = useRef(null);
  const reduceMotion = useReducedMotion();
  const { scrollYProgress } = useScroll({
    target: frameRef,
    offset: ['start 92%', 'center 58%'],
  });
  const rotateX = useTransform(scrollYProgress, [0, 1], [7, 0]);
  const scale = useTransform(scrollYProgress, [0, 1], [0.965, 1]);
  const y = useTransform(scrollYProgress, [0, 1], [28, 0]);
  const frameStyle = reduceMotion
    ? undefined
    : { rotateX, scale, y, transformPerspective: 1400 };

  return (
    <section
      id="product"
      aria-labelledby="product-heading"
      className="relative overflow-hidden py-24 md:py-32 lg:py-36"
    >
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute left-1/2 top-0 h-[420px] w-[760px] -translate-x-1/2 rounded-full bg-info/[0.05] blur-[150px]" />
        <div className="lp-grid absolute inset-0 opacity-[0.22]" />
      </div>

      <div className="relative mx-auto max-w-7xl px-6 lg:px-8">
        <Reveal>
          <SectionLabel index="04">Product</SectionLabel>
          <div className="mt-6 grid gap-8 lg:grid-cols-12 lg:items-end">
            <h2
              id="product-heading"
              className="lp-balance font-display text-[clamp(2.2rem,4.8vw,4.3rem)] font-semibold leading-[1.02] tracking-[-0.035em] text-white lg:col-span-7"
            >
              See AI Sentinel <span className="lp-text-gradient">in Action.</span>
            </h2>
            <p className="max-w-xl text-[15px] leading-relaxed text-white/50 lg:col-span-5 lg:justify-self-end">
              A closer look at how the Command Center brings analysis, events and review into one
              supervisor-facing workspace.
            </p>
          </div>
        </Reveal>

        <div className="mt-14 grid gap-12 lg:grid-cols-[0.78fr_1.22fr] lg:items-center lg:gap-16">
          <div>
            <Reveal delay={0.05}>
              <ul className="space-y-4">
                {PRODUCT_POINTS.map((point) => (
                  <li key={point} className="flex items-start gap-3 text-sm leading-relaxed text-white/55">
                    <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-cyan/20 bg-cyan/[0.06]">
                      <Check className="h-3 w-3 text-cyan/80" />
                    </span>
                    {point}
                  </li>
                ))}
              </ul>

              <div className="mt-8 flex items-start gap-3 rounded-xl border border-dashed border-white/10 bg-white/[0.02] p-4 text-[11px] leading-relaxed text-white/45">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan/50" />
                A verified Command Center screenshot is pending. No product screens, detections or
                metrics have been simulated.
              </div>
            </Reveal>
          </div>

          <Reveal delay={0.1} y={30} amount={0.08}>
            <div ref={frameRef} style={{ perspective: '1400px' }}>
              <motion.div style={frameStyle}>
                <BrowserFrame />
              </motion.div>
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}
