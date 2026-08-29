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
          <p className="text-rose-700 dark:text-rose-300 text-sm">{error}</p>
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
              <stop offset="5%" stopColor="#6b7c98" stopOpacity={0.3} />
              <stop offset="95%" stopColor="#6b7c98" stopOpacity={0} />
            </linearGradient>
          </defs>
          {/* rgb(var(--x) / a) is plain CSS, so these literal strings still
              resolve against the live theme variables and flip with light/dark
              — no re-render needed. */}
          <CartesianGrid strokeDasharray="3 3" stroke="rgb(var(--color-border) / 0.08)" />
          <XAxis
            dataKey="date"
            stroke="rgb(var(--color-muted) / 0.7)"
            style={{ fontSize: '12px' }}
          />
          <YAxis
            domain={[minPrice, maxPrice]}
            stroke="rgb(var(--color-muted) / 0.7)"
            style={{ fontSize: '12px' }}
            width={60}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: 'rgb(var(--color-panel) / 0.97)',
              border: '1px solid rgb(var(--color-border) / 0.14)',
              borderRadius: '0.75rem',
              boxShadow: '0 20px 60px rgba(0,0,0,0.35)',
            }}
            labelStyle={{ color: 'rgb(var(--color-text))' }}
            formatter={(value) => [`₹${value.toFixed(2)}`, 'Price']}
            cursor={{ stroke: 'rgba(107,124,152,0.35)' }}
          />
          <Line
            type="monotone"
            dataKey="close"
            stroke="#6b7c98"
            dot={false}
            strokeWidth={2}
            name="Close Price"
            isAnimationActive={true}
          />
        </LineChart>
      </ResponsiveContainer>

      <div className="mt-4 grid grid-cols-3 gap-3">
        <div className="p-3 bg-overlay/5 rounded-lg border border-border/10">
          <p className="text-muted text-xs mb-1">Min Price</p>
          <p className="text-text font-semibold">₹{minPrice.toFixed(2)}</p>
        </div>
        <div className="p-3 bg-overlay/5 rounded-lg border border-border/10">
          <p className="text-muted text-xs mb-1">Max Price</p>
          <p className="text-text font-semibold">₹{maxPrice.toFixed(2)}</p>
        </div>
        <div className="p-3 bg-overlay/5 rounded-lg border border-border/10">
          <p className="text-muted text-xs mb-1">Change</p>
          {data[0].close ? (
            <p
              className={
                data[data.length - 1].close >= data[0].close
                  ? 'text-emerald-700 dark:text-emerald-300 font-semibold'
                  : 'text-rose-700 dark:text-rose-300 font-semibold'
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
