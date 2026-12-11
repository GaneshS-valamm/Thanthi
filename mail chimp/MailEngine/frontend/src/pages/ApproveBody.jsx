import React, { useState, useEffect } from 'react';
import { Check, X, RefreshCw } from 'lucide-react';
import { apiClient } from '../api/client';

export default function ApproveBody({ campaignState, onComplete }) {
  const [bodies, setBodies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [approvedCount, setApprovedCount] = useState(campaignState?.approved_count || 0);
  const [regenerating, setRegenerating] = useState(null); // body id being replaced

  const fetchBodies = async () => {
    try {
      const data = await apiClient.get('/bodies');
      // Only show non-rejected bodies
      setBodies(data.bodies.filter(b => b.status !== 'rejected'));
      setApprovedCount(data.approved_count);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchBodies();
  }, []);

  const handleApprove = async (id) => {
    try {
      const res = await apiClient.post(`/bodies/${id}/approve`);
      setApprovedCount(res.approved_count);
      setBodies(prev => prev.map(b => b.id === id ? { ...b, status: 'approved' } : b));
      if (res.can_upload_recipients) {
        setTimeout(() => onComplete(), 800);
      }
    } catch (err) {
      alert(err.message);
    }
  };

  const handleReject = async (id) => {
    setRegenerating(id);
    try {
      const res = await apiClient.post(`/bodies/${id}/reject`);
      setApprovedCount(res.approved_count);

      // Remove rejected body and inject fresh replacement at same position
      setBodies(prev => {
        const idx = prev.findIndex(b => b.id === id);
        const updated = prev.filter(b => b.id !== id);
        if (res.new_body) {
          updated.splice(idx, 0, res.new_body); // insert replacement at same slot
        }
        return updated;
      });
    } catch (err) {
      alert(err.message);
    } finally {
      setRegenerating(null);
    }
  };

  if (loading) return <div className="card" style={{ textAlign: 'center', padding: '3rem' }}>Loading email previews...</div>;

  const pending  = bodies.filter(b => b.status === 'pending');
  const approved = bodies.filter(b => b.status === 'approved');

  return (
    <div>
      {/* Header */}
      <div className="card" style={{
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        background: 'linear-gradient(135deg, #4f46e5, #7c3aed)', color: 'white',
        marginBottom: '1.5rem',
      }}>
        <div>
          <h2 style={{ fontSize: '1.25rem', fontWeight: 700, marginBottom: '0.25rem' }}>
            Step 2: Approve Email Bodies
          </h2>
          <p style={{ opacity: 0.85, fontSize: '0.9rem' }}>
            Approve 5 variations to unlock recipient upload. Rejecting auto-generates a fresh one.
          </p>
        </div>
        <div style={{ textAlign: 'right', minWidth: '80px' }}>
          <div style={{ fontSize: '2.8rem', fontWeight: 800, lineHeight: 1 }}>{approvedCount} / 5</div>
          <div style={{ fontSize: '0.75rem', opacity: 0.85, textTransform: 'uppercase', letterSpacing: '0.08em' }}>Approved</div>
        </div>
      </div>

      {/* Progress bar */}
      <div style={{ height: '6px', background: 'var(--bg-color)', borderRadius: '3px', marginBottom: '2rem', overflow: 'hidden' }}>
        <div style={{
          height: '100%',
          width: `${(approvedCount / 5) * 100}%`,
          background: 'linear-gradient(90deg, #4f46e5, #7c3aed)',
          borderRadius: '3px',
          transition: 'width 0.4s ease',
        }} />
      </div>

      {/* Body cards — only body_text, no subject shown */}
      <div className="grid-2">
        {bodies.map(body => {
          const isApproved    = body.status === 'approved';
          const isRegenerating = regenerating === body.id;

          return (
            <div
              key={body.id}
              className="card"
              style={{
                marginBottom: 0,
                position: 'relative',
                border: isApproved ? '2px solid var(--success)' : '2px solid transparent',
                opacity: isRegenerating ? 0.5 : 1,
                transition: 'opacity 0.2s ease',
              }}
            >
              {/* Approved badge */}
              {isApproved && (
                <div style={{
                  position: 'absolute', top: '-10px', right: '-10px',
                  background: 'var(--success)', color: 'white',
                  borderRadius: '50%', padding: '4px',
                }}>
                  <Check size={18} />
                </div>
              )}

              {/* Body text only — no subject shown */}
              <div style={{
                whiteSpace: 'pre-wrap',
                fontSize: '0.875rem',
                color: 'var(--text-main)',
                background: 'var(--bg-color)',
                padding: '1rem',
                borderRadius: '0.5rem',
                minHeight: '180px',
                maxHeight: '280px',
                overflowY: 'auto',
                marginBottom: '1rem',
                lineHeight: 1.65,
              }}>
                {body.body_text}
              </div>

              {/* Actions */}
              <div style={{ display: 'flex', gap: '0.5rem' }}>
                <button
                  className="btn btn-success"
                  style={{ flex: 1, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '0.5rem' }}
                  disabled={isApproved || approvedCount >= 5 || isRegenerating}
                  onClick={() => handleApprove(body.id)}
                >
                  <Check size={15} /> Approve
                </button>
                <button
                  className="btn btn-danger"
                  style={{ flex: 1, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: '0.5rem' }}
                  disabled={isApproved || isRegenerating}
                  onClick={() => handleReject(body.id)}
                >
                  {isRegenerating ? <RefreshCw size={15} style={{ animation: 'spin 0.8s linear infinite' }} /> : <X size={15} />}
                  {isRegenerating ? 'Generating...' : 'Reject'}
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Approved section summary */}
      {approved.length > 0 && (
        <div className="card" style={{ marginTop: '1.5rem', background: 'var(--bg-color)' }}>
          <p style={{ fontWeight: 600, color: 'var(--success)', marginBottom: '0.5rem' }}>
            <Check size={16} style={{ display: 'inline', marginRight: '0.4rem' }} />
            {approved.length} approved so far
          </p>
          {approvedCount >= 5 && (
            <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem' }}>
              All 5 approved! Proceeding to Upload Recipients...
            </p>
          )}
        </div>
      )}
    </div>
  );
}
