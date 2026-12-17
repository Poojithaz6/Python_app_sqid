export function RoleBadge({ role }) {
  const map = {
    Admin: 'badge-info',
    Coordinator: 'badge-success',
    Member: 'badge-neutral',
    Viewer: 'badge-warning',
  };
  return <span className={`badge ${map[role] || 'badge-neutral'}`}>{role}</span>;
}

export function StatusBadge({ status }) {
  const normalized = (status || '').toLowerCase();
  if (normalized === 'active') {
    return <span className="badge badge-success">Active</span>;
  }
  if (normalized === 'disabled' || normalized.includes('revoked') || normalized.includes('expired')) {
    return <span className="badge badge-danger">{status}</span>;
  }
  if (normalized.includes('invite') || normalized.includes('pending')) {
    return <span className="badge badge-warning">{status}</span>;
  }
  return <span className="badge badge-neutral">{status}</span>;
}
