import React, { useState } from 'react';
import { Upload, Users, AlertTriangle } from 'lucide-react';
import { apiClient } from '../api/client';

export default function UploadRecipients({ campaignState, onComplete }) {
  const [file, setFile] = useState(null);
  const [senderFile, setSenderFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [senderResult, setSenderResult] = useState(null);
  const [error, setError] = useState(null);
  const [step, setStep] = useState('recipients'); // 'recipients' or 'senders'

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0]);
    }
  };

  const handleUpload = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);
    setResult(null);
    
    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('campaign_id', campaignState.campaign_id);
      
      const res = await apiClient.post('/upload/recipients', formData, true);
      setResult(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSenderUpload = async () => {
    if (!senderFile) return;
    setLoading(true);
    setError(null);
    
    try {
      const formData = new FormData();
      formData.append('file', senderFile);
      
      const res = await apiClient.post('/upload/senders', formData, true);
      setSenderResult(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  if (campaignState?.approved_count < 5) {
    return (
      <div className="card" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', padding: '4rem 2rem', textAlign: 'center' }}>
        <AlertTriangle size={48} color="var(--warning)" style={{ marginBottom: '1rem' }} />
        <h2 style={{ fontSize: '1.25rem', fontWeight: 600, marginBottom: '0.5rem' }}>Upload Locked</h2>
        <p style={{ color: 'var(--text-muted)' }}>
          You must approve 5 email bodies before uploading recipients.<br/>
          Currently approved: {campaignState?.approved_count || 0} / 5
        </p>
      </div>
    );
  }

  const renderRecipientsStep = () => (
    <div className="card">
      <h2 style={{ fontSize: '1.25rem', fontWeight: 600, marginBottom: '0.5rem' }}>Step 3: Upload Recipients</h2>
      <p style={{ color: 'var(--text-muted)', marginBottom: '1.5rem' }}>
        Upload your audience list. We support CSV, XLSX, and TXT files. Duplicate and invalid emails will be automatically skipped.
      </p>

      <div className="grid-2">
        <div 
          className="dropzone"
          style={{ padding: '2rem' }}
        >
          <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '1rem', color: 'var(--primary)' }}>
            <Upload size={32} />
          </div>
          <h3 style={{ fontSize: '1rem', fontWeight: 500, marginBottom: '1rem' }}>
            Select Recipient File
          </h3>
          <input 
            type="file" 
            id="recipients-upload" 
            style={{ display: 'none' }} 
            accept=".csv,.xlsx,.txt"
            onChange={handleFileChange}
          />
          <label htmlFor="recipients-upload" className="btn btn-secondary" style={{ display: 'inline-block', width: '100%' }}>
            Browse Files
          </label>
          
          {file && (
            <div style={{ marginTop: '1rem', fontSize: '0.875rem', fontWeight: 500 }}>
              Selected: {file.name}
            </div>
          )}
        </div>

        <div style={{ background: 'var(--bg-color)', padding: '2rem', borderRadius: '0.5rem', display: 'flex', flexDirection: 'column', justifyContent: 'center' }}>
          {result ? (
            <div>
              <h3 style={{ color: 'var(--success)', fontWeight: 600, marginBottom: '1rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                <CheckCircle size={20} /> Upload Complete
              </h3>
              <div className="grid-2" style={{ gap: '0.5rem' }}>
                <div className="stat-box" style={{ padding: '1rem' }}>
                  <div className="stat-value" style={{ fontSize: '1.5rem' }}>{result.total_valid}</div>
                  <div className="stat-label">Valid Uploaded</div>
                </div>
                <div className="stat-box" style={{ padding: '1rem' }}>
                  <div className="stat-value" style={{ fontSize: '1.5rem', color: 'var(--warning)' }}>{result.duplicates_skipped}</div>
                  <div className="stat-label">Duplicates Skipped</div>
                </div>
                <div className="stat-box" style={{ padding: '1rem' }}>
                  <div className="stat-value" style={{ fontSize: '1.5rem', color: 'var(--danger)' }}>{result.invalid_skipped}</div>
                  <div className="stat-label">Invalid Skipped</div>
                </div>
              </div>
              <button 
                className="btn btn-success" 
                style={{ width: '100%', marginTop: '1.5rem' }}
                onClick={() => { setStep('senders'); setError(null); }}
              >
                Continue to Senders
              </button>
            </div>
          ) : (
            <div style={{ textAlign: 'center' }}>
              <Users size={48} color="var(--text-muted)" style={{ opacity: 0.2, marginBottom: '1rem', margin: '0 auto' }} />
              <p style={{ color: 'var(--text-muted)' }}>Required headers: <br/><code>email</code></p>
              <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', marginTop: '0.5rem' }}>Optional headers: <br/><code>first_name, company, usecase, owner</code></p>
              <p style={{ color: 'var(--text-muted)', fontSize: '0.75rem', marginTop: '0.75rem', fontStyle: 'italic' }}>Example:<br/><code>email,first_name,company,usecase,owner</code><br/><code>jane@acme.com,Jane,Acme,Cloud,John</code></p>
            </div>
          )}
        </div>
      </div>

      {error && (
        <div style={{ marginTop: '1rem', padding: '1rem', background: '#fef2f2', color: 'var(--danger)', borderRadius: '0.5rem' }}>
          {error}
        </div>
      )}

      {!result && (
        <div style={{ marginTop: '2rem', display: 'flex', justifyContent: 'flex-end' }}>
          <button 
            className="btn" 
            disabled={!file || loading}
            onClick={handleUpload}
          >
            {loading ? 'Uploading...' : 'Upload Recipients'}
          </button>
        </div>
      )}
    </div>
  );

  const renderSendersStep = () => (
    <div className="card">
      <h2 style={{ fontSize: '1.25rem', fontWeight: 600, marginBottom: '0.5rem' }}>Step 3b: Upload Senders (Optional)</h2>
      <p style={{ color: 'var(--text-muted)', marginBottom: '1.5rem' }}>
        Optionally upload a CSV of new senders. We will authenticate them and add them to the rotation. If you already have senders, you can skip this step.
      </p>

      <div className="grid-2">
        <div className="dropzone" style={{ padding: '2rem' }}>
          <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '1rem', color: 'var(--primary)' }}>
            <Upload size={32} />
          </div>
          <h3 style={{ fontSize: '1rem', fontWeight: 500, marginBottom: '1rem' }}>Select Senders File</h3>
          <input 
            type="file" 
            id="senders-upload" 
            style={{ display: 'none' }} 
            accept=".csv,.txt"
            onChange={(e) => { if(e.target.files && e.target.files[0]) setSenderFile(e.target.files[0]); }}
          />
          <label htmlFor="senders-upload" className="btn btn-secondary" style={{ display: 'inline-block', width: '100%' }}>
            Browse Files
          </label>
          
          {senderFile && (
            <div style={{ marginTop: '1rem', fontSize: '0.875rem', fontWeight: 500 }}>
              Selected: {senderFile.name}
            </div>
          )}
        </div>

        <div style={{ background: 'var(--bg-color)', padding: '2rem', borderRadius: '0.5rem', display: 'flex', flexDirection: 'column', justifyContent: 'center' }}>
          {senderResult ? (
            <div style={{ textAlign: 'center' }}>
              <h3 style={{ color: 'var(--success)', fontWeight: 600, marginBottom: '1rem', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.5rem' }}>
                <CheckCircle size={20} /> Authentication Complete
              </h3>
              <p style={{ fontSize: '1.25rem' }}>{senderResult.senders_added} Senders Authenticated and Added.</p>
              <button className="btn btn-success" style={{ width: '100%', marginTop: '1.5rem' }} onClick={onComplete}>
                Continue to Start Engine
              </button>
            </div>
          ) : (
            <div style={{ textAlign: 'center' }}>
              <Users size={48} color="var(--text-muted)" style={{ opacity: 0.2, marginBottom: '1rem', margin: '0 auto' }} />
              <p style={{ color: 'var(--text-muted)' }}>Required headers: <br/><code>email, password, provider</code></p>
              <p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', marginTop: '0.5rem' }}>Optional headers: <br/><code>max_daily_limit, name, sender</code></p>
            </div>
          )}
        </div>
      </div>

      {error && (
        <div style={{ marginTop: '1rem', padding: '1rem', background: '#fef2f2', color: 'var(--danger)', borderRadius: '0.5rem' }}>
          {error}
        </div>
      )}

      {!senderResult && (
        <div style={{ marginTop: '2rem', display: 'flex', justifyContent: 'space-between' }}>
          <button className="btn btn-secondary" onClick={onComplete}>Skip & Continue</button>
          <button className="btn" disabled={!senderFile || loading} onClick={handleSenderUpload}>
            {loading ? 'Authenticating...' : 'Upload & Authenticate Senders'}
          </button>
        </div>
      )}
    </div>
  );

  if (step === 'senders') return renderSendersStep();
  return renderRecipientsStep();
}

// CheckCircle missing import fix inside UploadRecipients
import { CheckCircle } from 'lucide-react';
