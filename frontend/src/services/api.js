import axios from 'axios';
import { supabase } from '../lib/supabaseClient';

// If VITE_API_BASE_URL is not set, use relative URLs so Vite's dev proxy
// (see vite.config.js) can forward /api/* to the backend.
const API_URL = import.meta.env.VITE_API_BASE_URL || '';

const apiClient = axios.create({
    baseURL: `${API_URL}/api/v1`,
    headers: {
        'Content-Type': 'application/json',
    },
});

// Attach the Supabase access token when the user is signed in. Harmless on
// public endpoints (they ignore the header); required on gated ones like
// /stocks/analyze/{symbol} and POST /pipeline/run.
apiClient.interceptors.request.use(async (requestConfig) => {
    let token = null;
    if (supabase) {
        const { data } = await supabase.auth.getSession();
        token = data.session?.access_token;
    } else {
        const session = localStorage.getItem('stocksense-mock-session');
        if (session) {
            try {
                token = JSON.parse(session).access_token;
            } catch (e) {}
        }
    }
    if (token) {
        requestConfig.headers.Authorization = `Bearer ${token}`;
    }
    return requestConfig;
});

// Stock endpoints
export const getStocks = () => apiClient.get('/stocks/');
// Requires sign-in (see backend/routers/stocks.py) — runs a fresh LLM + market-data pass.
export const analyzeStock = (symbol) => apiClient.get(`/stocks/analyze/${symbol}`);
// Public: the most recently stored analysis, no LLM call.
export const getLatestAnalysis = (symbol) => apiClient.get(`/stocks/latest/${symbol}`);
export const getPrices = (symbol, days = 7) => apiClient.get(`/stocks/prices/${symbol}`, { params: { days } });
export const getDemoAnalysis = (symbol) => apiClient.get(`/demo/analyze/${symbol}`);

// Recommendation endpoints
export const getTopPicks = () => apiClient.get('/recommendations/top-picks');

// Pipeline endpoints
// Requires sign-in — scores the entire tracked universe (one LLM call per ticker).
export const runPipeline = (tickers) => apiClient.post('/pipeline/run', tickers ? { tickers } : undefined);
