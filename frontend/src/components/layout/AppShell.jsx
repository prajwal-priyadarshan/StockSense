import React, { useEffect, useMemo, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { Menu, MoonStar, PanelLeftClose, Sparkles, SunMedium, ChartLine, House, LayoutDashboard } from 'lucide-react';
import { cn } from '../../lib/utils';
import { Button } from '../ui/Button';

const navItems = [
  { to: '/', label: 'Home', icon: House, exact: true },
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/predict', label: 'Prediction', icon: ChartLine },
];

export function AppShell({ children }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [darkMode, setDarkMode] = useState(true);
  const location = useLocation();

  useEffect(() => {
    const stored = window.localStorage.getItem('stocksense-theme');
    const shouldUseDark = stored === null ? true : stored === 'dark';
    setDarkMode(shouldUseDark);
  }, []);

  useEffect(() => {
    if (darkMode) {
      document.documentElement.classList.remove('light');
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
      document.documentElement.classList.add('light');
    }
    window.localStorage.setItem('stocksense-theme', darkMode ? 'dark' : 'light');
  }, [darkMode]);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const nav = useMemo(
    () =>
      navItems.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.exact}
          className={({ isActive }) =>
            cn(
              'group flex items-center gap-3 rounded-2xl px-4 py-3 text-sm font-medium transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40',
              isActive
                ? 'bg-panel text-text shadow-glow'
                : 'text-muted hover:-translate-y-0.5 hover:bg-panel/70 hover:text-text',
            )
          }
        >
          {({ isActive }) => {
            const Icon = item.icon;
            return (
              <>
                <Icon className={cn('h-4 w-4 transition-transform duration-200 group-hover:-translate-y-0.5', isActive && 'text-brand-300')} />
                <span>{item.label}</span>
              </>
            );
          }}
        </NavLink>
      )),
    [],
  );

  return (
    <div className="min-h-screen bg-bg text-text">
      <header className="sticky top-0 z-30 border-b border-border/10 bg-bg/90 backdrop-blur-xl">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-4 px-4 py-3 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <Button variant="secondary" size="sm" className="lg:hidden" onClick={() => setMobileOpen(true)}>
              <Menu className="h-4 w-4" />
            </Button>
            <div className="flex h-10 w-10 items-center justify-center rounded-2xl bg-white/5 text-brand-200">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <p className="text-xs uppercase tracking-[0.28em] text-muted">StockSense AI</p>
              <p className="text-sm text-text/80">Indian stock intelligence</p>
            </div>
          </div>

          <nav className="hidden items-center gap-1 rounded-2xl border border-border/10 bg-panel/50 p-1 lg:flex">{nav}</nav>

          <div className="flex items-center gap-2">
            <Button variant="secondary" size="sm" onClick={() => setDarkMode((value) => !value)}>
              {darkMode ? <SunMedium className="h-4 w-4" /> : <MoonStar className="h-4 w-4" />}
              <span className="hidden sm:inline">{darkMode ? 'Light' : 'Dark'}</span>
            </Button>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-[1440px] px-4 py-5 sm:px-6 lg:px-8">
        <main className="min-w-0 pb-8">
          <AnimatePresence mode="wait">
            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.2, ease: 'easeOut' }}
              className="space-y-6"
            >
              {children}
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      <AnimatePresence>
        {mobileOpen && (
          <motion.div className="fixed inset-0 z-40 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <button className="absolute inset-0 bg-slate-950/70 backdrop-blur-sm" onClick={() => setMobileOpen(false)} />
            <motion.aside
              initial={{ x: -320 }}
              animate={{ x: 0 }}
              exit={{ x: -320 }}
              transition={{ type: 'spring', stiffness: 240, damping: 28 }}
              className="relative flex h-full w-[320px] flex-col gap-4 border-r border-border/10 bg-bg p-4 shadow-soft"
            >
              <div className="flex items-center justify-between rounded-3xl border border-border/10 bg-panel/60 p-4">
                <div>
                  <p className="text-xs uppercase tracking-[0.28em] text-muted">StockSense</p>
                  <p className="font-semibold">AI Nowcasting</p>
                </div>
                <Button variant="secondary" size="sm" onClick={() => setMobileOpen(false)}>
                  <PanelLeftClose className="h-4 w-4" />
                </Button>
              </div>
              <nav className="glass-panel rounded-3xl p-3">{nav}</nav>
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
