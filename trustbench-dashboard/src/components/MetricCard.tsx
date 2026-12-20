import type { ReactNode } from 'react';

interface MetricCardProps {
  label: string;
  value: string;
  subtitle?: string;
  tone?: 'default' | 'good' | 'warn' | 'bad';
  tooltip?: string;
  icon?: ReactNode;
  emphasis?: boolean;
}

export function MetricCard({
  label,
  value,
  subtitle,
  tone = 'default',
  tooltip,
  icon,
  emphasis = false,
}: MetricCardProps) {
  return (
    <div
      className={`metric-card tone-${tone} ${emphasis ? 'is-emphasis' : ''}`}
      title={tooltip}
    >
      <div className="metric-top">
        <span className="metric-label">{label}</span>
        {icon && <span className="metric-icon">{icon}</span>}
      </div>
      <div className="metric-value">{value}</div>
      {subtitle && <div className="metric-sub">{subtitle}</div>}
    </div>
  );
}
