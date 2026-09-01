import React from 'react';
import { ChartCandlestick } from 'lucide-react';

// Product column links to real, working destinations — the sections on this
// very page. Company/Legal don't: there's no About, Contact, Privacy, Terms,
// or Risk Disclosure page in this app yet, and a footer full of "#" links
// that go nowhere is worse than no link at all. They're listed as plain text
// for now (accurate information architecture, no dead links) rather than
// wired to pages that don't exist — add real routes here once they do.
const PRODUCT_LINKS = [
  { href: '#product', label: 'Analysis' },
  { href: '#signals', label: 'Signals' },
  { href: '#pricing', label: 'Pricing' },
];

const COMPANY_ITEMS = ['About', 'Contact'];
const LEGAL_ITEMS = ['Privacy', 'Terms', 'Risk Disclosure'];

function FooterColumn({ title, children }) {
  return (
    <div>
      <p className="text-xs font-semibold uppercase tracking-[0.24em] text-muted">{title}</p>
      <ul className="mt-4 space-y-2.5">{children}</ul>
    </div>
  );
}

export function Footer() {
  return (
    <footer className="rounded-3xl border border-border/10 bg-overlay/[0.03] p-6 sm:p-8">
      <div className="grid gap-10 lg:grid-cols-[1.3fr_1fr_1fr_1fr]">
        <div className="max-w-xs space-y-3">
          <div className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-xl bg-brand-500/15 text-brand-fg">
              <ChartCandlestick className="h-4 w-4" aria-hidden="true" />
            </span>
            <span className="text-[15px] font-semibold leading-none tracking-tight text-text">
              StockSense<span className="ml-1 font-medium text-brand-fg">AI</span>
            </span>
          </div>
          <p className="text-sm leading-6 text-muted">AI-powered stock research for NSE &amp; BSE.</p>
        </div>

        <FooterColumn title="Product">
          {PRODUCT_LINKS.map((link) => (
            <li key={link.href}>
              <a
                href={link.href}
                className="text-sm text-text/72 transition-colors duration-200 hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40 rounded"
              >
                {link.label}
              </a>
            </li>
          ))}
        </FooterColumn>

        <FooterColumn title="Company">
          {COMPANY_ITEMS.map((item) => (
            <li key={item} className="text-sm text-muted">
              {item}
            </li>
          ))}
        </FooterColumn>

        <FooterColumn title="Legal">
          {LEGAL_ITEMS.map((item) => (
            <li key={item} className="text-sm text-muted">
              {item}
            </li>
          ))}
        </FooterColumn>
      </div>

      <div className="mt-8 flex flex-col gap-4 border-t border-border/10 pt-6 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-xs text-muted">© {new Date().getFullYear()} StockSense AI</p>
        <p className="max-w-xl text-xs leading-5 text-muted">
          StockSense AI is a research and analysis tool, not financial advice. Markets carry risk, model outputs can
          be wrong, and past performance does not predict future results. Always do your own research.
        </p>
      </div>
    </footer>
  );
}
