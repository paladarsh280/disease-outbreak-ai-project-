import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { 
  AreaChart, Area, BarChart, Bar, XAxis, YAxis, CartesianGrid, 
  Tooltip, Legend, ResponsiveContainer, Cell
} from 'recharts';
import { Activity, ShieldAlert, Thermometer, Droplets, MapPin, Search, Brain, ChevronRight, AlertTriangle, TrendingUp } from 'lucide-react';
import { MapContainer, TileLayer, CircleMarker, Popup } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import './index.css';

const API_URL = 'http://localhost:8000';

function App() {
  const [data, setData] = useState({});
  const [states, setStates] = useState([]);
  const [selectedState, setSelectedState] = useState('');
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [activePage, setActivePage] = useState('dashboard');
  const [modelInfo, setModelInfo] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [geoPredictions, setGeoPredictions] = useState([]);
  const [modelComparison, setModelComparison] = useState([]);

  useEffect(() => {
    fetchData();
    fetchModelInfo();
    fetchAlerts();
    fetchGeoPredictions();
    fetchModelComparison();
  }, []);

  const fetchData = async () => {
    try {
      const response = await axios.get(`${API_URL}/api/predictions`);
      if (response.data.status === 'success') {
        setData(response.data.data);
        setStates(response.data.states);
        setSelectedState(response.data.states[0] || '');
      }
      setLoading(false);
    } catch (error) {
      console.error("Error fetching data:", error);
      setLoading(false);
    }
  };

  const fetchModelInfo = async () => {
    try {
      const response = await axios.get(`${API_URL}/api/model-info`);
      if (response.data.status === 'success') setModelInfo(response.data);
    } catch (error) {
      console.error("Error fetching model info:", error);
    }
  };

  const fetchModelComparison = async () => {
    try {
      const response = await axios.get(`${API_URL}/api/model-comparison`);
      if (response.data.status === 'success') setModelComparison(response.data.comparison || []);
    } catch (error) {
      console.error("Error fetching model comparison:", error);
    }
  };

  const fetchAlerts = async () => {
    try {
      const response = await axios.get(`${API_URL}/api/alerts`);
      if (response.data.status === 'success') setAlerts(response.data.alerts || []);
    } catch (error) {
      console.error("Error fetching alerts:", error);
    }
  };

  const fetchGeoPredictions = async () => {
    try {
      const response = await axios.get(`${API_URL}/api/geo-predictions`);
      if (response.data.status === 'success') setGeoPredictions(response.data.data || []);
    } catch (error) {
      console.error("Error fetching geo predictions:", error);
    }
  };

  if (loading) {
    return (
      <div className="loader-container">
        <Activity size={48} className="animate-spin" />
        <h2>Initializing Disease Intel Engine...</h2>
      </div>
    );
  }

  const selectedData = data[selectedState] || [];
  
  const buildChartData = () => {
    const timepoints = ['W1', 'W2', 'W3', 'W4'];
    return timepoints.map((tp, idx) => {
      let obj = { name: `Week ${idx + 1}` };
      selectedData.slice(0, 3).forEach(disease => {
        obj[disease.disease] = Math.max(0, disease[`pred_w${idx + 1}`]).toFixed(1);
      });
      return obj;
    });
  };

  const chartData = buildChartData();
  const topDisease = selectedData[0];
  const chartColors = ['#f97316', '#3b82f6', '#10b981'];
  const filteredStates = states.filter(s => s.toLowerCase().includes(searchQuery.toLowerCase()));

  // National Risk Rankings
  const getNationalRisk = () => {
    return states.map(state => {
      const stateData = data[state] || [];
      const totalRisk = stateData.reduce((acc, curr) => acc + curr.total_4w, 0);
      const hasOutbreak = stateData.some(d => d.is_outbreak);
      return { state, risk: totalRisk, hasOutbreak };
    }).sort((a, b) => b.risk - a.risk);
  };

  const nationalRisk = getNationalRisk();

  // SHAP feature importance data
  const buildShapData = () => {
    if (!modelInfo?.shap_importances) return [];
    return Object.entries(modelInfo.shap_importances)
      .slice(0, 12)
      .map(([name, value]) => ({
        name: name.replace('cases_', '').replace('season_', 'S:').replace('dis_', 'D:').replace('_', ' '),
        importance: (value * 100).toFixed(1)
      }));
  };

  const shapData = buildShapData();

  // XGBoost feature importance
  const buildFeatureData = () => {
    if (!modelInfo?.feature_importances) return [];
    return Object.entries(modelInfo.feature_importances)
      .slice(0, 12)
      .map(([name, value]) => ({
        name: name.replace('cases_', '').replace('season_', 'S:').replace('dis_', 'D:').replace('_', ' '),
        importance: (value * 100).toFixed(1)
      }));
  };

  const featureData = buildFeatureData();

  const barColors = [
    '#f97316', '#fb923c', '#fdba74', '#fed7aa', '#ffedd5',
    '#3b82f6', '#60a5fa', '#93c5fd', '#bfdbfe', '#dbeafe', '#a78bfa', '#c4b5fd'
  ];

  // Model metrics
  const xgbMetrics = modelInfo?.metrics?.xgboost || {};
  const arimaMetrics = modelInfo?.metrics?.arima || {};

  return (
    <div className="app-container">
      {/* Sidebar */}
      <div className="sidebar">
        <div className="header-title">
          <Activity color="#60a5fa" size={28} />
          <span>EpiWatch PRO</span>
        </div>

        <div className="nav-tabs">
          {['dashboard', 'map', 'model'].map(page => (
            <button key={page}
              className={`nav-tab ${activePage === page ? 'active' : ''}`}
              onClick={() => setActivePage(page)}
            >
              {page === 'dashboard' && <><MapPin size={14} /> Dash</>}
              {page === 'map' && <><Thermometer size={14} /> Map</>}
              {page === 'model' && <><Brain size={14} /> Model</>}
            </button>
          ))}
        </div>
        
        {/* Alert Banner */}
        {alerts.length > 0 && (
          <div style={{
            background: 'rgba(239, 68, 68, 0.15)',
            border: '1px solid rgba(239, 68, 68, 0.3)',
            borderRadius: '10px',
            padding: '12px',
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
          }}>
            <AlertTriangle size={20} color="#ef4444" />
            <div>
              <div style={{ fontWeight: 600, fontSize: '0.85rem', color: '#fca5a5' }}>
                {alerts.length} Active Alert{alerts.length > 1 ? 's' : ''}
              </div>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                Threshold-based outbreak warnings
              </div>
            </div>
          </div>
        )}

        {activePage === 'dashboard' && (
          <>
            <div style={{ position: 'relative', marginTop: '4px' }}>
              <Search size={18} color="var(--text-secondary)" style={{ position: 'absolute', top: '10px', left: '12px' }} />
              <input 
                type="text" placeholder="Search State..." value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                style={{
                  width: '100%', padding: '10px 10px 10px 40px', borderRadius: '8px', 
                  background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)',
                  color: 'white', outline: 'none', fontFamily: 'Inter, sans-serif'
                }}
              />
            </div>
            <div className="state-list">
              {filteredStates.map(state => (
                <div key={state} 
                  className={`state-item ${selectedState === state ? 'active' : ''}`}
                  onClick={() => setSelectedState(state)}
                >
                  <span>{state}</span>
                  <ChevronRight size={14} style={{ opacity: 0.4 }} />
                </div>
              ))}
            </div>
          </>
        )}

        {activePage === 'model' && (
          <div style={{ padding: '12px 0', color: 'var(--text-secondary)', fontSize: '0.85rem', lineHeight: '1.8' }}>
            <p style={{ color: 'var(--text-primary)', fontWeight: 600 }}>Architecture</p>
            <p>- XGBoost (reg:squarederror)</p>
            <p>- Log1p Target Transform</p>
            <p>- Climate Integration</p>
            <p>- SHAP Interpretability</p>
            <p>- ARIMA Baseline Comparison</p>
            <hr style={{ border: 'none', borderTop: '1px solid var(--surface-border)', margin: '12px 0' }} />
            <p style={{ color: 'var(--text-primary)', fontWeight: 600 }}>Data Sources</p>
            <p>- IDSP Outbreak Reports</p>
            <p>- Climate (Temp/Precip/LAI)</p>
            <p>- {xgbMetrics.training_rows || '3000'}+ training records</p>
          </div>
        )}
      </div>

      {/* Main Content */}
      <div className="main-content">
        
        {/* === DASHBOARD === */}
        {activePage === 'dashboard' && (
          <>
            <header style={{ marginBottom: '10px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <h1 style={{ fontSize: '1.8rem', display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <MapPin color="var(--accent-color)" /> {selectedState}
                </h1>
                <p style={{ color: 'var(--text-secondary)' }}>Spatio-Temporal Forecast with Climate Intelligence</p>
              </div>
              <div className="glass-panel" style={{ padding: '8px 16px', display: 'flex', gap: '16px', fontSize: '0.85rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Thermometer size={14} color="#fb923c" /> Temp
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Droplets size={14} color="#60a5fa" /> Precip
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <TrendingUp size={14} color="#10b981" /> LAI
                </div>
              </div>
            </header>

            {/* KPIs */}
            <div className="metrics-grid">
              <div className="glass-panel metric-card">
                <div className="metric-header">
                  <span className="metric-title">Top Threat</span>
                  <ShieldAlert color="var(--danger-color)" size={22} />
                </div>
                <div className="metric-value" style={{fontSize:'2rem'}}>{topDisease ? topDisease.disease : 'N/A'}</div>
                <div style={{ color: 'var(--text-secondary)', fontSize: '0.8rem' }}>
                  {topDisease ? `${topDisease.percentage.toFixed(1)}% of state burden` : ''}
                </div>
              </div>
              <div className="glass-panel metric-card">
                <div className="metric-header">
                  <span className="metric-title">4-Week Forecast</span>
                  <Activity color="var(--warning-color)" size={22} />
                </div>
                <div className="metric-value" style={{fontSize:'2rem'}}>
                  {selectedData.reduce((acc, curr) => acc + curr.total_4w, 0).toFixed(0)}
                  <span style={{fontSize:'0.9rem', color:'gray'}}> cases</span>
                </div>
              </div>
              <div className="glass-panel metric-card">
                <div className="metric-header">
                  <span className="metric-title">Risk Rank</span>
                  <MapPin color="var(--success-color)" size={22} />
                </div>
                <div className="metric-value" style={{fontSize:'2rem'}}>
                  #{nationalRisk.findIndex(r => r.state === selectedState) + 1}
                  <span style={{fontSize:'0.9rem', color:'gray'}}> of {states.length}</span>
                </div>
              </div>
            </div>

            {/* Charts */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '24px' }}>
              {/* National Heatmap */}
              <div className="glass-panel chart-container">
                <h3 className="section-title">National Risk Heatmap</h3>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(80px, 1fr))', gap: '6px', padding: '8px' }}>
                  {nationalRisk.slice(0, 30).map((r) => {
                    const opacity = r.risk > 200 ? 0.95 : r.risk > 100 ? 0.7 : r.risk > 50 ? 0.45 : 0.2;
                    const bg = r.hasOutbreak ? `rgba(239, 68, 68, ${opacity})` : `rgba(249, 115, 22, ${opacity})`;
                    return (
                      <div key={r.state} onClick={() => setSelectedState(r.state)}
                        style={{
                          background: bg, padding: '6px', borderRadius: '6px',
                          fontSize: '0.6rem', textAlign: 'center', cursor: 'pointer',
                          transition: 'all 0.2s',
                          border: selectedState === r.state ? '2px solid white' : '1px solid rgba(255,255,255,0.1)',
                          fontWeight: 600, color: opacity > 0.4 ? '#000' : '#fff'
                        }}
                      >
                        {r.state.substring(0, 12)}
                        {r.hasOutbreak && <div style={{fontSize:'0.5rem', color:'#fff', background:'#ef4444', borderRadius:'3px', marginTop:'2px', padding:'1px'}}>ALERT</div>}
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Trajectory */}
              <div className="glass-panel chart-container">
                <h3 className="section-title">Outbreak Trajectory (4 Weeks)</h3>
                <ResponsiveContainer width="100%" height="85%">
                  <AreaChart data={chartData} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
                    <defs>
                      {selectedData.slice(0, 3).map((d, i) => (
                        <linearGradient key={d.disease} id={`color${i}`} x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor={chartColors[i]} stopOpacity={0.4}/>
                          <stop offset="95%" stopColor={chartColors[i]} stopOpacity={0}/>
                        </linearGradient>
                      ))}
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                    <XAxis dataKey="name" stroke="rgba(255,255,255,0.4)" />
                    <YAxis stroke="rgba(255,255,255,0.4)" />
                    <Tooltip contentStyle={{ backgroundColor: 'rgba(11,15,25,0.95)', borderColor: 'rgba(255,255,255,0.1)', borderRadius: '8px' }} />
                    <Legend />
                    {selectedData.slice(0, 3).map((disease, idx) => (
                      <Area key={disease.disease} type="monotone" dataKey={disease.disease} 
                        stroke={chartColors[idx]} fillOpacity={1} fill={`url(#color${idx})`} strokeWidth={3} />
                    ))}
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Alerts Table */}
            {alerts.length > 0 && (
              <div className="glass-panel" style={{ marginTop: '24px' }}>
                <h3 className="section-title" style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <AlertTriangle size={18} color="#ef4444" /> Threshold-Based Outbreak Alerts
                </h3>
                <table className="disease-table">
                  <thead>
                    <tr>
                      <th>State</th><th>Disease</th><th>Predicted</th><th>Threshold</th><th>Risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    {alerts.map((a, i) => (
                      <tr key={i}>
                        <td style={{ fontWeight: 500 }}>{a.state}</td>
                        <td>{a.disease}</td>
                        <td style={{ fontWeight: 600 }}>{a.pred_cases}</td>
                        <td>{a.threshold}</td>
                        <td>
                          <span className={`risk-badge ${a.risk_level === 'HIGH' ? 'risk-high' : 'risk-medium'}`}>
                            {a.risk_level}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}

        {/* === MAP PAGE === */}
        {activePage === 'map' && (
          <>
            <header style={{ marginBottom: '16px' }}>
              <h1 style={{ fontSize: '1.8rem', display: 'flex', alignItems: 'center', gap: '10px' }}>
                <Thermometer color="var(--accent-color)" /> Geographic Risk Visualization
              </h1>
              <p style={{ color: 'var(--text-secondary)' }}>Disease predictions mapped to outbreak locations with risk-colored markers</p>
            </header>
            <div className="glass-panel" style={{ height: '70vh', padding: 0, overflow: 'hidden', borderRadius: '16px' }}>
              <MapContainer center={[22.5, 82]} zoom={5} style={{ height: '100%', width: '100%' }}>
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                {geoPredictions.filter(p => p.lat && p.lng).map((p, i) => {
                  const color = p.risk_level === 'HIGH' ? '#ef4444' : p.risk_level === 'MEDIUM' ? '#f59e0b' : '#10b981';
                  const radius = Math.max(6, Math.min(25, Math.log1p(p.pred_cases) * 3));
                  return (
                    <CircleMarker key={i} center={[p.lat, p.lng]} radius={radius}
                      pathOptions={{ color, fillColor: color, fillOpacity: 0.6, weight: 2 }}
                    >
                      <Popup>
                        <div style={{ fontFamily: 'Inter, sans-serif' }}>
                          <strong>{p.state}</strong><br/>
                          Disease: {p.disease}<br/>
                          Predicted: {p.pred_cases} cases<br/>
                          Actual: {p.actual_cases} cases<br/>
                          Threshold: {p.threshold}<br/>
                          Risk: <strong style={{ color }}>{p.risk_level}</strong><br/>
                          Temp: {p.temp}K | Precip: {p.preci}
                        </div>
                      </Popup>
                    </CircleMarker>
                  );
                })}
              </MapContainer>
            </div>
          </>
        )}

        {/* === MODEL INTEL === */}
        {activePage === 'model' && modelInfo && (
          <>
            <header style={{ marginBottom: '16px' }}>
              <h1 style={{ fontSize: '1.8rem', display: 'flex', alignItems: 'center', gap: '10px' }}>
                <Brain color="var(--accent-color)" /> Model Intelligence Report
              </h1>
              <p style={{ color: 'var(--text-secondary)' }}>
                {xgbMetrics.model_type || 'XGBoost'} | {xgbMetrics.cv_strategy || '5-Fold CV'} | {xgbMetrics.features_used || 0} Features
              </p>
            </header>

            {/* Metrics Comparison: XGBoost vs ARIMA */}
            <div className="metrics-grid" style={{ gridTemplateColumns: 'repeat(5, 1fr)' }}>
              <div className="glass-panel metric-card">
                <span className="metric-title">XGBoost Accuracy</span>
                <div className="metric-value" style={{ fontSize: '2rem', color: 'var(--success-color)' }}>
                  {((xgbMetrics.accuracy_mean || 0) * 100).toFixed(1)}%
                </div>
                <div style={{ color: 'var(--text-secondary)', fontSize: '0.75rem' }}>Overall classification</div>
              </div>
              <div className="glass-panel metric-card">
                <span className="metric-title">Precision</span>
                <div className="metric-value" style={{ fontSize: '2rem', color: '#f97316' }}>
                  {((xgbMetrics.precision_mean || 0) * 100).toFixed(1)}%
                </div>
                <div style={{ color: 'var(--text-secondary)', fontSize: '0.75rem' }}>Alert accuracy</div>
              </div>
              <div className="glass-panel metric-card">
                <span className="metric-title">F1-Score</span>
                <div className="metric-value" style={{ fontSize: '2rem', color: '#3b82f6' }}>
                  {((xgbMetrics.f1_mean || 0) * 100).toFixed(1)}%
                </div>
                <div style={{ color: 'var(--text-secondary)', fontSize: '0.75rem' }}>Detection balance</div>
              </div>
              <div className="glass-panel metric-card">
                <span className="metric-title">XGBoost MAE</span>
                <div className="metric-value" style={{ fontSize: '2rem' }}>
                  {(xgbMetrics.mae_mean || 0).toFixed(3)}
                </div>
                <div style={{ color: 'var(--text-secondary)', fontSize: '0.75rem' }}>Log-scale error</div>
              </div>
              <div className="glass-panel metric-card">
                <span className="metric-title">ARIMA R2 (Baseline)</span>
                <div className="metric-value" style={{ fontSize: '2rem', color: 'var(--danger-color)' }}>
                  {(arimaMetrics.r2 || 0).toFixed(2)}
                </div>
                <div style={{ color: 'var(--text-secondary)', fontSize: '0.75rem' }}>{arimaMetrics.note || 'Baseline comparison'}</div>
              </div>
            </div>

            {/* SHAP + Feature Importance */}
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '24px', marginTop: '8px' }}>
              <div className="glass-panel" style={{ height: '420px' }}>
                <h3 className="section-title">SHAP Feature Importance (Interpretability)</h3>
                <ResponsiveContainer width="100%" height="85%">
                  <BarChart data={shapData} layout="vertical" margin={{ top: 5, right: 30, left: 100, bottom: 5 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                    <XAxis type="number" stroke="rgba(255,255,255,0.4)" />
                    <YAxis dataKey="name" type="category" stroke="rgba(255,255,255,0.4)" tick={{ fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: 'rgba(11,15,25,0.95)', borderColor: 'rgba(255,255,255,0.1)', borderRadius: '8px' }}
                      formatter={(v) => [`${v}%`, 'SHAP Impact']} />
                    <Bar dataKey="importance" radius={[0, 6, 6, 0]}>
                      {shapData.map((_, i) => <Cell key={i} fill={barColors[i % barColors.length]} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="glass-panel" style={{ height: '420px' }}>
                <h3 className="section-title">XGBoost Feature Importance (Built-in)</h3>
                <ResponsiveContainer width="100%" height="85%">
                  <BarChart data={featureData} layout="vertical" margin={{ top: 5, right: 30, left: 100, bottom: 5 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                    <XAxis type="number" stroke="rgba(255,255,255,0.4)" />
                    <YAxis dataKey="name" type="category" stroke="rgba(255,255,255,0.4)" tick={{ fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: 'rgba(11,15,25,0.95)', borderColor: 'rgba(255,255,255,0.1)', borderRadius: '8px' }}
                      formatter={(v) => [`${v}%`, 'Gain']} />
                    <Bar dataKey="importance" radius={[0, 6, 6, 0]}>
                      {featureData.map((_, i) => <Cell key={i} fill={barColors[(i + 5) % barColors.length]} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Model Comparison Table */}
            <div className="glass-panel" style={{ marginTop: '24px' }}>
              <h3 className="section-title">Model Comparison: XGBoost vs LSTM vs Prophet vs ARIMA</h3>
              <div style={{ overflowX: 'auto' }}>
                <table className="disease-table" style={{ width: '100%' }}>
                  <thead>
                    <tr>
                      <th>Model</th><th>Type</th><th>R²</th><th>MAE</th>
                      <th>F1</th><th>Precision</th><th>Recall</th><th>CV Strategy</th><th>Note</th>
                    </tr>
                  </thead>
                  <tbody>
                    {modelComparison.map((row, i) => (
                      <tr key={i} style={{ background: i === 0 ? 'rgba(59,130,246,0.1)' : 'transparent' }}>
                        <td style={{ fontWeight: 700, color: i === 0 ? '#60a5fa' : 'inherit' }}>{row.model}</td>
                        <td style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>{row.type}</td>
                        <td style={{ color: row.r2 > 0 ? '#10b981' : '#f97316', fontWeight: 600 }}>
                          {row.r2 !== null ? row.r2 : 'N/A'}
                        </td>
                        <td>{row.mae !== null ? row.mae : 'N/A'}</td>
                        <td style={{ color: '#3b82f6' }}>{row.f1 !== null ? (row.f1 * 100).toFixed(1) + '%' : '—'}</td>
                        <td>{row.precision !== null ? (row.precision * 100).toFixed(1) + '%' : '—'}</td>
                        <td style={{ color: '#f97316' }}>{row.recall !== null ? (row.recall * 100).toFixed(1) + '%' : '—'}</td>
                        <td style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>{row.cv}</td>
                        <td style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>{row.note}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Methodology */}
            <div className="glass-panel" style={{ marginTop: '24px' }}>
              <h3 className="section-title">Methodology</h3>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '16px' }}>
                <div className="method-block">
                  <h4>Climate Integration</h4>
                  <p>Temp, Precipitation, and LAI integrated as environmental predictors for each state-disease pair.</p>
                </div>
                <div className="method-block">
                  <h4>SHAP Interpretability</h4>
                  <p>TreeSHAP values explain <strong>why</strong> each prediction was made for policymaker transparency.</p>
                </div>
                <div className="method-block">
                  <h4>LSTM Deep Learning</h4>
                  <p>LSTM(64) → LSTM(32) → Dense architecture trained per-disease on monthly time series.</p>
                </div>
                <div className="method-block">
                  <h4>Prophet Seasonal</h4>
                  <p>Bayesian decomposition with multiplicative yearly seasonality for trend analysis.</p>
                </div>
                <div className="method-block">
                  <h4>Threshold Alerts</h4>
                  <p>Outbreak alerts trigger when classifier predicts positive (trained with class-balanced weights).</p>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

export default App;
