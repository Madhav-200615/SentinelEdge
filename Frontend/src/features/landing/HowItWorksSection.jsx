import React, { useEffect, useRef, useState } from 'react';
import { motion, useReducedMotion, useScroll, useSpring } from 'framer-motion';
import { Info } from 'lucide-react';
import Reveal from '../../components/ui/Reveal';
import SectionLabel from './components/SectionLabel';
import WorkflowVisual from './components/WorkflowVisual';
import { STAGES } from './data';

export default function HowItWorksSection() {
  const [active, setActive] = useState(0);
  const itemRefs = useRef([]);
  const listRef = useRef(null);
  const reduceMotion = useReducedMotion();
  const { scrollYProgress } = useScroll({
    target: listRef,
    offset: ['start 65%', 'end 70%'],
  });
  const lineScale = useSpring(scrollYProgress, { stiffness: 90, damping: 26, restDelta: 0.001 });

  useEffect(() => {
    const elements = itemRefs.current.filter(Boolean);
    if (!elements.length) return undefined;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio);
        if (visible[0]) setActive(Number(visible[0].target.dataset.index));
      },
      { rootMargin: '-36% 0px -46% 0px', threshold: [0, 0.2, 0.5, 0.8, 1] }
    );

    elements.forEach((element) => observer.observe(element));
    return () => observer.disconnect();
  }, []);

  return (
    <section
      id="how-it-works"
      aria-labelledby="how-heading"
      className="relative border-t border-white/[0.06] bg-[#070b10] py-24 md:py-32"
    >
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute -left-40 top-1/3 h-[460px] w-[460px] rounded-full bg-cyan/[0.045] blur-[140px]" />
        <div className="absolute right-0 top-0 h-[320px] w-[320px] rounded-full bg-info/[0.04] blur-[120px]" />
      </div>

      <div className="relative mx-auto max-w-7xl px-6 lg:px-8">
        <Reveal>
          <SectionLabel index="03">How It Works</SectionLabel>
          <div className="mt-6 grid gap-8 lg:grid-cols-12 lg:items-end">
            <h2
              id="how-heading"
              className="lp-balance font-display text-[clamp(2.2rem,4.8vw,4.3rem)] font-semibold leading-[1.02] tracking-[-0.035em] text-white lg:col-span-7"
            >
              From Workplace Video to{' '}
              <span className="lp-text-gradient">Safety Intelligence.</span>
            </h2>
            <p className="max-w-xl text-[15px] leading-relaxed text-white/50 lg:col-span-5 lg:justify-self-end">
              Follow a recorded video through detection, structured risk analysis and review — with
              each stage feeding the next.
            </p>
          </div>
        </Reveal>

        <div className="mt-16 grid gap-12 lg:grid-cols-[0.92fr_1.08fr] lg:gap-20">
          <div className="hidden lg:block">
            <div className="sticky top-28">
              <WorkflowVisual active={active} />
              <div className="mt-5 flex items-center justify-between font-mono text-[9px] uppercase tracking-[0.2em] text-white/30">
                <span>Recorded video workflow</span>
                <span>
                  {String(active + 1).padStart(2, '0')} / 04
                </span>
              </div>
            </div>
          </div>

          <ol ref={listRef} className="relative">
            <div
              aria-hidden="true"
              className="absolute bottom-2 left-4 top-2 w-px bg-white/[0.08]"
            >
              {!reduceMotion && (
                <motion.div
                  className="h-full w-full origin-top bg-gradient-to-b from-cyan via-cyan/60 to-transparent"
                  style={{ scaleY: lineScale }}
                />
              )}
            </div>

            {STAGES.map((stage, index) => {
              const Icon = stage.icon;
              const isActive = active === index;
              return (
                <li
                  key={stage.num}
                  ref={(element) => {
                    itemRefs.current[index] = element;
                  }}
                  data-index={index}
                  className="relative pb-12 pl-12 last:pb-0 md:pl-16 lg:flex lg:min-h-[42vh] lg:flex-col lg:justify-center"
                >
                  <span
                    aria-hidden="true"
                    className={`absolute left-0 top-1 z-10 flex h-8 w-8 items-center justify-center rounded-full border transition-colors duration-500 ${
                      isActive
                        ? 'border-cyan/50 bg-[#071018]'
                        : 'border-white/10 bg-[#080d13]'
                    }`}
                  >
                    <span
                      className={`h-1.5 w-1.5 rounded-full transition-colors duration-500 ${
                        isActive ? 'bg-cyan shadow-[0_0_10px_rgba(85,214,232,0.8)]' : 'bg-white/25'
                      }`}
                    />
                  </span>

                  <Reveal y={22} amount={0.25}>
                    <article
                      className={`rounded-2xl border p-6 transition-all duration-500 md:p-7 ${
                        isActive
                          ? 'border-cyan/25 bg-white/[0.035] shadow-[0_24px_70px_-50px_rgba(85,214,232,0.5)] lg:opacity-100'
                          : 'border-white/[0.06] bg-white/[0.015] lg:opacity-65 lg:hover:opacity-90'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-3">
                          <span className="flex h-9 w-9 items-center justify-center rounded-lg border border-white/[0.07] bg-white/[0.03]">
                            <Icon className={`h-4 w-4 ${isActive ? 'text-cyan' : 'text-white/45'}`} />
                          </span>
                          <span className="font-mono text-[9px] uppercase tracking-[0.22em] text-white/35">
                            Stage {stage.num}
                          </span>
                        </div>
                        <span className="font-display text-2xl font-medium text-white/10">
                          {stage.num}
                        </span>
                      </div>

                      <h3 className="mt-5 font-display text-2xl font-medium tracking-[-0.015em] text-white/90">
                        {stage.title}
                      </h3>
                      <p className="mt-2 text-[14px] leading-relaxed text-white/50">{stage.body}</p>

                      <div className="mt-5 flex flex-wrap gap-2">
                        {stage.tags.map((tag) => (
                          <span
                            key={tag}
                            className="rounded-full border border-white/[0.07] bg-white/[0.02] px-2.5 py-1 font-mono text-[8px] uppercase tracking-[0.16em] text-white/35"
                          >
                            {tag}
                          </span>
                        ))}
                      </div>
                    </article>
                  </Reveal>
                </li>
              );
            })}
          </ol>
        </div>

        <Reveal className="mt-16" y={16}>
          <div className="flex flex-col gap-3 rounded-xl border border-white/[0.06] bg-white/[0.02] px-5 py-4 text-xs text-white/45 sm:flex-row sm:items-center sm:justify-between">
            <span className="flex items-center gap-2">
              <Info className="h-3.5 w-3.5 text-cyan/60" />
              Designed around recorded workplace video.
            </span>
            <span className="font-mono text-[9px] uppercase tracking-[0.18em] text-white/25">
              Not live CCTV processing
            </span>
          </div>
        </Reveal>
      </div>
    </section>
  );
}
