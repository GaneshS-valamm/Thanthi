import React, { useState, useEffect, useRef } from 'react';
import { Activity, Send, XCircle, Clock, CheckCircle } from 'lucide-react';
import { apiClient } from '../api/client';

export default function LiveDashboard({ campaignState }) {
  const [stats, setStats] = useState({ pending: 0, processing: 0, sent: 0, failed: 0, total: 0 });
  const [senders, setSenders] = useState([]);
  const [logs, setLogs] = useState([]);
  const [completed, setCompleted] = useState(campaignState?.engine_completed || false);
  const logEndRef = useRef(null);
  
  const fetchInitial = async () => {
    try {
      const s = await apiClient.get('/stats');
      setStats(s);
      setCompleted(s.engine_completed);
      
      const sdrs = await apiClient.get('/senders');
      setSenders(sdrs.senders);
      
      const l = await apiClient.get('/logs?limit=50');
      setLogs(l.logs.reverse()); // oldest first for terminal view
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    fetchInitial();

    // Setup SSE
    const eventSource = new EventSource('/api/events');
    
    eventSource.onmessage = (e) => {
      // Unhandled generic messages
    };

    eventSource.addEventListener('campaign_completed', (e) => {
      const data = JSON.parse(e.data);
      setCompleted(true);
      setStats(prev => ({ ...prev, ...data }));
    });

    // We can poll stats every 3s to keep it simple, or rely strictly on SSE if implemented.
    // The backend writes to DB on send. I'll poll stats and senders every 3s to ensure perfect sync.
    const interval = setInterval(() => {
      if (!completed) {
        fetchInitial();
      }
    }, 3000);

    return () => {
      eventSource.close();
      clearInterval(interval);
    };
  }, [completed]);

  useEffect(() => {
    if (logEndRef.current) {
      logEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [logs]);

  if (completed) {
    return (
      <div className="card" style={{ textAlign: 'center', padding: '4rem 2rem' }}>
        <CheckCircle size={64} color="var(--success)" style={{ margin: '0 auto 1.5rem' }} />
        <h2 style={{ fontSize: '2rem', fontWeight: 700, marginBottom: '1rem', color: 'var(--text-main)' }}>Campaign Completed Successfully</h2>
        <p style={{ color: 'var(--text-muted)', fontSize: '1.25rem', marginBottom: '3rem' }}>
          All recipients have been processed.
        </p>
        
        <div className="grid-3" style={{ maxWidth: '800px', margin: '0 auto' }}>
          <div className="stat-box">
            <div className="stat-value">{stats.total}</div>
            <div className="stat-label">Total Recipients</div>
          </div>
          <div className="stat-box">
            <div className="stat-value" style={{ color: 'var(--success)' }}>{stats.sent}</div>
            <div className="stat-label">Total Sent</div>
          </div>
          <div className="stat-box">
            <div className="stat-value" style={{ color: 'var(--danger)' }}>{stats.failed}</div>
            <div className="stat-label">Total Failed</div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
        <h2 style={{ fontSize: '1.5rem', fontWeight: 600, display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Activity size={24} color="var(--primary)" /> Live Sending Dashboard
        </h2>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', background: '#e0e7ff', color: 'var(--primary)', padding: '0.5rem 1rem', borderRadius: '2rem', fontWeight: 500 }}>
          <span className="loader" style={{ width: '12px', height: '12px', borderWidth: '2px' }}></span>
          Engine Running
        </div>
      </div>

      <div className="grid-4" style={{ marginBottom: '1.5rem' }}>
        <div className="stat-box">
          <div className="stat-value">{stats.total}</div>
          <div className="stat-label">Total</div>
        </div>
        <div className="stat-box">
          <div className="stat-value" style={{ color: 'var(--success)' }}>{stats.sent}</div>
          <div className="stat-label">Sent</div>
        </div>
        <div className="stat-box">
          <div className="stat-value" style={{ color: 'var(--warning)' }}>{stats.pending + stats.processing}</div>
          <div className="stat-label">Pending</div>
        </div>
        <div className="stat-box">
          <div className="stat-value" style={{ color: 'var(--danger)' }}>{stats.failed}</div>
          <div className="stat-label">Failed</div>
        </div>
      </div>

      <div className="grid-2" style={{ gap: '1.5rem' }}>
        {/* Senders Column */}
        <div>
          <h3 style={{ fontSize: '1.125rem', fontWeight: 600, marginBottom: '1rem' }}>Sender Utilization</h3>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            {senders.map(s => (
              <div key={s.id} className="card" style={{ marginBottom: 0, padding: '1rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '0.5rem' }}>
                  <span style={{ fontWeight: 500 }}>{s.email}</span>
                  <span style={{ color: s.health_status ? 'var(--success)' : 'var(--danger)', fontSize: '0.875rem', fontWeight: 500 }}>
                    {s.health_status ? '● Active' : '● Error'}
                  </span>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.875rem', color: 'var(--text-muted)', marginBottom: '0.5rem' }}>
                  <span>Sent Today: <strong>{s.daily_sent_count}</strong></span>
                  <span>Remaining: <strong>{s.remaining}</strong></span>
                </div>
                <div style={{ height: '6px', background: 'var(--bg-color)', borderRadius: '3px', overflow: 'hidden' }}>
                  <div style={{ height: '100%', background: 'var(--primary)', width: `${Math.min(100, (s.daily_sent_count / s.max_daily_limit) * 100)}%` }}></div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Logs Column */}
        <div>
          <h3 style={{ fontSize: '1.125rem', fontWeight: 600, marginBottom: '1rem' }}>Live Feed</h3>
          <div className="log-container">
            {logs.length === 0 && <div style={{ color: 'var(--text-muted)' }}>Waiting for engine to process leads...</div>}
            {logs.map(log => (
              <div key={log.id} className={`log-entry ${log.status === 'failed' ? 'failed' : ''}`} style={{ marginBottom: '0.5rem' }}>
                <span style={{ opacity: 0.5 }}>[{new Date(log.created_at).toLocaleTimeString()}]</span>{' '}
                {log.status === 'sent' ? '✓' : '✗'}{' '}
                {log.recipient_email} {' '}
                <span style={{ opacity: 0.7 }}>via {log.sender_email.split('@')[0]}</span>
                {log.status === 'failed' && <div style={{ paddingLeft: '1.5rem', opacity: 0.8 }}>Error: {log.error_message}</div>}
              </div>
            ))}
            <div ref={logEndRef} />
          </div>
        </div>
      </div>
    </div>
  );
}
