import axios from 'axios';

// If VITE_API_BASE_URL is not set, use relative URLs so Vite's dev proxy
// (see vite.config.js) can forward /api/* to the backend.
const API_URL = import.meta.env.VITE_API_BASE_URL || '';

const apiClient = axios.create({
    baseURL: `${API_URL}/api/v1`,
    headers: {
        'Content-Type': 'application/json',
    },
});

// Stock endpoints
export const getStocks = () => apiClient.get('/stocks/');
export const analyzeStock = (symbol) => apiClient.get(`/stocks/analyze/${symbol}`);
export const getPrices = (symbol, days = 7) => apiClient.get(`/stocks/prices/${symbol}`, { params: { days } });
export const getDemoAnalysis = (symbol) => apiClient.get(`/demo/analyze/${symbol}`);

// Recommendation endpoints
export const getTopPicks = () => apiClient.get('/recommendations/top-picks');
