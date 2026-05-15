import React, { useState } from 'react';
import { analyzeStock } from '../services/api';

export default function Prediction() {
  const [symbol, setSymbol] = useState('TCS.NS');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    setResult(null);
    try {
      const res = await analyzeStock(symbol.trim());
      setResult(res.data || res);
    } catch (err) {
      setError(err?.response?.data || err.message || 'Request failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ padding: 20 }}>
      <h2>Realtime Prediction</h2>
      <form onSubmit={submit} style={{ marginBottom: 12 }}>
        <label>
          Symbol: &nbsp;
          <input value={symbol} onChange={(e) => setSymbol(e.target.value)} />
        </label>
        <button type="submit" style={{ marginLeft: 8 }} disabled={loading}>
          {loading ? 'Analysing...' : 'Analyse'}
        </button>
      </form>

      {error && (
        <div style={{ color: 'red' }}>
          <strong>Error:</strong> {JSON.stringify(error)}
        </div>
      )}

      {result && (
        <div style={{ whiteSpace: 'pre-wrap', background: '#fafafa', padding: 12 }}>
          <h3>Result</h3>
          <pre style={{ fontSize: 12 }}>{JSON.stringify(result, null, 2)}</pre>
        </div>
      )}

      {!result && !error && <div>Enter an Indian stock ticker (e.g. TCS.NS) and click Analyse.</div>}
    </div>
  );
}
