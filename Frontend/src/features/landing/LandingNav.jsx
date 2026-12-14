import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { ArrowUpRight, LockKeyhole, Menu, X } from 'lucide-react';
import BrandMark from './components/BrandMark';
import { NAV_LINKS, SECTION_IDS } from './data';

function useScrollSpy(ids) {
  const [active, setActive] = useState('top');

  useEffect(() => {
    const elements = ids.map((id) => document.getElementById(id)).filter(Boolean);
    if (!elements.length) return undefined;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio);
        if (visible[0]?.target?.id) setActive(visible[0].target.id);
      },
      { rootMargin: '-42% 0px -52% 0px', threshold: [0, 0.2, 0.45, 0.7, 1] }
    );

    elements.forEach((element) => observer.observe(element));
    return () => observer.disconnect();
  }, [ids]);

  return active;
}

export default function LandingNav() {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const reduceMotion = useReducedMotion();
  const active = useScrollSpy(SECTION_IDS);
  const toggleRef = useRef(null);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    if (!open) return undefined;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const focusTimer = window.setTimeout(() => toggleRef.current?.focus(), 60);

    const onKeyDown = (event) => {
      if (event.key === 'Escape') {
        setOpen(false);
        toggleRef.current?.focus();
        return;
      }
      if (event.key !== 'Tab') return;
      const focusables = Array.from(document.querySelectorAll('[data-nav-focusable]')).filter(
        (element) => element.offsetParent !== null
      );
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };

    const mediaQuery = window.matchMedia('(min-width: 1024px)');
    const onMediaChange = () => {
      if (mediaQuery.matches) setOpen(false);
    };

    document.addEventListener('keydown', onKeyDown);
    mediaQuery.addEventListener?.('change', onMediaChange);
    window.addEventListener('resize', onMediaChange);

    return () => {
      window.clearTimeout(focusTimer);
      document.body.style.overflow = previousOverflow;
      document.removeEventListener('keydown', onKeyDown);
      mediaQuery.removeEventListener?.('change', onMediaChange);
      window.removeEventListener('resize', onMediaChange);
    };
  }, [open]);

  const closeMenu = useCallback(() => setOpen(false), []);
  const isGlass = scrolled || open;

  return (
    <>
      <header
        className={`fixed inset-x-0 top-0 z-50 transition-[background-color,border-color,backdrop-filter] duration-500 ${
          isGlass
            ? 'border-b border-white/[0.08] bg-[#060a0f]/85 backdrop-blur-xl'
            : 'border-b border-transparent bg-transparent'
        }`}
      >
        <div
          aria-hidden="true"
          className={`absolute inset-x-0 top-0 -z-10 h-24 bg-gradient-to-b from-black/60 to-transparent transition-opacity duration-500 ${
            isGlass ? 'opacity-0' : 'opacity-100'
          }`}
        />
        <div className="mx-auto flex h-20 max-w-7xl items-center justify-between px-6 lg:px-8">
          <a
            href="#top"
            onClick={closeMenu}
            aria-label="AI Sentinel home"
            className="rounded-md focus-visible:outline-none"
          >
            <BrandMark />
          </a>

          <nav aria-label="Primary" className="hidden items-center gap-1 lg:flex">
            {NAV_LINKS.map((link) => {
              const id = link.href.replace('#', '');
              const isActive = active === id;
              return (
                <a
                  key={link.href}
                  href={link.href}
                  aria-current={isActive ? 'location' : undefined}
                  className={`relative rounded-full px-3.5 py-2 text-[13px] font-medium tracking-wide transition-colors ${
                    isActive ? 'text-white' : 'text-white/60 hover:text-white'
                  }`}
                >
                  {link.label}
                  <span
                    aria-hidden="true"
                    className={`absolute inset-x-3.5 -bottom-px h-px origin-left bg-gradient-to-r from-cyan to-cyan/0 transition-transform duration-300 ${
                      isActive ? 'scale-x-100' : 'scale-x-0'
                    }`}
                  />
                </a>
              );
            })}
          </nav>

          <div className="hidden lg:block">
            <Link
              to="/login"
              className="group inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.04] px-5 py-2.5 text-[13px] font-medium text-white/85 transition hover:border-cyan/50 hover:bg-cyan/10 hover:text-white"
            >
              <LockKeyhole className="h-3.5 w-3.5 text-cyan/80" />
              Supervisor Login
              <ArrowUpRight className="h-3.5 w-3.5 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
            </Link>
          </div>

          <button
            ref={toggleRef}
            type="button"
            onClick={() => setOpen((value) => !value)}
            data-nav-focusable
            aria-expanded={open}
            aria-controls="mobile-navigation"
            aria-label={open ? 'Close navigation' : 'Open navigation'}
            className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-white/10 bg-white/[0.04] text-white transition hover:border-cyan/40 hover:bg-cyan/10 lg:hidden"
          >
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </header>

      <AnimatePresence>
        {open && (
          <motion.div
            key="mobile-navigation"
            id="mobile-navigation"
            className="fixed inset-0 z-40 lg:hidden"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: reduceMotion ? 0 : 0.25 }}
          >
            <div
              className="absolute inset-0 bg-[#05080c]/95 backdrop-blur-2xl"
              onClick={closeMenu}
              aria-hidden="true"
            />
            <motion.div
              className="absolute inset-x-0 bottom-0 top-20 flex flex-col justify-between overflow-y-auto px-6 pb-10"
              initial={reduceMotion ? false : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={reduceMotion ? { opacity: 0 } : { opacity: 0, y: 8 }}
              transition={{ duration: reduceMotion ? 0 : 0.3, ease: [0.22, 1, 0.36, 1] }}
            >
              <nav aria-label="Mobile" className="pt-4">
                {NAV_LINKS.map((link, index) => (
                  <motion.a
                    key={link.href}
                    href={link.href}
                    onClick={closeMenu}
                    data-nav-focusable
                    initial={reduceMotion ? false : { opacity: 0, y: 14 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{
                      delay: reduceMotion ? 0 : 0.04 * index + 0.05,
                      duration: 0.4,
                      ease: [0.22, 1, 0.36, 1],
                    }}
                    className="group flex items-center justify-between border-b border-white/[0.07] py-4"
                  >
                    <span className="font-display text-3xl font-medium tracking-tight text-white/85 transition-colors group-hover:text-white">
                      {link.label}
                    </span>
                    <span className="font-mono text-[10px] tracking-[0.2em] text-cyan/60">
                      0{index + 1}
                    </span>
                  </motion.a>
                ))}
              </nav>

              <div className="mt-10 space-y-5">
                <Link
                  to="/login"
                  onClick={closeMenu}
                  data-nav-focusable
                  className="flex items-center justify-between rounded-xl border border-cyan/25 bg-cyan/[0.06] px-5 py-4 text-sm font-medium text-white transition hover:bg-cyan/10"
                >
                  <span className="flex items-center gap-2.5">
                    <LockKeyhole className="h-4 w-4 text-cyan" />
                    <span>Supervisor Login</span>
                  </span>
                  <ArrowUpRight className="h-4 w-4 text-cyan/80" />
                </Link>
                <p className="font-mono text-[10px] uppercase tracking-[0.24em] text-white/30">
                  AI Sentinel · Industrial Safety Intelligence
                </p>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  );
}
