import React from 'react';
import { Link } from 'react-router-dom';

const TopPicks = ({ stocks }) => {
    if (!stocks || stocks.length === 0) {
        return null;
    }

    return (
        <div className="mb-8 p-4 bg-gray-100 rounded-lg">
            <h2 className="text-2xl font-bold mb-3">Top AI Picks</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                {stocks.map(stock => (
                    <Link to={`/stock/${stock.stock_symbol}`} key={stock.stock_symbol} className="block p-3 border rounded bg-white shadow hover:bg-gray-50">
                        <h3 className="font-bold">{stock.stock_symbol}</h3>
                        <p>Long-term: {stock.long_term_score > 0 ? `+${stock.long_term_score}` : stock.long_term_score}</p>
                        <p className="text-sm text-green-600 font-semibold">{stock.recommendation}</p>
                    </Link>
                ))}
            </div>
        </div>
    );
};

export default TopPicks;
