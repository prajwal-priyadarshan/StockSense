import React from 'react';
import { BrowserRouter as Router, Route, Routes, Link } from 'react-router-dom';
import Dashboard from './pages/Dashboard';
import StockDetailPage from './pages/StockDetailPage';
import Home from './pages/Home';
import Prediction from './pages/Prediction';

function App() {
  return (
    <Router>
      <div style={{ padding: 12, borderBottom: '1px solid #eee', marginBottom: 12 }}>
        <Link to="/" style={{ marginRight: 12 }}>Dashboard</Link>
        <Link to="/home" style={{ marginRight: 12 }}>Home</Link>
        <Link to="/predict" style={{ marginRight: 12 }}>Prediction</Link>
      </div>

      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/home" element={<Home />} />
        <Route path="/predict" element={<Prediction />} />
        <Route path="/stock/:symbol" element={<StockDetailPage />} />
      </Routes>
    </Router>
  );
}

export default App;
