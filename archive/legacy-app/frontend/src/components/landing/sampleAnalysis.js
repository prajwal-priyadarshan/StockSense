// Single source of truth for the illustrative TCS.NS analysis shown across
// the landing page (hero preview, signal-overview, horizons, and the large
// analysis preview). Keeping one canonical object means every section quotes
// the same score, decision, and breakdown instead of drifting apart as copy
// gets edited independently. This is sample output for a real product
// feature, not live data — every section that renders it labels it as such.
export const SAMPLE_STOCK = {
  symbol: 'TCS.NS',
  name: 'Tata Consultancy Services',
  exchange: 'NSE',
  price: 4218.6,
  changePct: 1.8,
  priceSeries: [3980, 3944, 4012, 3998, 4065, 4041, 4120, 4098, 4176, 4152, 4204, 4218.6],
};

export const SAMPLE_HORIZONS = [
  { key: '1D', value: 0.24 },
  { key: '1W', value: 0.41 },
  { key: '1M', value: 0.62 },
];

export const SAMPLE_HORIZON_QUESTIONS = {
  '1D': 'What could matter tomorrow?',
  '1W': 'What is the near-term trend?',
  '1M': 'What does the medium-term picture suggest?',
};

export const SAMPLE_BREAKDOWN = [
  { key: 'Technical', value: 0.72 },
  { key: 'Fundamentals', value: 0.61 },
  { key: 'News', value: 0.48 },
  { key: 'Community', value: 0.31 },
];

export const SAMPLE_SCORE = 0.62;
export const SAMPLE_DECISION = 'BUY';
export const SAMPLE_CONFIDENCE = 'Medium confidence';

export const SAMPLE_EXPLANATION =
  'Momentum is constructive with supportive sentiment and a stable medium-term bias.';

export const SAMPLE_REASONS = [
  'Momentum is constructive',
  'Fundamentals remain stable',
  'News sentiment improved',
  'Community sentiment is neutral',
];

export const SAMPLE_META = [
  { value: '14', label: 'news items' },
  { value: '38', label: 'Reddit mentions' },
  { value: '6', label: 'technical indicators' },
];
