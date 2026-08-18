import React from 'react';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { cn } from '../../lib/utils';

export function StockPriceChart({ data, loading = false, error = null }) {
  if (loading) {
    return (
      <div className="glass-panel rounded-3xl p-6 h-80 flex items-center justify-center">
        <div className="text-center">
          <div className="h-2 w-2 rounded-full bg-brand-500 mx-auto mb-3 animate-pulse"></div>
          <p className="text-muted text-sm">Loading price data...</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="glass-panel rounded-3xl p-6 h-80 flex items-center justify-center">
        <div className="text-center">
          <p className="text-danger text-sm">{error}</p>
        </div>
      </div>
    );
  }

  if (!data || data.length === 0) {
    return (
      <div className="glass-panel rounded-3xl p-6 h-80 flex items-center justify-center">
        <p className="text-muted">No price data available</p>
      </div>
    );
  }

  // Format data for chart - use close prices
  const chartData = data.map(item => ({
    date: new Date(item.date).toLocaleDateString('en-IN', {
      month: 'short',
      day: 'numeric',
    }),
    close: item.close,
    high: item.high,
    low: item.low,
  }));

  const minPrice = Math.min(...data.map(d => d.low)) * 0.99;
  const maxPrice = Math.max(...data.map(d => d.high)) * 1.01;

  return (
    <div className={cn('glass-panel rounded-3xl p-6')}>
      <div className="mb-4">
        <h3 className="text-text font-semibold text-lg">Price Trend</h3>
        <p className="text-muted text-sm">Last 7 days</p>
      </div>
      
      <ResponsiveContainer width="100%" height={320}>
        <LineChart data={chartData} margin={{ top: 5, right: 30, left: 0, bottom: 5 }}>
          <defs>
            <linearGradient id="colorClose" x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor="#6366f1" stopOpacity={0.3} />
              <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
          <XAxis
            dataKey="date"
            stroke="rgba(255,255,255,0.3)"
            style={{ fontSize: '12px' }}
          />
          <YAxis
            domain={[minPrice, maxPrice]}
            stroke="rgba(255,255,255,0.3)"
            style={{ fontSize: '12px' }}
            width={60}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: 'rgba(6, 8, 22, 0.95)',
              border: '1px solid rgba(255,255,255,0.1)',
              borderRadius: '0.75rem',
              boxShadow: '0 20px 60px rgba(0,0,0,0.5)',
            }}
            labelStyle={{ color: '#f5f7fb' }}
            formatter={(value) => [`₹${value.toFixed(2)}`, 'Price']}
            cursor={{ stroke: 'rgba(99,102,241,0.3)' }}
          />
          <Line
            type="monotone"
            dataKey="close"
            stroke="#6366f1"
            dot={false}
            strokeWidth={2}
            name="Close Price"
            isAnimationActive={true}
          />
        </LineChart>
      </ResponsiveContainer>

      <div className="mt-4 grid grid-cols-3 gap-3">
        <div className="p-3 bg-white/5 rounded-lg border border-white/10">
          <p className="text-muted text-xs mb-1">Min Price</p>
          <p className="text-text font-semibold">₹{minPrice.toFixed(2)}</p>
        </div>
        <div className="p-3 bg-white/5 rounded-lg border border-white/10">
          <p className="text-muted text-xs mb-1">Max Price</p>
          <p className="text-text font-semibold">₹{maxPrice.toFixed(2)}</p>
        </div>
        <div className="p-3 bg-white/5 rounded-lg border border-white/10">
          <p className="text-muted text-xs mb-1">Change</p>
          {data[0].close ? (
            <p
              className={
                data[data.length - 1].close >= data[0].close
                  ? 'text-success font-semibold'
                  : 'text-danger font-semibold'
              }
            >
              {((data[data.length - 1].close - data[0].close) / data[0].close * 100).toFixed(2)}%
            </p>
          ) : (
            <p className="text-muted font-semibold">—</p>
          )}
        </div>
      </div>
    </div>
  );
}
