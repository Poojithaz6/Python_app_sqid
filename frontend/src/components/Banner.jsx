import { AlertCircle, CheckCircle2, Info, AlertTriangle } from 'lucide-react';

const ICONS = {
  info: Info,
  success: CheckCircle2,
  warning: AlertTriangle,
  error: AlertCircle,
};

export default function Banner({ variant = 'info', children, onClose }) {
  if (!children) return null;
  const Icon = ICONS[variant] || Info;
  return (
    <div className={`banner banner-${variant}`} role="alert">
      <Icon size={18} style={{ flexShrink: 0, marginTop: 1 }} />
      <div style={{ flex: 1 }}>{children}</div>
      {onClose && (
        <button
          type="button"
          className="btn-ghost btn-sm"
          onClick={onClose}
          aria-label="Dismiss"
          style={{ padding: '2px 6px', border: 'none', background: 'transparent' }}
        >
          ×
        </button>
      )}
    </div>
  );
}
