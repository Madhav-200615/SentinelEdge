import React from 'react';
import Reveal from '../../components/ui/Reveal';
import { PILLARS } from './data';

export default function PlatformStrip() {
  return (
    <section
      aria-label="Platform capabilities at a glance"
      className="relative border-y border-white/[0.06] bg-[#070b10]"
    >
      <div className="mx-auto max-w-7xl px-6 lg:px-8">
        <div className="grid grid-cols-1 divide-y divide-white/[0.06] sm:grid-cols-2 sm:divide-x lg:grid-cols-4">
          {PILLARS.map((pillar, index) => (
            <Reveal key={pillar} delay={index * 0.05} y={14} amount={0.4}>
              <div className="flex h-full items-center gap-4 px-5 py-6 lg:px-7">
                <span className="font-mono text-[9px] tracking-[0.2em] text-cyan/50">
                  0{index + 1}
                </span>
                <span className="h-px w-4 bg-white/10" aria-hidden="true" />
                <span className="font-mono text-[10px] uppercase leading-relaxed tracking-[0.16em] text-white/50">
                  {pillar}
                </span>
              </div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}
