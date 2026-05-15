import React from 'react';

export default function Home() {
  return (
    <div style={{ padding: 20 }}>
      <h1>StockSense AI</h1>
      <p>Minimal frontend for the StockSense AI project.</p>
      <p>
        This project combines price data, news, and Reddit sentiment to produce
        short-term signals for stocks. Use the Prediction tab to request an
        on-demand analysis for a ticker symbol.
      </p>
      <p>Notes:</p>
      <ul>
        <li>The backend exposes endpoints under <code>/api/v1</code>.</li>
        <li>Use exchange-specific tickers (for Indian stocks use <code>TICKER.NS</code>).</li>
      </ul>
    </div>
  );
}
