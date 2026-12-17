export default function LoadingState({ message = 'Loading...' }) {
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 10,
        padding: '36px 20px',
        color: 'var(--text-muted)',
      }}
    >
      <span className="spinner" aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}
