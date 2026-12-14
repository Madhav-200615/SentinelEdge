import React, { useRef } from 'react';
import { Link } from 'react-router-dom';
import { motion, useReducedMotion, useScroll, useTransform } from 'framer-motion';
import { ArrowRight, LockKeyhole } from 'lucide-react';
import HeroTechVisual from './components/HeroTechVisual';

const EASE = [0.22, 1, 0.36, 1];

const heroContainer = {
  hidden: {},
  visible: { transition: { staggerChildren: 0.09, delayChildren: 0.12 } },
};

const lineReveal = {
  hidden: { y: '112%' },
  visible: { y: '0%', transition: { duration: 0.95, ease: EASE } },
};

const fadeUp = {
  hidden: { opacity: 0, y: 22 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.7, ease: EASE } },
};

const railItems = ['Recorded video', 'Structured events', 'Actionable insight'];

export default function LandingHero() {
  const sectionRef = useRef(null);
  const reduceMotion = useReducedMotion();
  const { scrollYProgress } = useScroll({
    target: sectionRef,
    offset: ['start start', 'end start'],
  });
  const backgroundY = useTransform(scrollYProgress, [0, 1], ['0%', '7%']);
  const backgroundScale = useTransform(scrollYProgress, [0, 1], [1.04, 1.14]);
  const contentY = useTransform(scrollYProgress, [0, 1], [0, 80]);
  const contentOpacity = useTransform(scrollYProgress, [0, 0.6], [1, 0]);

  const backgroundStyle = reduceMotion
    ? undefined
    : { y: backgroundY, scale: backgroundScale };
  const contentStyle = reduceMotion ? undefined : { y: contentY, opacity: contentOpacity };

  return (
    <section
      ref={sectionRef}
      id="top"
      aria-labelledby="hero-heading"
      className="relative flex min-h-[100svh] flex-col justify-center overflow-hidden bg-[#06090d]"
    >
      <motion.div className="absolute inset-0 z-0" style={backgroundStyle}>
        <img
          src="/assets/landing/ai-sentinel-hero.jpg"
          alt="Industrial worker in a hard hat using a tablet on a manufacturing floor with machinery in the background."
          width="1672"
          height="941"
          fetchpriority="high"
          decoding="async"
          className="h-full w-full object-cover object-[62%_center] md:object-center"
        />
        <div className="absolute inset-0 bg-[linear-gradient(180deg,rgba(4,7,11,0.8)_0%,rgba(4,7,11,0.48)_38%,rgba(4,7,11,0.88)_100%)]" />
        <div className="absolute inset-0 bg-gradient-to-r from-[#04070b]/85 via-[#04070b]/35 to-[#04070b]/70" />
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_60%_42%,transparent_0%,rgba(4,7,11,0.18)_46%,rgba(4,7,11,0.78)_100%)]" />
        <div className="lp-grain absolute inset-0 opacity-[0.14]" />
        <div className="lp-scanline absolute inset-x-0 -top-4 h-px" />
        <div className="absolute inset-x-0 bottom-0 h-44 bg-gradient-to-b from-transparent via-[#06090d]/40 to-[#06090d]" />
      </motion.div>

      <HeroTechVisual />

      <motion.div
        className="relative z-10 mx-auto flex w-full max-w-6xl flex-col items-center px-6 pb-28 pt-32 text-center md:pb-32 md:pt-36"
        style={contentStyle}
      >
        <motion.div
          className="flex flex-col items-center"
          variants={heroContainer}
          initial={reduceMotion ? false : 'hidden'}
          animate="visible"
        >
          <motion.div variants={fadeUp} className="flex items-center gap-3">
            <span className="h-px w-8 bg-gradient-to-r from-transparent to-cyan/60" aria-hidden="true" />
            <span className="h-1 w-1 rounded-full bg-cyan shadow-[0_0_12px_rgba(85,214,232,0.9)]" aria-hidden="true" />
            <span className="font-mono text-[10px] uppercase tracking-[0.32em] text-cyan/80">
              Industrial Safety Intelligence
            </span>
            <span className="h-px w-8 bg-gradient-to-l from-transparent to-cyan/60" aria-hidden="true" />
          </motion.div>

          <motion.h1
            id="hero-heading"
            variants={heroContainer}
            className="lp-balance mt-7 font-display text-[clamp(2.35rem,7.2vw,6.25rem)] font-semibold leading-[0.98] tracking-[-0.04em] text-white"
          >
            <span className="block overflow-hidden">
              <motion.span variants={lineReveal} className="block pb-[0.14em] -mb-[0.14em]">
                See Risk Before
              </motion.span>
            </span>
            <span className="block overflow-hidden">
              <motion.span variants={lineReveal} className="block pb-[0.16em] -mb-[0.16em]">
                It Becomes an <span className="lp-text-gradient">Incident.</span>
              </motion.span>
            </span>
          </motion.h1>

          <motion.p
            variants={fadeUp}
            className="lp-pretty mt-7 max-w-[46rem] text-[15px] leading-relaxed text-white/65 md:text-lg md:leading-relaxed"
          >
            Intelligent industrial safety monitoring for MSME manufacturing. Turn recorded
            workplace video into actionable safety insights.
          </motion.p>

          <motion.div
            variants={fadeUp}
            className="mt-10 flex w-full flex-col items-center justify-center gap-3 sm:w-auto sm:flex-row sm:gap-4"
          >
            <a
              href="#capabilities"
              className="lp-btn-primary group inline-flex w-full items-center justify-center gap-2.5 rounded-full bg-gradient-to-r from-cyan via-cyan-highlight to-cyan px-7 py-3.5 text-sm font-semibold text-[#041016] shadow-[0_18px_50px_-20px_rgba(85,214,232,0.8)] transition-transform duration-300 hover:-translate-y-0.5 focus-visible:outline-none sm:w-auto"
            >
              <span className="relative z-10">Explore AI Sentinel</span>
              <ArrowRight className="relative z-10 h-4 w-4 transition-transform duration-300 group-hover:translate-x-1" />
            </a>
            <Link
              to="/login"
              className="group inline-flex w-full items-center justify-center gap-2.5 rounded-full border border-white/15 bg-white/[0.04] px-7 py-3.5 text-sm font-medium text-white/85 backdrop-blur-sm transition duration-300 hover:-translate-y-0.5 hover:border-cyan/40 hover:bg-white/[0.07] hover:text-white sm:w-auto"
            >
              <LockKeyhole className="h-4 w-4 text-cyan/80" />
              Supervisor Login
            </Link>
          </motion.div>

          <motion.div
            variants={fadeUp}
            className="mt-12 flex flex-wrap items-center justify-center gap-x-4 gap-y-2 font-mono text-[9px] uppercase tracking-[0.24em] text-white/35 md:mt-16 md:gap-x-6"
          >
            {railItems.map((item, index) => (
              <React.Fragment key={item}>
                {index > 0 && <span className="h-px w-5 bg-white/15" aria-hidden="true" />}
                <span>{item}</span>
              </React.Fragment>
            ))}
          </motion.div>
        </motion.div>
      </motion.div>

      <a
        href="#capabilities"
        aria-label="Scroll to capabilities"
        className="group absolute bottom-6 left-1/2 z-10 hidden -translate-x-1/2 flex-col items-center gap-3 md:flex"
      >
        <span className="font-mono text-[9px] uppercase tracking-[0.3em] text-white/30 transition-colors group-hover:text-white/60">
          Scroll
        </span>
        <span className="relative h-10 w-px overflow-hidden bg-white/15">
          <span className="lp-cue absolute inset-x-0 top-0 h-4 bg-gradient-to-b from-cyan to-transparent" />
        </span>
      </a>
    </section>
  );
}
