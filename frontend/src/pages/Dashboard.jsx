import React, { useState, useEffect } from 'react';
import { getStocks, getTopPicks } from '../services/api';
import StockCard from '../components/dashboard/StockCard';
import TopPicks from '../components/dashboard/TopPicks';

const Dashboard = () => {
    const [stocks, setStocks] = useState([]);
    const [topPicks, setTopPicks] = useState([]);

    useEffect(() => {
        const fetchStocks = async () => {
            const response = await getStocks();
            setStocks(response.data);
        };
        const fetchTopPicks = async () => {
            const response = await getTopPicks();
            setTopPicks(response.data);
        };
        fetchStocks();
        fetchTopPicks();
    }, []);

    return (
        <div className="container mx-auto p-4">
            <h1 className="text-3xl font-bold mb-4">StockSense AI Dashboard</h1>
            
            <TopPicks stocks={topPicks} />

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {stocks.map(stock => (
                    <StockCard key={stock.symbol} stock={stock} />
                ))}
            </div>
        </div>
    );
};

export default Dashboard;
