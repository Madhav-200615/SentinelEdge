import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowUpRight, FileText, LockKeyhole, Mail } from 'lucide-react';
import Reveal from '../../components/ui/Reveal';
import SectionLabel from './components/SectionLabel';

export default function ContactSection() {
  return (
    <section
      id="contact"
      aria-labelledby="contact-heading"
      className="relative overflow-hidden border-t border-white/[0.06] py-24 md:py-32 lg:py-36"
    >
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute right-[-10%] top-0 h-[460px] w-[460px] rounded-full bg-cyan/[0.055] blur-[150px]" />
        <div className="absolute bottom-0 left-[-10%] h-[360px] w-[360px] rounded-full bg-info/[0.04] blur-[130px]" />
        <div className="lp-grid absolute inset-0 opacity-[0.2]" />
      </div>

      <div className="relative mx-auto max-w-7xl px-6 lg:px-8">
        <div className="grid gap-14 lg:grid-cols-[1fr_0.9fr] lg:items-center lg:gap-20">
          <Reveal>
            <SectionLabel index="07">Contact</SectionLabel>
            <h2
              id="contact-heading"
              className="lp-balance mt-6 font-display text-[clamp(2.3rem,4.8vw,4.2rem)] font-semibold leading-[1.02] tracking-[-0.035em] text-white"
            >
              Let&apos;s discuss <span className="lp-text-gradient">safer workplaces.</span>
            </h2>
            <p className="lp-pretty mt-7 max-w-xl text-[15px] leading-relaxed text-white/55 md:text-base">
              Interested in bringing AI Sentinel to your facility? We would like to hear about your
              safety workflow and the recorded workplace video you work with.
            </p>
            <p className="mt-4 max-w-xl text-[13px] leading-relaxed text-white/45">
              AI Sentinel is currently in development. Verified contact details will be published
              before public launch.
            </p>

            <div className="mt-9 flex flex-wrap items-center gap-3">
              <Link
                to="/login"
                className="lp-btn-primary group inline-flex items-center gap-2.5 rounded-full bg-gradient-to-r from-cyan via-cyan-highlight to-cyan px-6 py-3 text-sm font-semibold text-[#041016] shadow-[0_16px_40px_-20px_rgba(85,214,232,0.8)] transition-transform duration-300 hover:-translate-y-0.5"
              >
                <LockKeyhole className="relative z-10 h-4 w-4" />
                <span className="relative z-10">Supervisor Login</span>
                <ArrowUpRight className="relative z-10 h-3.5 w-3.5 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
              </Link>
              <a
                href="#capabilities"
                className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.03] px-6 py-3 text-sm font-medium text-white/70 transition hover:border-cyan/35 hover:text-white"
              >
                Explore capabilities
              </a>
            </div>
          </Reveal>

          <Reveal delay={0.08} y={24} amount={0.15}>
            <div className="relative rounded-2xl border border-white/[0.08] bg-white/[0.02] p-2">
              <span
                aria-hidden="true"
                className="absolute inset-x-10 top-0 h-px bg-gradient-to-r from-transparent via-cyan/45 to-transparent"
              />
              <div className="rounded-xl border border-white/[0.05] bg-[#080d13] p-2">
                <div className="flex items-center justify-between px-4 py-3">
                  <span className="font-mono text-[9px] uppercase tracking-[0.22em] text-white/35">
                    Contact channels
                  </span>
                  <span className="flex items-center gap-1.5 font-mono text-[8px] uppercase tracking-[0.18em] text-white/25">
                    <span className="h-1 w-1 rounded-full bg-cyan/50" />
                    Direct
                  </span>
                </div>

                <div className="divide-y divide-white/[0.06] border-t border-white/[0.06]">
                  <div className="flex items-start gap-4 p-4 md:p-5">
                    <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-cyan/20 bg-cyan/[0.05]">
                      <LockKeyhole className="h-4 w-4 text-cyan/80" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-white/85">Supervisor access</p>
                      <p className="mt-1 text-xs leading-relaxed text-white/45">
                        For existing operators with credentials.
                      </p>
                    </div>
                    <Link
                      to="/login"
                      className="shrink-0 self-center rounded-full border border-white/10 px-3 py-1.5 text-[11px] text-white/60 transition hover:border-cyan/35 hover:text-white"
                    >
                      Open login
                    </Link>
                  </div>

                  <div className="flex items-start gap-4 p-4 md:p-5">
                    <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-white/[0.07] bg-white/[0.02]">
                      <Mail className="h-4 w-4 text-white/40" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-medium text-white/85">Project enquiries</p>
                        <span className="rounded-full border border-warning/20 bg-warning/[0.06] px-2 py-0.5 font-mono text-[7px] uppercase tracking-[0.16em] text-warning/70">
                          Placeholder
                        </span>
                      </div>
                      <p className="mt-1.5 break-all font-mono text-[12px] text-white/45">
                        contact@ai-sentinel.example
                      </p>
                      <p className="mt-1.5 text-[11px] leading-relaxed text-white/40">
                        To be replaced with a verified contact address before launch.
                      </p>
                    </div>
                  </div>

                  <div className="flex items-start gap-4 p-4 md:p-5">
                    <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-white/[0.07] bg-white/[0.02]">
                      <FileText className="h-4 w-4 text-white/40" />
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-white/85">Documentation</p>
                      <p className="mt-1 text-xs leading-relaxed text-white/45">
                        Available inside the Command Center for authorized users.
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}
