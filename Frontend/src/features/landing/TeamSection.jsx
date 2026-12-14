import React from 'react';
import { Users } from 'lucide-react';
import Reveal from '../../components/ui/Reveal';
import SectionLabel from './components/SectionLabel';
import { TEAM_PLACEHOLDERS } from './data';

export default function TeamSection() {
  return (
    <section
      id="team"
      aria-labelledby="team-heading"
      className="relative border-t border-white/[0.06] bg-[#070b10] py-24 md:py-32"
    >
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute left-1/2 top-0 h-[300px] w-[600px] -translate-x-1/2 rounded-full bg-cyan/[0.035] blur-[130px]" />
      </div>

      <div className="relative mx-auto max-w-7xl px-6 lg:px-8">
        <Reveal>
          <div className="grid gap-8 lg:grid-cols-12 lg:items-end">
            <div className="lg:col-span-7">
              <SectionLabel index="06">Team</SectionLabel>
              <h2
                id="team-heading"
                className="lp-balance mt-6 font-display text-[clamp(2.15rem,4.4vw,3.9rem)] font-semibold leading-[1.04] tracking-[-0.035em] text-white"
              >
                Built by a Team Focused on{' '}
                <span className="lp-text-gradient">Intelligent Safety.</span>
              </h2>
            </div>
            <p className="max-w-xl text-[15px] leading-relaxed text-white/50 lg:col-span-5 lg:justify-self-end">
              The AI Sentinel team profiles are being prepared. Verified names, roles and
              photographs will be published as they are confirmed.
            </p>
          </div>
        </Reveal>

        <div className="mt-14 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {TEAM_PLACEHOLDERS.map((member, index) => (
            <Reveal key={member.index} delay={index * 0.06} y={22} amount={0.15}>
              <article className="group relative h-full overflow-hidden rounded-2xl border border-dashed border-white/[0.12] bg-white/[0.015] p-6">
                <div className="flex items-center justify-between font-mono text-[8px] uppercase tracking-[0.18em] text-white/25">
                  <span>Profile {member.index}</span>
                  <span>Awaiting content</span>
                </div>

                <div className="relative mx-auto mt-8 flex h-24 w-24 items-center justify-center rounded-full border border-cyan/10 bg-[radial-gradient(circle_at_50%_35%,rgba(85,214,232,0.08),rgba(6,10,15,0.4))]">
                  <span className="absolute inset-2.5 rounded-full border border-dashed border-white/10" />
                  <Users className="h-7 w-7 text-white/15" />
                  <span className="absolute right-1 top-2 h-1.5 w-1.5 rounded-full bg-cyan/40" />
                </div>

                <div className="mt-6 text-center">
                  <p className="font-display text-lg font-medium text-white/45">Team member</p>
                  <p className="mt-1 font-mono text-[8px] uppercase tracking-[0.18em] text-white/25">
                    Name &amp; role to be confirmed
                  </p>
                </div>

                <div className="mt-5 flex justify-center">
                  <span className="rounded-full border border-white/[0.07] bg-white/[0.02] px-3 py-1 font-mono text-[8px] uppercase tracking-[0.16em] text-white/25">
                    Placeholder
                  </span>
                </div>
              </article>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}
