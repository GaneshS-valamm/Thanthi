import React, { useState } from 'react';
import { Zap, Check, AlertCircle } from 'lucide-react';
import { apiClient } from '../api/client';

export default function StartEngine({ campaignState, onComplete }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const gates = [
    { id: 'docx', label: 'DOCX Document Uploaded', passed: campaignState?.docx_uploaded },
    { id: 'ai', label: 'AI Processing Completed', passed: campaignState?.ai_processing_done },
    { id: 'approve', label: '5 Email Bodies Approved', passed: campaignState?.approved_count >= 5 },
    { id: 'recipients', label: 'Recipients Uploaded & Validated', passed: campaignState?.recipients_uploaded },
  ];

  const allPassed = gates.every(g => g.passed);

  const handleStart = async () => {
    if (!allPassed) return;
    setLoading(true);
    setError(null);
    try {
      await apiClient.post('/engine/start');
      onComplete(); // Move to Live Dashboard
    } catch (err) {
      setError(err.message);
      setLoading(false);
    }
  };

  return (
    <div className="card">
      <div style={{ display: 'flex', alignItems: 'center', gap: '1rem', marginBottom: '2rem' }}>
        <div style={{ background: '#fef3c7', padding: '1rem', borderRadius: '50%', color: '#d97706' }}>
          <Zap size={32} />
        </div>
        <div>
          <h2 style={{ fontSize: '1.5rem', fontWeight: 600 }}>Step 4: Start Engine</h2>
          <p style={{ color: 'var(--text-muted)' }}>Review campaign prerequisites before unlocking the sender.</p>
        </div>
      </div>

      <div style={{ background: 'var(--bg-color)', padding: '1.5rem', borderRadius: '0.5rem', marginBottom: '2rem' }}>
        <h3 style={{ fontSize: '1rem', fontWeight: 600, marginBottom: '1rem', textTransform: 'uppercase', letterSpacing: '0.05em', color: 'var(--text-muted)' }}>
          Pre-flight Checklist
        </h3>
        
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
          {gates.map(gate => (
            <div key={gate.id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '1rem', background: 'white', borderRadius: '0.5rem', border: `1px solid ${gate.passed ? 'var(--success)' : 'var(--border)'}` }}>
              <span style={{ fontWeight: 500, color: gate.passed ? 'var(--text-main)' : 'var(--text-muted)' }}>{gate.label}</span>
              {gate.passed ? (
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: 'var(--success)', fontWeight: 500 }}>
                  <Check size={20} /> Passed
                </div>
              ) : (
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', color: 'var(--danger)', fontWeight: 500 }}>
                  <AlertCircle size={20} /> Missing
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {error && (
        <div style={{ marginBottom: '1.5rem', padding: '1rem', background: '#fef2f2', color: 'var(--danger)', borderRadius: '0.5rem' }}>
          {error}
        </div>
      )}

      <button 
        className="btn" 
        style={{ width: '100%', padding: '1.5rem', fontSize: '1.25rem', display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '1rem', background: allPassed ? 'var(--primary)' : 'var(--border)', color: allPassed ? 'white' : 'var(--text-muted)' }}
        disabled={!allPassed || loading}
        onClick={handleStart}
      >
        <Zap size={24} />
        {loading ? 'INITIALIZING ENGINE...' : 'START CAMPAIGN'}
      </button>
      
      {!allPassed && (
        <p style={{ textAlign: 'center', color: 'var(--danger)', marginTop: '1rem', fontWeight: 500 }}>
          All prerequisites must be met before starting the campaign.
        </p>
      )}
    </div>
  );
}
