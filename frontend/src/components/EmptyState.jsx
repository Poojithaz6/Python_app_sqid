export default function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="empty-state">
      {Icon && (
        <div style={{ marginBottom: 10, color: 'var(--primary)' }}>
          <Icon size={32} />
        </div>
      )}
      <h3>{title}</h3>
      {description && <p style={{ margin: '0 0 16px' }}>{description}</p>}
      {action}
    </div>
  );
}
