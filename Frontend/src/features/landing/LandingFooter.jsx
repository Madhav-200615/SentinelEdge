import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowUp } from 'lucide-react';
import BrandMark from './components/BrandMark';

const COLUMNS = [
  {
    title: 'Platform',
    links: [
      { label: 'Product', href: '#product' },
      { label: 'Capabilities', href: '#capabilities' },
      { label: 'How It Works', href: '#how-it-works' },
    ],
  },
  {
    title: 'Company',
    links: [
      { label: 'About', href: '#about' },
      { label: 'Team', href: '#team' },
      { label: 'Contact', href: '#contact' },
    ],
  },
];

export default function LandingFooter() {
  return (
    <footer className="relative overflow-hidden border-t border-white/[0.07] bg-[#04070a]">
      <div className="relative mx-auto max-w-7xl px-6 pb-14 pt-16 lg:px-8 lg:pt-20">
        <div className="grid gap-12 lg:grid-cols-[1.5fr_1fr_1fr_1fr]">
          <div>
            <a href="#top" aria-label="AI Sentinel home" className="inline-block">
              <BrandMark />
            </a>
            <p className="mt-6 max-w-xs text-sm leading-relaxed text-white/45">
              Intelligent industrial safety monitoring for MSME manufacturing. Turn recorded
              workplace video into actionable safety insights.
            </p>
            <div className="mt-6 inline-flex items-center gap-2 rounded-full border border-white/[0.07] px-3 py-1.5 font-mono text-[8px] uppercase tracking-[0.18em] text-white/30">
              <span className="h-1 w-1 rounded-full bg-cyan/60" />
              Recorded video · Safety intelligence
            </div>
          </div>

          {COLUMNS.map((column) => (
            <div key={column.title}>
              <h3 className="font-mono text-[9px] uppercase tracking-[0.24em] text-white/30">
                {column.title}
              </h3>
              <ul className="mt-5 space-y-3">
                {column.links.map((link) => (
                  <li key={link.href}>
                    <a
                      href={link.href}
                      className="text-sm text-white/50 transition-colors hover:text-white"
                    >
                      {link.label}
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          ))}

          <div>
            <h3 className="font-mono text-[9px] uppercase tracking-[0.24em] text-white/30">
              Access
            </h3>
            <ul className="mt-5 space-y-3">
              <li>
                <Link to="/login" className="text-sm text-white/50 transition-colors hover:text-white">
                  Supervisor Login
                </Link>
              </li>
              <li>
                <a href="#top" className="text-sm text-white/50 transition-colors hover:text-white">
                  Back to top
                </a>
              </li>
              <li>
                <a href="#contact" className="text-sm text-white/50 transition-colors hover:text-white">
                  Contact
                </a>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-14 flex flex-col gap-4 border-t border-white/[0.06] pt-6 text-[11px] text-white/40 md:flex-row md:items-center md:justify-between">
          <p>© 2026 AI Sentinel. All rights reserved.</p>
          <p className="font-mono text-[9px] uppercase tracking-[0.16em]">
            Designed for MSME industrial safety
          </p>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <span title="Not yet published">Privacy — forthcoming</span>
            <span className="h-1 w-1 rounded-full bg-white/15" aria-hidden="true" />
            <span title="Not yet published">Terms — forthcoming</span>
            <a
              href="#top"
              className="group ml-1 inline-flex items-center gap-1.5 text-white/40 transition-colors hover:text-cyan"
            >
              Top
              <ArrowUp className="h-3 w-3 transition-transform group-hover:-translate-y-0.5" />
            </a>
          </div>
        </div>

        <div aria-hidden="true" className="mt-10 select-none overflow-hidden pb-2">
          <p className="font-display text-[clamp(3rem,15vw,11rem)] font-semibold uppercase leading-[0.9] tracking-[-0.06em] text-white/[0.035]">
            AI Sentinel
          </p>
        </div>
      </div>
    </footer>
  );
}
