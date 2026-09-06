# StockSense-AI

An intelligent stock analysis and nowcasting system powered by AI. StockSense-AI combines real-time market data, sentiment analysis, and advanced AI models to provide comprehensive stock recommendations and insights.

**🚀 [Quick Deployment Guide](./DEPLOYMENT.md)** - Deploy to Vercel + Render + Supabase

**🗺️ [Enhancement Plan](./ENHANCEMENT_PLAN.md)** - Roadmap for market-wide news scraping → catalyst modelling → short/swing/medium/long-term stock baskets, including a **stock-pick discovery scraper** (§4.8 — top gainers/losers, 52-week highs, analyst upgrade lists) and a **free API catalogue** (§4.7) for price/fundamentals/news fallbacks

## 🎯 Overview

StockSense-AI is a full-stack application that leverages artificial intelligence to analyze stocks and provide data-driven investment insights. It aggregates data from multiple sources including news feeds, Reddit discussions, technical indicators, and fundamental metrics to deliver holistic stock analysis.

### Key Capabilities
- **AI-Powered Analysis**: Uses Groq-hosted Llama models for intelligent stock analysis and scoring
- **Real-time Data**: Fetches live stock prices, fundamentals, and market data
- **Sentiment Analysis**: Processes news and social media sentiment (Reddit integration)
- **Technical Indicators**: Calculates technical signals for market trends
- **News Aggregation**: Collects and analyzes stock-related news from multiple sources
- **Stock Recommendations**: Generates personalized stock recommendations based on multiple factors
- **Interactive Dashboard**: User-friendly interface to explore stocks and predictions

## 🚀 Features

### Backend Features
- **Stock Analysis Service**: Comprehensive analysis of individual stocks using AI
- **News Collection**: Automated news gathering from RSS feeds and web sources
- **Sentiment Analysis**: VADER sentiment scoring for news and social media
- **Technical Signal Detection**: Identification of technical trading patterns
- **Scheduling Pipeline**: Automated data collection and analysis using APScheduler
- **Reddit Integration**: Community sentiment collection from Reddit
- **RESTful API**: Comprehensive API endpoints for stock data, recommendations, and analysis
- **Auth-Gated Analysis**: Supabase Auth protects the expensive endpoints (live LLM analysis, bulk pipeline runs) while cached reads stay public — optional, disabled by default

### Frontend Features
- **Dashboard**: Overview of top stock picks and performance metrics
- **Stock Details**: Detailed view with price charts and analysis
- **Predictions**: AI-powered stock predictions and forecasts
- **Stock Filtering**: Search and filter stocks by various criteria
- **Responsive Design**: Mobile-friendly interface using Tailwind CSS
- **Interactive Charts**: Real-time price visualization with Recharts
- **Sign-in**: Email/password and Google sign-in via Supabase Auth, required only to run a fresh live analysis

## 📋 Tech Stack

**Backend**

![Python](https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Groq](https://img.shields.io/badge/Groq_LLM-F55036?style=for-the-badge&logo=groq&logoColor=white)
![Pandas](https://img.shields.io/badge/Pandas-150458?style=for-the-badge&logo=pandas&logoColor=white)
![APScheduler](https://img.shields.io/badge/APScheduler-4B8BBE?style=for-the-badge&logo=python&logoColor=white)
![Uvicorn](https://img.shields.io/badge/Uvicorn-2A2A2A?style=for-the-badge&logo=gunicorn&logoColor=white)

**Frontend**

![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![Vite](https://img.shields.io/badge/Vite-646CFF?style=for-the-badge&logo=vite&logoColor=white)
![TailwindCSS](https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=for-the-badge&logo=tailwindcss&logoColor=white)
![React Router](https://img.shields.io/badge/React_Router-CA4245?style=for-the-badge&logo=reactrouter&logoColor=white)
![Axios](https://img.shields.io/badge/Axios-5A29E4?style=for-the-badge&logo=axios&logoColor=white)
![Recharts](https://img.shields.io/badge/Recharts-FF6384?style=for-the-badge&logo=chartdotjs&logoColor=white)
![Framer Motion](https://img.shields.io/badge/Framer_Motion-0055FF?style=for-the-badge&logo=framer&logoColor=white)

**Infra & Services**

![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Vercel](https://img.shields.io/badge/Vercel-000000?style=for-the-badge&logo=vercel&logoColor=white)
![Render](https://img.shields.io/badge/Render-46E3B7?style=for-the-badge&logo=render&logoColor=white)

## 🔄 How It Works

```mermaid
flowchart LR
    A[Market Data<br/>yfinance + Finnhub] --> D[Processing<br/>Technical signals + Sentiment]
    B[News & Reddit<br/>RSS + Sentiment] --> D
    D --> E[AI Scoring<br/>Groq LLM]
    E --> F[(Database<br/>SQLite / PostgreSQL)]
    F --> G[FastAPI<br/>REST API]
    G --> H[React Dashboard<br/>Picks, charts & predictions]
```

1. **Collect** — prices from yfinance/Finnhub, news from RSS feeds, sentiment from Reddit
2. **Process** — technical indicators are calculated and sentiment is scored (VADER)
3. **Analyze** — Groq's LLM turns the combined signals into a recommendation + score
4. **Store** — results are saved to the database via SQLAlchemy
5. **Serve** — FastAPI exposes it all as a REST API
6. **Display** — the React dashboard shows top picks, stock details, and predictions

A nightly scheduler (APScheduler) re-runs this pipeline automatically for the whole tracked stock universe.

## 📁 Project Structure

```
StockSense-AI/
├── backend/
│   ├── routers/                    # API route handlers (FastAPI routers)
│   │   ├── stocks.py
│   │   ├── recommendations.py
│   │   ├── scores.py
│   │   ├── news.py
│   │   ├── pipeline.py
│   │   └── demo.py
│   ├── agent/                      # AI analysis components
│   │   ├── parser.py               # Response parsing
│   │   ├── prompt_builder.py       # AI prompt construction
│   │   └── scorer.py               # Stock scoring logic (Groq LLM + heuristic fallback)
│   ├── data/                       # Data fetching services
│   │   ├── fundamentals_fetcher.py
│   │   ├── news_fetcher.py
│   │   ├── price_fetcher.py
│   │   └── sentiment_fetcher.py    # Reddit sentiment via VADER
│   ├── pipeline/                   # Data collection pipeline
│   │   ├── runner.py                # Scores the whole tracked universe / a single ticker
│   │   ├── scheduler.py             # Nightly APScheduler job
│   │   └── seed.py                  # Seeds the stocks table on startup
│   ├── signals/                    # Technical indicators
│   │   ├── aggregator.py
│   │   └── technical.py
│   ├── config.py                   # Application settings
│   ├── database.py                 # Database setup
│   ├── main.py                     # FastAPI app entry point
│   ├── models.py                   # SQLAlchemy models
│   ├── schemas.py                  # Pydantic schemas
│   ├── Dockerfile
│   └── requirements.txt            # Python dependencies
│
└── frontend/
    ├── src/
    │   ├── components/             # React components
    │   │   ├── charts/            # Chart components
    │   │   ├── dashboard/         # Dashboard components
    │   │   ├── layout/            # Layout components
    │   │   └── ui/                # Reusable UI components
    │   ├── pages/                  # Page components
    │   │   ├── Dashboard.jsx
    │   │   ├── Home.jsx
    │   │   ├── Prediction.jsx
    │   │   └── StockDetailPage.jsx
    │   ├── services/               # API services
    │   ├── data/                   # Static data & demo data
    │   ├── lib/                    # Utility functions
    │   ├── App.jsx
    │   └── main.jsx
    ├── index.html
    ├── package.json
    ├── vite.config.js
    ├── tailwind.config.js
    └── postcss.config.js
```

## 🔧 Prerequisites

- **Python**: 3.8+
- **Node.js**: 16+ with npm
- **PostgreSQL** (optional, SQLite is default)
- **API Keys**:
  - Groq API key (get free at https://console.groq.com/)
  - Finnhub API key (for stock fundamentals)
  - Reddit API credentials (optional)

## 📦 Installation

### Backend Setup

1. **Navigate to backend directory**:
   ```bash
   cd backend
   ```

2. **Create a Python virtual environment**:
   ```bash
   python -m venv venv
   ```

3. **Activate the virtual environment**:
   - Windows:
     ```bash
     venv\Scripts\activate
     ```
   - macOS/Linux:
     ```bash
     source venv/bin/activate
     ```

4. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

5. **Create `.env` file** in the backend root (copy from template):
   ```bash
   cp .env.example .env
   ```
   Then edit `.env` and add your actual API keys:
   ```env
   # API Keys (get from their respective services - see Security section)
   FINNHUB_API_KEY=your_finnhub_api_key
   GROQ_API_KEY=your_groq_api_key

   # Database
   DATABASE_URL=postgresql://user:password@localhost/stocksense_ai
   # or use SQLite (default):
   SQLITE_URL=sqlite:///./stocknow.db

   # CORS Origins
   BACKEND_CORS_ORIGINS=["http://localhost:5173"]

   # Reddit (optional)
   REDDIT_DEFAULT_SUBREDDITS=stocks,investing,wallstreetbets

   # Supabase Auth (optional - see "Auth" below; omit to run with every endpoint open)
   SUPABASE_URL=https://your-project-id.supabase.co
   ```
   
   **⚠️ Important**: Never commit `.env` file. It's in `.gitignore` by default.

### Frontend Setup

1. **Navigate to frontend directory**:
   ```bash
   cd frontend
   ```

2. **Install dependencies**:
   ```bash
   npm install
   ```

3. **(Optional) Create `.env`** to enable sign-in — copy `frontend/.env.example`
   and fill in `VITE_SUPABASE_URL` / `VITE_SUPABASE_ANON_KEY` from the same
   Supabase project's **Settings → API** page. Without it, the app runs fully
   public with no sign-in button, same as before.

### Auth (optional)

Supabase Auth gates only the expensive endpoints — running a live AI analysis
and the bulk pipeline run. Everything else (dashboard, top picks, a stock's
last stored analysis) stays public whether or not auth is configured. See
[DEPLOYMENT.md § 1.4](./DEPLOYMENT.md#14-enable-supabase-auth) for the
Supabase-side setup (enabling email + Google providers).

## 🏃 Running the Application

### Local Development

#### Start Backend Server

```bash
cd backend
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000`
- API Documentation: `http://localhost:8000/docs`
- Alternative Docs: `http://localhost:8000/redoc`

#### Start Frontend Development Server

```bash
cd frontend
npm run dev
```

The application will be available at `http://localhost:5173`

#### Build Frontend for Production

```bash
cd frontend
npm run build
```

Output will be in the `dist/` directory.

### Run with Docker

The fastest way to run the whole stack (backend + frontend) with no local Python/Node setup:

```bash
docker compose up --build
```

- Backend API: `http://localhost:8000` (docs at `/docs`)
- Frontend: `http://localhost:8080`
- Compose also starts a `postgres:16` container (the same engine as production — Supabase/Render are both Postgres) and persists it in a named volume (`postgres-data`). The backend runs `alembic upgrade head` against it on every boot before starting; see `backend/alembic/README.md`.
- To use real AI scoring and fundamentals, export `GROQ_API_KEY` / `FINNHUB_API_KEY` in your shell before running `docker compose up` (they're passed through automatically) — without them the app falls back to heuristic scoring.
- To point at a hosted Postgres instead of the local container, set `DATABASE_URL` before running `docker compose up` — it overrides the container default.

Build/run the backend on its own (no Postgres) if you only need it and are fine with the SQLite fallback:

```bash
docker build -t stocksense-backend ./backend
docker run -p 8000:8000 -e GROQ_API_KEY=... -e FINNHUB_API_KEY=... stocksense-backend

docker build -t stocksense-frontend --build-arg VITE_API_BASE_URL=http://localhost:8000 ./frontend
docker run -p 8080:80 stocksense-frontend
```

### Production Deployment

For complete deployment instructions to production, see [DEPLOYMENT.md](./DEPLOYMENT.md)

**Quick Deployment Summary**:
- **Frontend**: Deploy to Vercel
- **Backend**: Deploy to Render
- **Database**: Use Supabase PostgreSQL

See [DEPLOYMENT.md](./DEPLOYMENT.md) for step-by-step instructions.

## 🔌 API Endpoints

### Stocks (`/api/v1/stocks`)
- `GET /` - Get all stocks
- `GET /{symbol}` - Get specific stock details
- `GET /{symbol}/analysis` - Get AI analysis for a stock

### Recommendations (`/api/v1/recommendations`)
- `GET /top-picks` - Highest long-term-score stocks, based on each stock's latest run

### Scores (`/api/v1/scores`)
- `GET /` - Get latest stock scores
- `GET /{symbol}` - Get latest score for a specific stock

### News (`/api/v1/news`)
- `GET /` - Get latest collected news
- `GET /{symbol}` - Get live news headlines for a specific stock

### Pipeline (`/api/v1/pipeline`)
- `POST /run` - Trigger the scoring pipeline on demand (optionally scoped to a list of tickers)

### Root
- `GET /` - Root endpoint
- `GET /health` - Health check

### Demo (`/api/v1/demo`)
- Mocked analysis endpoint the frontend falls back to when the live backend is unreachable

## 🎨 Frontend Pages

- **Home** (`/`) - Landing page with introduction
- **Dashboard** (`/dashboard`) - Overview of stocks and recommendations
- **Stock Details** (`/stock/:symbol`) - Detailed analysis of individual stocks
- **Predictions** (`/predict`) - AI-powered predictions and forecasts

## ⚙️ Configuration

### Backend Configuration (config.py)

```python
API_V1_STR = "/api/v1"
BACKEND_CORS_ORIGINS = ["http://localhost:5173"]
STOCK_UNIVERSE = ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN"]
```

Modify `STOCK_UNIVERSE` to analyze different stocks.

## 🔒 Security

### Important Security Notes

**Never commit sensitive data to the repository!**

- ⚠️ Never commit `.env` files - use `.env.example` as a template
- ⚠️ Never hardcode API keys in code
- ⚠️ Never commit database passwords
- ⚠️ Use `.gitignore` to prevent accidental commits

### Obtaining API Keys

1. **Groq API** (LLM Provider):
   - Visit: https://console.groq.com/
   - Sign up for free account
   - Create API key
   - Add to `.env` as `GROQ_API_KEY`

2. **Finnhub API** (Stock Fundamentals):
   - Visit: https://finnhub.io/
   - Register for free tier
   - Add to `.env` as `FINNHUB_API_KEY`

3. **Reddit API** (Optional):
   - Create app at: https://www.reddit.com/prefs/apps
   - Not required for the default setup: sentiment is pulled from Reddit's public search endpoint

### 🌐 Free Data & News API Options

The core stack (yfinance + Finnhub + RSS/Trafilatura + Reddit) needs no paid keys.
These are additional **free-tier** providers worth wiring in as fallbacks or for the
scraping/basket work in [ENHANCEMENT_PLAN.md §4.7](./ENHANCEMENT_PLAN.md#47-free-market-data--news-api-catalogue-research-pass--sept-2026).
Free-tier limits change often — confirm current numbers at signup before depending on
them.

| Provider | Free tier (approx.) | Use it for |
|---|---|---|
| [Finnhub](https://finnhub.io/) *(already used)* | 60 calls/min | Fundamentals, company news — current primary |
| [Twelve Data](https://twelvedata.com/) | ~800 req/day | NSE (`XNSE`)/BSE (`XBOM`)-aware price fallback when yfinance rate-limits |
| [Alpha Vantage](https://www.alphavantage.co/) | ~25 req/day | 50+ built-in technical indicators for occasional cross-checks (too thin to poll a whole universe) |
| [Financial Modeling Prep](https://financialmodelingprep.com/) | Several hundred req/day (endpoint-gated) | US fundamentals/statements cross-check |
| [Marketaux](https://www.marketaux.com/) | Free key, limited daily requests | News with **pre-resolved ticker sentiment** for 5,000+ symbols — a free second opinion for entity linking |
| [NewsData.io](https://newsdata.io/) | Free tier available | Backup general/business news source |
| `jugaad-data` / `nsepython` / `nselib` (PyPI, no key) | N/A — direct from NSE | Free NSE/BSE bhavcopy, historical data, India VIX — best source for point-in-time backtesting |
| NSE/BSE official bhavcopy CSV | Free, no key | Official EOD data export |

**Stock-pick discovery via scraping.** Beyond article news, the enhancement plan adds a
lightweight scraper (§4.8) over structured "top picks" pages — NSE's own Most
Active/Top Gainers-Losers/52-Week High-Low pages, Moneycontrol's gainers/losers pages,
Screener.in public screens, and Trendlyne analyst-rating lists — to surface candidate
tickers the moment they show up on a list, not only when an article mentions them. This
uses `pandas.read_html`/BeautifulSoup on structured tables (no LLM involved) and always
checks `robots.txt`/ToS and rate-limits politely first, per the scraping etiquette in
[ENHANCEMENT_PLAN.md §13.1](./ENHANCEMENT_PLAN.md#131-scraping-etiquette-do-this-properly).

### Environment Variables Template

Use `.env.example` as a reference, then create your own `.env` with actual credentials:

```bash
cp backend/.env.example backend/.env
# Edit backend/.env with your actual API keys
```

### Production Deployment

- Use environment-specific secrets management (e.g., AWS Secrets Manager, HashiCorp Vault)
- Use strong, unique credentials
- Rotate API keys regularly
- Never expose `.env` files in production
- Use role-based access control for databases

### Environment Variables

See the `.env` file setup section above for all available configuration options.

## 📊 Data Pipeline

The application includes an automated data collection and analysis pipeline:

1. **Scheduler** (`pipeline/scheduler.py`): Orchestrates periodic data collection
2. **Price Fetcher**: Retrieves stock prices from yfinance
3. **News Fetcher**: Collects news from RSS feeds
4. **Sentiment Fetcher**: Analyzes sentiment from various sources
5. **Fundamentals Fetcher**: Gathers financial fundamentals from Finnhub
6. **Technical Signals**: Calculates technical indicators
7. **AI Analysis**: Generates insights using the Groq API (Llama models)

## 🧠 AI Analysis

The system uses a Groq-hosted LLM to:
- Analyze stock fundamentals and technical indicators
- Generate investment recommendations
- Provide contextual insights based on news and sentiment
- Score stocks based on multiple factors

## 🐍 Python Packages

Key dependencies:
- `fastapi` - Web framework
- `sqlalchemy` - ORM
- `pydantic` - Data validation

- `pandas` - Data manipulation
- `yfinance` - Stock price data
- `requests` - HTTP client
- `beautifulsoup4` - Web scraping
- `groq` - LLM inference client
- `vaderSentiment` - Sentiment analysis

## 📱 Frontend Packages

Key dependencies:
- `react` - UI library
- `react-router-dom` - Routing
- `axios` - HTTP client
- `recharts` - Charts
- `tailwindcss` - Styling
- `framer-motion` - Animations

## 🚨 Troubleshooting

### Backend Issues

**Port already in use**:
```bash
python -m uvicorn main:app --port 8001
```

**API key errors**:
Ensure all required API keys are set in `.env` file.

**Database errors**:
Reset database with:
```bash
rm stocknow.db  # For SQLite
```

### Frontend Issues

**Module not found errors**:
```bash
npm install
```

**Port 5173 already in use**:
```bash
npm run dev -- --port 5174
```

### Deployment Issues

For production deployment troubleshooting, see [DEPLOYMENT.md - Troubleshooting Section](./DEPLOYMENT.md#-common-issues--troubleshooting)

## 🤝 Contributing

1. Create a feature branch
2. Make your changes
3. Test thoroughly
4. Submit a pull request

## 📝 License

This project is licensed under the MIT License.

## 📞 Support

For issues and questions, please create an issue in the repository.

## 🗺️ Roadmap

See [ENHANCEMENT_PLAN.md](./ENHANCEMENT_PLAN.md) for the full, detailed build plan. Highlights:

- [ ] Market-wide news crawling with entity linking (news → ticker)
- [ ] Stock-pick discovery scraping — top gainers/losers, 52-week highs, analyst upgrade lists (§4.8)
- [ ] Free multi-provider API fallback chain for price/fundamentals/news (§4.7)
- [ ] Catalyst modelling & durability-based basket routing (short/swing/medium/long-term)
- [ ] Narrative threads, divergence radar, bear-case engine (§12 signature features)
- [ ] Advanced portfolio analysis
- [ ] Backtesting engine
- [ ] User authentication & personal watchlists
- [ ] Mobile app
- [ ] Real-time alerts
- [ ] Options analysis
- [ ] Cryptocurrency support
- [ ] Machine learning predictions

## 🙏 Acknowledgments

- Groq for fast, free-tier LLM inference
- yfinance for stock data
- Finnhub for financial fundamentals
- VADER for sentiment analysis
- Reddit for community insights
- Twelve Data, Marketaux, NewsData.io, and the NSE/BSE community libraries
  (`jugaad-data`, `nsepython`, `nselib`) for the free-tier fallback data sources
  explored in the enhancement plan
