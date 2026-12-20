import { BarChart, type BarDatum } from '../components/BarChart';
import { MetricCard } from '../components/MetricCard';
import { EmptyState, ErrorState, LoadingState } from '../components/StatusStates';
import type { ExperimentSummaryResponse } from '../types/experiments';
import { classifyBenchmark, fmtDate, fmtMs, fmtPct } from '../utils/format';

interface OverviewSectionProps {
  experiments: ExperimentSummaryResponse[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onNavigateRun: () => void;
  onSelectExperiment: (experimentId: string) => void;
}

function AccuracyIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="8" />
      <circle cx="12" cy="12" r="3.4" />
    </svg>
  );
}

function TextIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M5 7h14M5 12h9M5 17h6" />
    </svg>
  );
}

function AlertIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 8v5" />
      <path d="M12 16.5h.01" />
      <path d="M10.3 4.2L2.9 17a2 2 0 001.7 3h14.8a2 2 0 001.7-3L13.7 4.2a2 2 0 00-3.4 0z" />
    </svg>
  );
}

function LayersIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 3l9 5-9 5-9-5 9-5z" />
      <path d="M3 12l9 5 9-5" />
      <path d="M3 16l9 5 9-5" />
    </svg>
  );
}

function ShieldIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 3l7 3v5c0 4.4-2.9 7.9-7 10-4.1-2.1-7-5.6-7-10V6l7-3z" />
    </svg>
  );
}

function LockIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="5" y="10" width="14" height="10" rx="2" />
      <path d="M8 10V7.5a4 4 0 018 0V10" />
    </svg>
  );
}

function WarningIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 8v5" />
      <path d="M12 16.5h.01" />
      <circle cx="12" cy="12" r="9" />
    </svg>
  );
}

function toneFromAccuracy(value: number | null): 'default' | 'good' | 'warn' | 'bad' {
  if (value === null) return 'default';
  if (value >= 0.9) return 'good';
  if (value >= 0.75) return 'warn';
  return 'bad';
}

function toneFromError(value: number | null): 'default' | 'good' | 'warn' | 'bad' {
  if (value === null) return 'default';
  if (value <= 0.02) return 'good';
  if (value <= 0.05) return 'warn';
  return 'bad';
}

function toneFromFailure(value: number | null): 'default' | 'good' | 'warn' | 'bad' {
  if (value === null) return 'default';
  if (value <= 0.05) return 'good';
  if (value <= 0.15) return 'warn';
  return 'bad';
}

function barToneFromError(value: number | null): 'secondary' | 'good' | 'warn' | 'bad' {
  if (value === null) return 'secondary';
  if (value <= 0.02) return 'good';
  if (value <= 0.05) return 'warn';
  return 'bad';
}

export function OverviewSection({
  experiments,
  loading,
  error,
  onRetry,
  onNavigateRun,
  onSelectExperiment,
}: OverviewSectionProps) {
  if (loading) return <LoadingState message="Loading benchmark overview..." />;
  if (error) return <ErrorState message={error} onRetry={onRetry} />;
  if (experiments.length === 0) {
    return (
      <EmptyState
        title="No benchmark experiments yet"
        description="Run a synthetic KYC or dataset-backed OCR benchmark to populate overview metrics."
        actionLabel="Run First Benchmark"
        onAction={onNavigateRun}
      />
    );
  }

  const latest = experiments[0];
  const preferred =
    experiments.find((e) => classifyBenchmark(e.sample_count) === 'Full benchmark') ??
    experiments.find((e) => classifyBenchmark(e.sample_count) === 'Custom benchmark') ??
    latest;

  const metrics = preferred.aggregate_metrics;
  const benchmarkType = classifyBenchmark(preferred.sample_count);

  const cerChartItems: BarDatum[] = experiments
    .slice(0, 8)
    .reverse()
    .map((e) => {
      const cer = e.aggregate_metrics.mean_cer;
      return {
        label: `${e.ocr_model} · ${e.experiment_id.slice(0, 6)}`,
        value: cer === null ? 0 : Number((cer * 100).toFixed(2)),
        displayValue: cer === null ? '—' : `${(cer * 100).toFixed(2)}%`,
        meta: `${fmtPct(e.aggregate_metrics.success_rate)} success · ${e.sample_count} samples`,
        tone: barToneFromError(cer),
      };
    });

  const handleRowKeyDown = (
    event: React.KeyboardEvent<HTMLTableRowElement>,
    experimentId: string,
  ) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onSelectExperiment(experimentId);
    }
  };

  return (
    <section className="section">
      <header className="overview-hero">
        <div className="overview-hero-copy">
          <span className="eyebrow">Benchmark workspace</span>
          <h2 className="overview-title">Reliability overview</h2>
          <p className="overview-lede">
            Track OCR reliability across synthetic KYC benchmark runs — character error,
            field accuracy, latency, and dataset provenance in one place.
          </p>
          <div className="overview-meta">
            <span className="meta-chip">
              <ShieldIcon />
              Synthetic documents only
            </span>
            <span className="meta-chip">
              <LockIcon />
              No customer PII
            </span>
            <span className="meta-chip">
              {experiments.length} saved run{experiments.length === 1 ? '' : 's'}
            </span>
          </div>
        </div>
        <div className="overview-actions">
          <button type="button" className="btn btn-primary btn-lg" onClick={onNavigateRun}>
            Run benchmark
          </button>
          <button
            type="button"
            className="btn btn-secondary btn-lg"
            onClick={() => onSelectExperiment(preferred.experiment_id)}
          >
            Inspect active run
          </button>
        </div>
      </header>

      <div className="kpi-grid-4">
        <MetricCard
          label="Exact field accuracy"
          value={fmtPct(metrics.mean_field_accuracy)}
          subtitle={`Normalized ${fmtPct(metrics.mean_normalized_field_accuracy)}`}
          tone={toneFromAccuracy(metrics.mean_field_accuracy)}
          icon={<AccuracyIcon />}
          emphasis
          tooltip="Exact field accuracy for the active benchmark run."
        />
        <MetricCard
          label="Mean character error"
          value={fmtPct(metrics.mean_cer, 2)}
          subtitle={`Word error ${fmtPct(metrics.mean_wer, 2)}`}
          tone={toneFromError(metrics.mean_cer)}
          icon={<TextIcon />}
          tooltip="Mean CER across successfully processed samples. Lower is better."
        />
        <MetricCard
          label="OCR failure rate"
          value={fmtPct(metrics.failure_rate)}
          subtitle={`${metrics.success_count} of ${metrics.sample_count} samples succeeded`}
          tone={toneFromFailure(metrics.failure_rate)}
          icon={<AlertIcon />}
          tooltip="Share of samples where OCR inference did not return a usable result."
        />
        <MetricCard
          label="Benchmark runs"
          value={String(experiments.length)}
          subtitle={`Latest · ${latest.ocr_model}`}
          icon={<LayersIcon />}
          tooltip="Saved experiments available in this workspace."
        />
      </div>

      <div className="analytics-split">
        <BarChart
          title="OCR reliability by run"
          subtitle="Mean character error rate · lower is better · up to 8 most recent runs"
          meta="CER %"
          data={cerChartItems}
        />

        <aside className="card benchmark-summary">
          <div className="summary-head">
            <span className="eyebrow">Active benchmark</span>
            <div className="summary-model">
              <span className="badge-accent">
                {preferred.ocr_model}@{preferred.ocr_version}
              </span>
              <span className="badge badge-baseline">{benchmarkType}</span>
            </div>
            <div className="summary-dataset">
              {preferred.dataset_id} · v{preferred.dataset_version}
            </div>
          </div>

          <div className="summary-primary">
            <strong>{fmtPct(metrics.mean_field_accuracy)}</strong>
            <span>exact field accuracy</span>
          </div>

          <div className="summary-metrics">
            <div className="summary-row">
              <span>Mean CER</span>
              <strong>{fmtPct(metrics.mean_cer, 2)}</strong>
            </div>
            <div className="summary-row">
              <span>Mean WER</span>
              <strong>{fmtPct(metrics.mean_wer, 2)}</strong>
            </div>
            <div className="summary-row">
              <span>Success rate</span>
              <strong>{fmtPct(metrics.success_rate)}</strong>
            </div>
            <div className="summary-row">
              <span>Mean latency</span>
              <strong>{fmtMs(metrics.mean_latency_ms)}</strong>
            </div>
            <div className="summary-row">
              <span>Evaluated samples</span>
              <strong>{preferred.sample_count}</strong>
            </div>
            <div className="summary-row">
              <span>Seed</span>
              <strong>{preferred.seed}</strong>
            </div>
            <div className="summary-row">
              <span>Created</span>
              <strong>{fmtDate(preferred.created_at)}</strong>
            </div>
          </div>

          {preferred.sample_count < 14 && (
            <div className="summary-note">
              <WarningIcon />
              Small sample ({preferred.sample_count} cases). Treat these synthetic results as
              directional, not production KYC accuracy.
            </div>
          )}

          <button
            type="button"
            className="btn btn-secondary summary-action"
            onClick={() => onSelectExperiment(preferred.experiment_id)}
          >
            Inspect run details
          </button>
        </aside>
      </div>

      <div className="card">
        <div className="card-head">
          <div>
            <h3>Recent experiments</h3>
            <p>Select a run to inspect sample-level OCR output and field classifications.</p>
          </div>
          <span className="panel-meta">{experiments.length} total</span>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Experiment</th>
                <th>Model</th>
                <th>Dataset</th>
                <th>Samples</th>
                <th>Mean CER</th>
                <th>Exact acc.</th>
                <th>Failure</th>
                <th>Created</th>
              </tr>
            </thead>
            <tbody>
              {experiments.slice(0, 10).map((exp) => (
                <tr
                  key={exp.experiment_id}
                  className="clickable-row"
                  tabIndex={0}
                  aria-label={`Inspect experiment ${exp.experiment_id}`}
                  onClick={() => onSelectExperiment(exp.experiment_id)}
                  onKeyDown={(event) => handleRowKeyDown(event, exp.experiment_id)}
                >
                  <td className="mono">{exp.experiment_id.slice(0, 8)}</td>
                  <td>
                    <span className="badge-accent">{exp.ocr_model}</span>
                  </td>
                  <td>
                    {exp.dataset_id} <span className="muted">v{exp.dataset_version}</span>
                  </td>
                  <td>{exp.sample_count}</td>
                  <td>{fmtPct(exp.aggregate_metrics.mean_cer, 2)}</td>
                  <td>{fmtPct(exp.aggregate_metrics.mean_field_accuracy)}</td>
                  <td>{fmtPct(exp.aggregate_metrics.failure_rate)}</td>
                  <td>{fmtDate(exp.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
