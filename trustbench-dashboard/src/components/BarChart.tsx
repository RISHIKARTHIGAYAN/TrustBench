export interface BarDatum {
  label: string;
  value: number;
  displayValue?: string;
  meta?: string;
  isBaseline?: boolean;
  tone?: 'primary' | 'secondary' | 'warn' | 'bad' | 'good';
}

interface BarChartProps {
  title: string;
  subtitle?: string;
  meta?: string;
  data: BarDatum[];
  maxValue?: number;
}

export function BarChart({ title, subtitle, meta, data, maxValue }: BarChartProps) {
  const computedMax =
    maxValue ?? Math.max(0.0001, ...data.map((d) => (Number.isFinite(d.value) ? d.value : 0)));
  const hasHeader = Boolean(title || subtitle || meta);

  return (
    <div className="panel chart-panel">
      {hasHeader && (
        <div className="panel-header">
          <div>
            {title && <h3 className="panel-title">{title}</h3>}
            {subtitle && <p className="panel-subtitle">{subtitle}</p>}
          </div>
          {meta && <span className="panel-meta">{meta}</span>}
        </div>
      )}
      {data.length === 0 ? (
        <div className="empty-inline">No data available</div>
      ) : (
        <div className="bar-list">
          {data.map((item) => {
            const value = Number.isFinite(item.value) ? item.value : 0;
            const pct = Math.min(100, Math.max(0, (value / computedMax) * 100));
            const toneClass = item.isBaseline ? 'bar-baseline' : `bar-${item.tone ?? 'primary'}`;
            const valueLabel = item.displayValue ?? item.value.toFixed(3);
            return (
              <div className="bar-row" key={item.label}>
                <div className="bar-label">
                  <span className="bar-label-text" title={item.label}>
                    {item.label}
                    {item.isBaseline && <span className="badge badge-baseline">Baseline</span>}
                  </span>
                  {item.meta && <span className="bar-meta">{item.meta}</span>}
                </div>
                <div
                  className="bar-track"
                  role="meter"
                  aria-valuemin={0}
                  aria-valuemax={computedMax}
                  aria-valuenow={value}
                  aria-label={`${item.label}: ${valueLabel}`}
                >
                  <div className={`bar-fill ${toneClass}`} style={{ width: `${pct}%` }} />
                </div>
                <div className="bar-val">{valueLabel}</div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
