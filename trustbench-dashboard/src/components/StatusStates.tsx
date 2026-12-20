function SpinnerIcon() {
  return <div className="spinner" aria-hidden="true" />;
}

function AlertIcon() {
  return (
    <span className="state-icon" aria-hidden="true">
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M12 8v5" />
        <path d="M12 16.5h.01" />
        <path d="M10.3 4.2L2.9 17a2 2 0 001.7 3h14.8a2 2 0 001.7-3L13.7 4.2a2 2 0 00-3.4 0z" />
      </svg>
    </span>
  );
}

function InboxIcon() {
  return (
    <span className="state-icon" aria-hidden="true">
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M4 13l2.2-7.2A2 2 0 018.1 4.4h7.8a2 2 0 011.9 1.4L20 13" />
        <path d="M4 13v4.5A1.5 1.5 0 005.5 19h13a1.5 1.5 0 001.5-1.5V13" />
        <path d="M4 13h4l1.5 2h5L16 13h4" />
      </svg>
    </span>
  );
}

export function LoadingState({ message = 'Loading...' }: { message?: string }) {
  return (
    <div className="state-box" role="status" aria-live="polite">
      <SpinnerIcon />
      <div className="state-copy">
        <strong>{message}</strong>
      </div>
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="state-box state-error" role="alert">
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: '14px' }}>
        <AlertIcon />
        <div className="state-copy">
          <strong>Unable to load data</strong>
          <p>{message}</p>
        </div>
      </div>
      {onRetry && (
        <button type="button" className="btn btn-secondary" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  actionLabel,
  onAction,
}: {
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <div className="state-box state-empty">
      <InboxIcon />
      <div className="state-copy">
        <h3>{title}</h3>
        <p>{description}</p>
      </div>
      {actionLabel && onAction && (
        <button type="button" className="btn btn-primary" onClick={onAction}>
          {actionLabel}
        </button>
      )}
    </div>
  );
}
