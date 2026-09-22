import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { Menu, MoonStar, SunMedium, X } from 'lucide-react';
import { cn } from '../../lib/utils';
import { CtaLink } from './primitives';
import { Brand } from '../ui/Brand';
import { Button } from '../ui/Button';

// In-page sections only — the landing page never names or links to the
// authenticated app's own pages (Dashboard, Prediction, stock detail). These
// anchors point at <section id="..."> targets rendered by Home.jsx.
const LINKS = [
  { href: '#product', label: 'Product' },
  { href: '#how-it-works', label: 'How it works' },
  { href: '#signals', label: 'Signals' },
  { href: '#pricing', label: 'Pricing' },
];

function BrandLink() {
  return (
    <Link to="/" className="rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40">
      <Brand />
    </Link>
  );
}

export function Navbar({ darkMode, onToggleDarkMode }) {
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    if (!mobileOpen) return undefined;
    const onKeyDown = (event) => {
      if (event.key === 'Escape') setMobileOpen(false);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileOpen]);

  const closeMobile = () => setMobileOpen(false);

  return (
    <header
      className={cn(
        'sticky top-0 z-40 border-b transition-colors duration-300',
        scrolled ? 'border-border/10 bg-bg/95 backdrop-blur-xl' : 'border-transparent bg-bg/60 backdrop-blur-xl',
      )}
    >
      <div className="mx-auto flex h-16 max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
        <BrandLink />

        <nav aria-label="Primary" className="hidden items-center gap-1 lg:flex">
          {LINKS.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className="rounded-xl px-3.5 py-2 text-sm font-medium text-text/72 transition-colors duration-200 hover:bg-overlay/5 hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40"
            >
              {link.label}
            </a>
          ))}
        </nav>

        <div className="hidden items-center gap-2 lg:flex">
          <Button variant="secondary" size="sm" onClick={onToggleDarkMode} aria-label={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}>
            {darkMode ? <SunMedium className="h-4 w-4" /> : <MoonStar className="h-4 w-4" />}
          </Button>
          <Link
            to="/signin"
            className="rounded-2xl px-4 py-2 text-sm font-medium text-text/85 transition-colors duration-200 hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40"
          >
            Sign in
          </Link>
          <CtaLink to="/signup" size="md">
            Get Started
          </CtaLink>
        </div>

        <div className="flex items-center gap-2 lg:hidden">
          <button
            type="button"
            onClick={onToggleDarkMode}
            aria-label={darkMode ? 'Switch to light mode' : 'Switch to dark mode'}
            className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl border border-border/10 bg-overlay/5 text-text transition-colors duration-200 hover:bg-overlay/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40"
          >
            {darkMode ? <SunMedium className="h-4 w-4" /> : <MoonStar className="h-4 w-4" />}
          </button>
          <CtaLink to="/signup" size="sm">
            Get Started
          </CtaLink>
          <button
            type="button"
            aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={mobileOpen}
            aria-controls="landing-mobile-menu"
            onClick={() => setMobileOpen((value) => !value)}
            className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl border border-border/10 bg-overlay/5 text-text transition-colors duration-200 hover:bg-overlay/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40"
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {mobileOpen && (
          <motion.div
            id="landing-mobile-menu"
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.2, ease: 'easeOut' }}
            className="overflow-hidden border-t border-border/10 bg-bg/95 backdrop-blur-xl lg:hidden"
          >
            <nav aria-label="Mobile" className="flex flex-col gap-1 px-4 py-4 sm:px-6">
              {LINKS.map((link) => (
                <a
                  key={link.href}
                  href={link.href}
                  onClick={closeMobile}
                  className="rounded-xl px-3 py-2.5 text-sm font-medium text-text/85 transition-colors duration-200 hover:bg-overlay/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40"
                >
                  {link.label}
                </a>
              ))}
              <Link
                to="/signin"
                onClick={closeMobile}
                className="mt-2 rounded-xl border border-border/10 bg-overlay/5 px-3 py-2.5 text-center text-sm font-medium text-text transition-colors duration-200 hover:bg-overlay/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40"
              >
                Sign in
              </Link>
            </nav>
          </motion.div>
        )}
      </AnimatePresence>
    </header>
  );
}
