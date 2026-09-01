import React from 'react';
import { ChevronDown } from 'lucide-react';
import { Section, SectionHeading } from './primitives';

const FAQS = [
  {
    question: 'Is this investment advice?',
    answer:
      'No. StockSense AI is a research tool. Every score is a model estimate built from public data, not a recommendation to buy or sell, and no output accounts for your circumstances or risk tolerance. Do your own diligence before acting.',
  },
  {
    question: 'Which markets are covered?',
    answer:
      'Indian equities listed on the NSE and BSE. A curated universe of large-caps is tracked out of the box, and analysis accepts any ticker in those exchanges.',
  },
  {
    question: 'Where does the data come from?',
    answer:
      'Prices and fundamentals come from yfinance and Finnhub, news from public RSS feeds, and community sentiment from public Reddit search. Technical indicators are computed in-house from the price history.',
  },
  {
    question: 'How current is a score?',
    answer:
      'Cached results are served instantly so browsing stays fast. Running a live analysis rebuilds the score from current prices, fresh articles, and recent discussion at the moment you press the button.',
  },
  {
    question: 'Do I need an account?',
    answer:
      'Browsing this page is open to everyone. An account is required to go past this overview, since the analysis behind it calls paid data and model APIs.',
  },
  {
    question: 'What model generates the rationale?',
    answer:
      'A Groq-hosted Llama model writes the plain-English explanation on top of the numeric signals. The numbers are computed deterministically first; the model explains them rather than inventing them.',
  },
];

export function Faq() {
  return (
    <Section>
      <SectionHeading eyebrow="FAQ" title="Questions worth answering before you sign in." />

      <div className="mt-8 grid gap-3 lg:grid-cols-2">
        {FAQS.map((faq) => (
          <details
            key={faq.question}
            className="group rounded-2xl border border-border/10 bg-overlay/5 p-5 transition-colors duration-200 hover:bg-overlay/10 [&_summary::-webkit-details-marker]:hidden"
          >
            <summary className="flex cursor-pointer list-none items-center justify-between gap-4 text-sm font-medium text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-300/40">
              {faq.question}
              <ChevronDown className="h-4 w-4 flex-shrink-0 text-muted transition-transform duration-200 group-open:rotate-180" />
            </summary>
            <p className="mt-3 text-xs leading-6 text-muted">{faq.answer}</p>
          </details>
        ))}
      </div>
    </Section>
  );
}
