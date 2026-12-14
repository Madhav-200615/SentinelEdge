import React from 'react';
import '../styles/landing.css';
import LandingNav from '../features/landing/LandingNav';
import ScrollProgressBar from '../features/landing/components/ScrollProgressBar';
import LandingHero from '../features/landing/LandingHero';
import PlatformStrip from '../features/landing/PlatformStrip';
import CapabilitiesSection from '../features/landing/CapabilitiesSection';
import HowItWorksSection from '../features/landing/HowItWorksSection';
import ProductSection from '../features/landing/ProductSection';
import MissionSection from '../features/landing/MissionSection';
import TeamSection from '../features/landing/TeamSection';
import ContactSection from '../features/landing/ContactSection';
import LandingFooter from '../features/landing/LandingFooter';

export default function Landing() {
  return (
    <div className="landing-root min-h-screen bg-[#06090d] text-[#f3f7fb]">
      <a href="#main-content" className="lp-skip">
        Skip to content
      </a>
      <ScrollProgressBar />
      <LandingNav />
      <main id="main-content" tabIndex={-1}>
        <LandingHero />
        <PlatformStrip />
        <CapabilitiesSection />
        <HowItWorksSection />
        <ProductSection />
        <div id="about" data-scroll-target>
          <MissionSection />
          <TeamSection />
        </div>
        <ContactSection />
      </main>
      <LandingFooter />
    </div>
  );
}
