# StockSense-AI

An intelligent stock analysis and nowcasting system powered by AI. StockSense-AI combines real-time market data, sentiment analysis, and advanced AI models to provide comprehensive stock recommendations and insights.

**🚀 [Quick Deployment Guide](./DEPLOYMENT.md)** - Deploy to Vercel + Render + Supabase

## 🎯 Overview

StockSense-AI is a full-stack application that leverages artificial intelligence to analyze stocks and provide data-driven investment insights. It aggregates data from multiple sources including news feeds, Reddit discussions, technical indicators, and fundamental metrics to deliver holistic stock analysis.

### Key Capabilities
- **AI-Powered Analysis**: Uses Claude AI for intelligent stock analysis and scoring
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

### Frontend Features
- **Dashboard**: Overview of top stock picks and performance metrics
- **Stock Details**: Detailed view with price charts and analysis
- **Predictions**: AI-powered stock predictions and forecasts
- **Stock Filtering**: Search and filter stocks by various criteria
- **Responsive Design**: Mobile-friendly interface using Tailwind CSS
- **Interactive Charts**: Real-time price visualization with Recharts

## 📋 Tech Stack

### Backend
- **Framework**: FastAPI (Python)
- **Database**: SQLAlchemy with SQLite (default) or PostgreSQL
- **AI/LLM**: Groq API (Free tier available)
- **Data Processing**: Pandas, NumPy
- **Web Scraping**: BeautifulSoup, Trafilatura
- **Job Scheduling**: APScheduler
- **Stock Data**: yfinance, Finnhub API
- **Sentiment Analysis**: VADER Sentiment
- **Reddit Integration**: PRAW (Python Reddit API Wrapper)
- **News Feeds**: feedparser
- **Server**: Uvicorn

### Frontend
- **Framework**: React 18
- **Build Tool**: Vite
- **Routing**: React Router v6
- **Styling**: Tailwind CSS
- **HTTP Client**: Axios
- **Charts**: Recharts
- **Animations**: Framer Motion
- **Icons**: Lucide React
- **UI Components**: Custom components with Tailwind

## 📁 Project Structure

```
StockSense-AI/
├── backend/
│   ├── app/
│   │   ├── api/v1/
│   │   │   └── endpoints/          # API route handlers
│   │   ├── core/                   # Configuration
│   │   ├── db/                     # Database utilities
│   │   ├── models/                 # SQLAlchemy models
│   │   └── services/               # Business logic
│   ├── agent/                      # AI analysis components
│   │   ├── parser.py               # Response parsing
│   │   ├── prompt_builder.py       # AI prompt construction
│   │   └── scorer.py               # Stock scoring logic
│   ├── data/                       # Data fetching services
│   │   ├── fundamentals_fetcher.py
│   │   ├── news_fetcher.py
│   │   ├── price_fetcher.py
│   │   └── sentiment_fetcher.py
│   ├── pipeline/                   # Data collection pipeline
│   │   ├── runner.py
│   │   └── scheduler.py
│   ├── signals/                    # Technical indicators
│   │   ├── aggregator.py
│   │   └── technical.py
│   ├── reddit/                     # Reddit integration
│   ├── config.py                   # Application settings
│   ├── database.py                 # Database setup
│   ├── main.py                     # FastAPI app entry point
│   ├── models.py                   # Data models
│   ├── schemas.py                  # Pydantic schemas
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
- `GET /` - Get recommended stocks
- `GET /top-picks` - Get top stock picks
- `POST /` - Generate new recommendations

### Scores (`/api/v1/scores`)
- `GET /` - Get stock scores
- `GET /{symbol}` - Get score for specific stock

### News (`/api/v1/news`)
- `GET /` - Get latest news
- `GET /{symbol}` - Get news for specific stock

### Public
- `GET /` - Root endpoint
- `GET /health` - Health check

### Demo (`/api/v1/demo`)
- Test endpoints for development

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
   - Use PRAW (Python Reddit API Wrapper)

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
7. **AI Analysis**: Generates insights using Claude API

## 🧠 AI Analysis

The system uses Claude AI to:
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
- `praw` - Reddit API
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

- [ ] Advanced portfolio analysis
- [ ] Backtesting engine
- [ ] User authentication & personal watchlists
- [ ] Mobile app
- [ ] Real-time alerts
- [ ] Options analysis
- [ ] Cryptocurrency support
- [ ] Machine learning predictions

## 🙏 Acknowledgments

- Claude AI for intelligent analysis
- yfinance for stock data
- Finnhub for financial fundamentals
- VADER for sentiment analysis
- Reddit/PRAW for community insights
