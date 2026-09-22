import React, { useEffect, useMemo, useState } from 'react';
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { Lock, LogIn, LogOut, Menu, MoonStar, PanelLeftClose, SunMedium, ChartLine, LayoutDashboard, User as UserIcon } from 'lucide-react';
import { cn } from '../../lib/utils';
import { useAuth } from '../../context/AuthContext';
import { LoginModal } from '../auth/LoginModal';
import { Button } from '../ui/Button';
import { Brand } from '../ui/Brand';
import { Navbar } from '../landing/Navbar';

function AccountControl() {
  const { isAuthConfigured, isDemoMode, user, signOut } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  if (!isAuthConfigured) return null;

  if (!user) {
    return (
      // The header sends users to the full page and remembers where they were,
      // unlike the gated in-page actions which open <LoginModal> in place.
      <div className="flex items-center gap-2">
        {isDemoMode && (
          <span className="hidden rounded-full bg-blue-500/10 px-2.5 py-0.5 text-[10px] font-medium text-blue-500 border border-blue-500/20 md:inline-block">
            Demo Auth
          </span>
        )}
        <Button
          variant="secondary"
          size="sm"
          onClick={() => navigate('/signin', { state: { from: location.pathname + location.search } })}
        >
          <LogIn className="h-4 w-4" />
          <span className="hidden sm:inline">Sign in</span>
        </Button>
      </div>
    );
  }

  return (
    <div className="relative">
      <div className="flex items-center gap-2">
        {isDemoMode && (
          <span className="hidden rounded-full bg-blue-500/10 px-2.5 py-0.5 text-[10px] font-medium text-blue-500 border border-blue-500/20 md:inline-block">
            Demo
          </span>
        )}
        <Button variant="secondary" size="sm" onClick={(e) => {
          e.stopPropagation();
          setMenuOpen((value) => !value);
        }}>
          <UserIcon className="h-4 w-4" />
          <span className="hidden max-w-[10rem] truncate sm:inline">{user.email}</span>
        </Button>
      </div>
      <AnimatePresence>
        {menuOpen && (
          <>
            <button aria-hidden="true" tabIndex={-1} className="fixed inset-0 z-40 cursor-default" onClick={() => setMenuOpen(false)} />
            <motion.div
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
              transition={{ duration: 0.15 }}
              className="absolute right-0 z-50 mt-2 w-56 rounded-2xl border border-border/10 bg-bg p-1.5 shadow-soft"
            >
              <div className="truncate rounded-xl px-3 py-2 text-xs text-muted">
                {user.email}
                {isDemoMode && <div className="mt-0.5 text-[10px] text-blue-500">Demo Account</div>}
              </div>
              <button
                className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left text-sm text-text transition hover:bg-overlay/10"
                onClick={() => {
                  setMenuOpen(false);
                  signOut();
                }}
              >
                <LogOut className="h-4 w-4" />
                Sign out
              </button>
            </motion.div>
          </>
        )}
      </AnimatePresence>
    </div>
  );
}

// `protected: true` mirrors the route guards in App.jsx — those destinations
// bounce to /signin, so signed-out users see them marked with a lock.
// No entry for "/" here: once signed in, the way back to the landing page
// is the StockSense logo/wordmark at the left of the header, not a tab.
const navItems = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, protected: true },
  { to: '/predict', label: 'Prediction', icon: ChartLine, protected: true },
];

function getInitialDarkMode() {
  if (typeof window === 'undefined') return true;
  const stored = window.localStorage.getItem('stocksense-theme');
  return stored === null ? true : stored === 'dark';
}

export function AppShell({ children }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  // Read the stored preference once, synchronously, via the lazy useState
  // initializer rather than an effect. A separate effect that both reads
  // localStorage on mount AND writes it on every darkMode change raced under
  // React 18 Strict Mode's double-invoke: the write effect could stomp
  // localStorage with the stale default before the read effect's state
  // update landed, silently reverting the user's choice on next reload.
  const [darkMode, setDarkMode] = useState(getInitialDarkMode);
  const location = useLocation();
  const navigate = useNavigate();
  const { user } = useAuth();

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

  const navItemClass =
    'group flex items-center gap-3 rounded-2xl px-4 py-3 text-sm font-medium transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40';
  const navIdleClass = 'text-muted hover:-translate-y-0.5 hover:bg-panel/70 hover:text-text';

  const nav = useMemo(
    () =>
      navItems.map((item) => {
        const Icon = item.icon;

        // Signed out, a gated entry still shows — it just routes to /signin and
        // remembers the destination, so the user lands there after signing in.
        if (item.protected && !user) {
          return (
            <button
              key={item.to}
              type="button"
              title="Sign in to unlock"
              onClick={() => navigate('/signin', { state: { from: item.to } })}
              className={cn(navItemClass, navIdleClass)}
            >
              <Icon className="h-4 w-4 transition-transform duration-200 group-hover:-translate-y-0.5" />
              <span>{item.label}</span>
              <Lock className="ml-auto h-3.5 w-3.5 opacity-60" />
            </button>
          );
        }

        return (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.exact}
            className={({ isActive }) => cn(navItemClass, isActive ? 'bg-panel text-text shadow-glow' : navIdleClass)}
          >
            {({ isActive }) => (
              <>
                <Icon className={cn('h-4 w-4 transition-transform duration-200 group-hover:-translate-y-0.5', isActive && 'text-brand-fg')} />
                <span>{item.label}</span>
              </>
            )}
          </NavLink>
        );
      }),
    [user, navigate],
  );

  // The landing page ("/") is a standalone marketing pitch with its own
  // Navbar (components/landing/Navbar.jsx) — brand, in-page section anchors,
  // Sign in / Get Started — and says nothing about Dashboard/Prediction. The
  // app header below links to exactly those pages, so it's swapped out for
  // every other route, which need it to navigate the app and sign out.
  const isLandingPage = location.pathname === '/';

  return (
    <div className="min-h-screen bg-bg text-text">
      {isLandingPage ? (
        <Navbar darkMode={darkMode} onToggleDarkMode={() => setDarkMode((value) => !value)} />
      ) : (
        <header className="sticky top-0 z-30 border-b border-border/10 bg-bg/90 backdrop-blur-xl">
          <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-4 px-4 py-3 sm:px-6 lg:px-8">
            <div className="flex items-center gap-3">
              <Button variant="secondary" size="sm" className="lg:hidden" onClick={() => setMobileOpen(true)}>
                <Menu className="h-4 w-4" />
              </Button>
              <Link
                to="/"
                className="rounded-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40"
              >
                <Brand size="md" tagline="Indian stock intelligence" />
              </Link>
            </div>

            <nav className="hidden items-center gap-1 rounded-2xl border border-border/10 bg-panel/50 p-1 lg:flex">{nav}</nav>

            <div className="flex items-center gap-2">
              <Button variant="secondary" size="sm" onClick={() => setDarkMode((value) => !value)}>
                {darkMode ? <SunMedium className="h-4 w-4" /> : <MoonStar className="h-4 w-4" />}
                <span className="hidden sm:inline">{darkMode ? 'Light' : 'Dark'}</span>
              </Button>
              <AccountControl />
            </div>
          </div>
        </header>
      )}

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
            <button className="absolute inset-0 bg-black/60 backdrop-blur-sm" onClick={() => setMobileOpen(false)} />
            <motion.aside
              initial={{ x: -320 }}
              animate={{ x: 0 }}
              exit={{ x: -320 }}
              transition={{ type: 'spring', stiffness: 240, damping: 28 }}
              className="relative flex h-full w-[320px] flex-col gap-4 border-r border-border/10 bg-bg p-4 shadow-soft"
            >
              <div className="flex items-center justify-between rounded-3xl border border-border/10 bg-panel/60 p-4">
                <Link
                  to="/"
                  onClick={() => setMobileOpen(false)}
                  className="rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40"
                >
                  <Brand />
                </Link>
                <Button variant="secondary" size="sm" onClick={() => setMobileOpen(false)}>
                  <PanelLeftClose className="h-4 w-4" />
                </Button>
              </div>
              <nav className="glass-panel rounded-3xl p-3">{nav}</nav>
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>

      <LoginModal />
    </div>
  );
}
