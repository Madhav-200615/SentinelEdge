import React, { useEffect } from 'react';
import { motion, useMotionValue, useReducedMotion, useSpring } from 'framer-motion';

export default function ScrollProgress() {
  const reduceMotion = useReducedMotion();
  const progress = useMotionValue(0);
  const scaleX = useSpring(progress, {
    stiffness: 120,
    damping: 30,
    restDelta: 0.001,
  });

  useEffect(() => {
    const container = document.querySelector('main');
    if (!container) return undefined;

    const update = () => {
      const max = container.scrollHeight - container.clientHeight;
      progress.set(max > 0 ? Math.min(1, Math.max(0, container.scrollTop / max)) : 0);
    };

    update();
    container.addEventListener('scroll', update, { passive: true });
    window.addEventListener('resize', update);
    return () => {
      container.removeEventListener('scroll', update);
      window.removeEventListener('resize', update);
    };
  }, [progress]);

  if (reduceMotion) return null;

  return (
    <motion.div
      aria-hidden="true"
      className="sticky top-0 z-30 h-0.5 origin-left bg-gradient-to-r from-cyan via-cyan-highlight to-info"
      style={{ scaleX }}
    />
  );
}
