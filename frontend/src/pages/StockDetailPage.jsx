import React, { useState, useEffect } from 'react';
import { useParams } from 'react-router-dom';
import { analyzeStock } from '../services/api';

const StockDetailPage = () => {
    const { symbol } = useParams();
    const [analysis, setAnalysis] = useState(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        const fetchAnalysis = async () => {
            setLoading(true);
            const response = await analyzeStock(symbol);
            setAnalysis(response.data);
            setLoading(false);
        };
        fetchAnalysis();
    }, [symbol]);

    if (loading) {
        return <div>Loading analysis for {symbol}...</div>;
    }

    if (!analysis || analysis.error) {
        return <div>Error: {analysis?.error || "Could not fetch analysis."}</div>;
    }

    return (
        <div className="container mx-auto p-4">
            <h1 className="text-2xl font-bold">{analysis.stock_data.name} ({analysis.stock_data.symbol})</h1>
            <div className="mt-4 p-4 border rounded">
                <h2 className="text-xl">AI Analysis</h2>
                <p><strong>Short-term Score:</strong> {analysis.ai_score.short_term_score}</p>
                <p><strong>Long-term Score:</strong> {analysis.ai_score.long_term_score}</p>
                <p><strong>Recommendation:</strong> {analysis.ai_score.recommendation}</p>
                <p><strong>Summary:</strong> {analysis.ai_score.analysis_summary}</p>
            </div>
        </div>
    );
};

export default StockDetailPage;
