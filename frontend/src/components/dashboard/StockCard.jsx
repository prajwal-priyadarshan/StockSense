import React from 'react';
import { Link } from 'react-router-dom';

const StockCard = ({ stock }) => {
    return (
        <div className="border p-4 rounded-lg shadow hover:shadow-md transition-shadow">
            <h2 className="text-xl font-bold">{stock.name}</h2>
            <p className="text-gray-600">{stock.symbol}</p>
            <p>Sector: {stock.sector}</p>
            <p>Market Cap: ₹{stock.market_cap.toLocaleString()}</p>
            <Link to={`/stock/${stock.symbol}`} className="text-blue-500 hover:underline">
                View AI Analysis
            </Link>
        </div>
    );
};

export default StockCard;
