import React, { useRef } from 'react';
import { motion, useReducedMotion, useScroll, useTransform } from 'framer-motion';
import Reveal from '../../components/ui/Reveal';
import SectionLabel from './components/SectionLabel';
import { PRINCIPLES } from './data';

export default function MissionSection() {
  const imageRef = useRef(null);
  const reduceMotion = useReducedMotion();
  const { scrollYProgress } = useScroll({
    target: imageRef,
    offset: ['start end', 'end start'],
  });
  const imageY = useTransform(scrollYProgress, [0, 1], ['-5%', '5%']);

  return (
    <section
      aria-labelledby="mission-heading"
      className="relative overflow-hidden border-t border-white/[0.06] py-24 md:py-32 lg:py-36"
    >
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute -left-32 bottom-0 h-[420px] w-[420px] rounded-full bg-cyan/[0.04] blur-[140px]" />
        <div className="absolute right-0 top-1/3 h-[360px] w-[360px] rounded-full bg-info/[0.035] blur-[130px]" />
      </div>

      <div className="relative mx-auto max-w-7xl px-6 lg:px-8">
        <div className="grid gap-14 lg:grid-cols-2 lg:items-center lg:gap-20">
          <div>
            <Reveal>
              <SectionLabel index="05">Our Mission</SectionLabel>
              <h2
                id="mission-heading"
                className="lp-balance mt-6 font-display text-[clamp(2.15rem,4.4vw,3.9rem)] font-semibold leading-[1.04] tracking-[-0.035em] text-white"
              >
                Making Industrial Workplaces Safer Through{' '}
                <span className="lp-text-gradient">Intelligence.</span>
              </h2>
              <p className="lp-pretty mt-7 max-w-xl text-[15px] leading-relaxed text-white/55 md:text-base">
                AI Sentinel is being developed to make intelligent workplace safety monitoring more
                accessible to MSME manufacturing environments. By combining computer vision,
                structured risk analysis and generative AI, the platform aims to help supervisors
                understand workplace safety events more effectively.
              </p>
            </Reveal>

            <Reveal delay={0.08}>
              <div className="mt-9 border-l border-cyan/30 pl-5">
                <p className="max-w-md font-display text-lg font-medium leading-snug text-white/70 md:text-xl">
                  Intelligence should make safety easier to see — not harder to trust.
                </p>
              </div>
            </Reveal>

            <Reveal delay={0.12}>
              <ol className="mt-10 grid gap-5 md:grid-cols-3">
                {PRINCIPLES.map((principle) => (
                  <li key={principle.index} className="border-t border-white/10 pt-4">
                    <span className="font-mono text-[9px] tracking-[0.2em] text-cyan/50">
                      {principle.index}
                    </span>
                    <h3 className="mt-2 text-sm font-medium text-white/80">{principle.title}</h3>
                    <p className="mt-1.5 text-xs leading-relaxed text-white/45">{principle.body}</p>
                  </li>
                ))}
              </ol>
            </Reveal>
          </div>

          <Reveal delay={0.08} y={28} amount={0.1}>
            <figure ref={imageRef} className="relative">
              <div className="relative aspect-[4/5] overflow-hidden rounded-2xl border border-white/[0.09] bg-[#0a1017] sm:aspect-[5/5] lg:aspect-[4/5]">
                <motion.img
                  src="/assets/landing/ai-sentinel-hero.jpg"
                  alt="Industrial workers and machinery on a manufacturing floor, viewed through an intelligent safety monitoring concept."
                  width="1672"
                  height="941"
                  loading="lazy"
                  decoding="async"
                  style={reduceMotion ? undefined : { y: imageY }}
                  className="absolute inset-0 h-[112%] w-full object-cover object-[70%_center] brightness-[0.78] contrast-[1.05] saturate-[0.85]"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-[#04070b] via-[#04070b]/20 to-transparent" />
                <div className="absolute inset-0 bg-gradient-to-br from-[#0b2f3a]/25 via-transparent to-[#0a1830]/30 mix-blend-color" />
                <div className="absolute inset-0 bg-[radial-gradient(circle_at_65%_30%,transparent_0%,rgba(4,7,11,0.4)_85%)]" />

                <div aria-hidden="true" className="absolute left-5 top-5 h-6 w-6 border-l border-t border-cyan/35" />
                <div aria-hidden="true" className="absolute bottom-5 right-5 h-6 w-6 border-b border-r border-cyan/35" />

                <div className="absolute left-5 top-5 mt-9 rounded-full border border-white/10 bg-black/25 px-3 py-1.5 font-mono text-[8px] uppercase tracking-[0.22em] text-white/45 backdrop-blur-sm">
                  Industrial safety intelligence
                </div>

                <figcaption className="absolute inset-x-5 bottom-5 flex flex-col gap-3">
                  <div className="flex flex-wrap gap-2">
                    {['Computer vision', 'Risk engine', 'Grounded AI'].map((tag) => (
                      <span
                        key={tag}
                        className="rounded-full border border-white/10 bg-black/25 px-3 py-1 font-mono text-[8px] uppercase tracking-[0.16em] text-white/45 backdrop-blur-sm"
                      >
                        {tag}
                      </span>
                    ))}
                  </div>
                  <p className="max-w-sm text-xs leading-relaxed text-white/50">
                    Designed with MSME manufacturing environments in mind.
                  </p>
                </figcaption>
              </div>
            </figure>
          </Reveal>
        </div>
      </div>
    </section>
  );
}
