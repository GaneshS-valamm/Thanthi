import React from 'react';
import { UploadCloud, CheckSquare, Users, Zap, LayoutDashboard } from 'lucide-react';

const steps = [
  { id: 1, label: 'Upload DOCX', icon: UploadCloud },
  { id: 2, label: 'Approve Bodies', icon: CheckSquare },
  { id: 3, label: 'Upload Recipients', icon: Users },
  { id: 4, label: 'Start Engine', icon: Zap },
  { id: 5, label: 'Live Dashboard', icon: LayoutDashboard }
];

export default function StepIndicator({ currentStep }) {
  return (
    <div style={{ marginBottom: '3rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', position: 'relative' }}>
        <div style={{
          position: 'absolute', top: '20px', left: '0', right: '0', height: '4px',
          background: 'var(--border)', zIndex: 1, borderRadius: '2px'
        }}>
          <div style={{
            height: '100%', background: 'var(--primary)',
            width: `${((currentStep - 1) / 4) * 100}%`,
            transition: 'width 0.3s ease'
          }}></div>
        </div>
        
        {steps.map(step => {
          const isActive = step.id === currentStep;
          const isCompleted = step.id < currentStep;
          const Icon = step.icon;
          
          return (
            <div key={step.id} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', zIndex: 2, width: '100px' }}>
              <div style={{
                width: '44px', height: '44px', borderRadius: '50%',
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                backgroundColor: isActive || isCompleted ? 'var(--primary)' : 'white',
                border: `4px solid ${isActive || isCompleted ? 'white' : 'var(--border)'}`,
                boxShadow: isActive ? '0 0 0 4px var(--primary)' : 'none',
                color: isActive || isCompleted ? 'white' : 'var(--text-muted)',
                transition: 'all 0.3s ease'
              }}>
                <Icon size={20} />
              </div>
              <span style={{
                marginTop: '12px', fontSize: '13px', fontWeight: isActive ? 600 : 500,
                color: isActive ? 'var(--primary)' : 'var(--text-muted)',
                textAlign: 'center'
              }}>
                {step.label}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
