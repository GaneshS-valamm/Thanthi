import React, { useState } from 'react';
import { Upload, FileText, CheckCircle, AlertCircle } from 'lucide-react';
import { apiClient } from '../api/client';

export default function UploadDocx({ onComplete }) {
  const [file, setFile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState(null);

  const handleDrop = (e) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      setFile(e.dataTransfer.files[0]);
    }
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      setFile(e.target.files[0]);
    }
  };

  const handleUpload = async () => {
    if (!file) return;
    setLoading(true);
    setError(null);
    setStatus('Resetting campaign data...');
    
    try {
      const formData = new FormData();
      formData.append('file', file);
      
      // Artificial progress updates for UI
      setTimeout(() => setStatus('Uploading file...'), 1000);
      setTimeout(() => setStatus('AI Processing (this takes 20-30s)...'), 2000);
      
      const res = await apiClient.post('/upload/content', formData, true);
      
      setStatus(`Done ✓ ${res.total_components} variations generated.`);
      setTimeout(() => onComplete(), 1500);
    } catch (err) {
      setError(err.message);
      setStatus('');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="card">
      <h2 style={{ fontSize: '1.25rem', fontWeight: 600, marginBottom: '0.5rem' }}>Step 1: Upload Email Draft</h2>
      <p style={{ color: 'var(--text-muted)', marginBottom: '1.5rem' }}>
        Upload your .docx or .txt file. The system will automatically reset any previous campaign and use AI to generate exactly 70 professional variations.
      </p>

      <div 
        className="dropzone"
        onDragOver={(e) => e.preventDefault()}
        onDrop={handleDrop}
      >
        <div style={{ display: 'flex', justifyContent: 'center', marginBottom: '1rem', color: 'var(--primary)' }}>
          <Upload size={48} />
        </div>
        <h3 style={{ fontSize: '1.125rem', fontWeight: 500, marginBottom: '0.5rem' }}>
          Drag & drop your document here
        </h3>
        <p style={{ color: 'var(--text-muted)', marginBottom: '1.5rem', fontSize: '0.875rem' }}>
          Supports .docx and .txt files
        </p>
        
        <input 
          type="file" 
          id="file-upload" 
          style={{ display: 'none' }} 
          accept=".docx,.txt"
          onChange={handleFileChange}
        />
        <label htmlFor="file-upload" className="btn btn-secondary" style={{ display: 'inline-block' }}>
          Browse Files
        </label>

        {file && (
          <div style={{ marginTop: '1.5rem', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.5rem' }}>
            <FileText size={20} color="var(--primary)" />
            <span style={{ fontWeight: 500 }}>{file.name}</span>
          </div>
        )}
      </div>

      {error && (
        <div style={{ marginTop: '1rem', padding: '1rem', background: '#fef2f2', color: 'var(--danger)', borderRadius: '0.5rem', display: 'flex', gap: '0.5rem' }}>
          <AlertCircle size={20} />
          <span>{error}</span>
        </div>
      )}

      <div style={{ marginTop: '2rem', display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: '1rem' }}>
        {status && (
          <div style={{ display: 'flex', alignItems: 'center', color: 'var(--text-muted)' }}>
            {loading ? <span className="loader"></span> : <CheckCircle size={20} color="var(--success)" style={{ marginRight: '8px' }} />}
            {status}
          </div>
        )}
        <button 
          className="btn" 
          disabled={!file || loading}
          onClick={handleUpload}
          style={{ padding: '0.75rem 2rem' }}
        >
          Generate Variations
        </button>
      </div>
    </div>
  );
}
