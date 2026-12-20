import { BarChart } from '../components/BarChart';
import { MetricCard } from '../components/MetricCard';
import { EmptyState, ErrorState, LoadingState } from '../components/StatusStates';
import type { ExperimentDetailResponse } from '../types/experiments';
import { fmtMs, fmtNum, fmtPct } from '../utils/format';

interface ScenarioAnalysisSectionProps {
  experiment: ExperimentDetailResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

function heatClass(
  value: number | null | undefined,
  higherIsBetter: boolean,
  goodThreshold: number,
  warnThreshold: number,
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return 'heatmap-na';
  if (higherIsBetter) {
    if (value >= goodThreshold) return 'heatmap-good';
    if (value >= warnThreshold) return 'heatmap-warn';
    return 'heatmap-bad';
  }
  if (value <= goodThreshold) return 'heatmap-good';
  if (value <= warnThreshold) return 'heatmap-warn';
  return 'heatmap-bad';
}

export function ScenarioAnalysisSection({
  experiment,
  loading,
  error,
  onRetry,
}: ScenarioAnalysisSectionProps) {
  if (loading) return <LoadingState message="Loading scenario analysis..." />;
  if (error) return <ErrorState message={error} onRetry={onRetry} />;
  if (!experiment) {
    return (
      <EmptyState
        title="No experiment selected"
        description="Select or run an experiment to analyze scenario-level robustness."
      />
    );
  }

  const entries = Object.entries(experiment.per_scenario_metrics);
  const noSuccessScenarios = entries.filter(([, m]) => m.success_count === 0).map(([n]) => n);
  const baselineEntry = entries.find(([n]) => n === 'original');
  const worstEntry = entries
    .filter(([, m]) => m.mean_cer != null)
    .sort((a, b) => (b[1].mean_cer ?? 0) - (a[1].mean_cer ?? 0))[0];

  const isSmallSample = experiment.sample_count < 30;

  return (
    <div className="section-stack">
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Scenario Robustness Analysis</h2>
            <p className="panel-subtitle">
              Comparing OCR reliability under controlled image degradations against the unmodified
              baseline for <code>{experiment.experiment_id}</code>.
            </p>
          </div>
          <span className="badge badge-accent">
            {experiment.ocr_model} · {experiment.dataset_id} v{experiment.dataset_version}
          </span>
        </div>

        <div className="kpi-grid-4">
          <MetricCard
            label="Scenarios Evaluated"
            value={String(entries.length)}
            subtitle={`${experiment.sample_count} total samples`}
          />
          <MetricCard
            label="Baseline Mean CER"
            value={fmtNum(baselineEntry?.[1].mean_cer)}
            subtitle={baselineEntry ? 'Original unmodified input' : 'No baseline scenario'}
          />
          <MetricCard
            label="Worst Degraded CER"
            value={fmtNum(worstEntry?.[1].mean_cer)}
            subtitle={worstEntry ? worstEntry[0] : '—'}
            tone={worstEntry && (worstEntry[1].mean_cer ?? 0) > 0.2 ? 'bad' : 'default'}
          />
          <MetricCard
            label="Aggregate Field Acc"
            value={fmtPct(experiment.aggregate_metrics.mean_field_accuracy)}
            subtitle="Exact field match across scenarios"
            tone="good"
          />
        </div>
      </div>

      {isSmallSample && (
        <div className="state-box" role="note">
          <div className="state-copy">
            <strong>Small sample size ({experiment.sample_count} samples)</strong>
            <p>
              Treat scenario differences as directional indicators rather than statistically
              significant guarantees.
            </p>
          </div>
        </div>
      )}

      {noSuccessScenarios.length > 0 && (
        <div className="state-box state-error" role="alert">
          <div className="state-copy">
            <strong>Scenarios with 0 successful samples</strong>
            <p>{noSuccessScenarios.join(', ')}</p>
          </div>
        </div>
      )}

      <div className="two-col-grid">
        <BarChart
          title="Mean CER by Scenario"
          subtitle="Character Error Rate (lower is better)"
          data={entries.map(([name, m]) => ({
            label: name,
            value: m.mean_cer ?? 0,
            displayValue: fmtNum(m.mean_cer),
            isBaseline: name === 'original',
            tone: (m.mean_cer ?? 0) > 0.2 ? 'bad' : 'primary',
          }))}
        />
        <BarChart
          title="Field Accuracy by Scenario"
          subtitle="Exact ground-truth field match rate (higher is better)"
          maxValue={1}
          data={entries.map(([name, m]) => ({
            label: name,
            value: m.mean_field_accuracy ?? 0,
            displayValue: fmtPct(m.mean_field_accuracy),
            isBaseline: name === 'original',
            tone: 'good',
          }))}
        />
      </div>

      <div className="panel">
        <div className="panel-header">
          <div>
            <h3 className="panel-title">Scenario Reliability Heatmap</h3>
            <p className="panel-subtitle">
              Color-coded matrix across evaluated scenarios. Lower is better for CER, WER, and
              Failure Rate; higher is better for Accuracy and Coverage.
            </p>
          </div>
        </div>
        <div className="heatmap-wrap">
          <table className="heatmap-table">
            <thead>
              <tr>
                <th>Scenario (n)</th>
                <th>CER ↓</th>
                <th>WER ↓</th>
                <th>Exact Field Acc ↑</th>
                <th>Norm. Field Acc ↑</th>
                <th>Field Coverage ↑</th>
                <th>Failure Rate ↓</th>
              </tr>
            </thead>
            <tbody>
              {entries.map(([name, m]) => (
                <tr key={`heat-${name}`}>
                  <td>
                    <strong>{name}</strong>{' '}
                    <span className="mono-sub">({m.sample_count})</span>
                  </td>
                  <td className={`heatmap-cell ${heatClass(m.mean_cer, false, 0.08, 0.2)}`} title={`CER: ${fmtNum(m.mean_cer)}`}>
                    {fmtNum(m.mean_cer)}
                  </td>
                  <td className={`heatmap-cell ${heatClass(m.mean_wer, false, 0.15, 0.35)}`} title={`WER: ${fmtNum(m.mean_wer)}`}>
                    {fmtNum(m.mean_wer)}
                  </td>
                  <td className={`heatmap-cell ${heatClass(m.mean_field_accuracy, true, 0.85, 0.65)}`} title={`Exact Field Acc: ${fmtPct(m.mean_field_accuracy)}`}>
                    {fmtPct(m.mean_field_accuracy)}
                  </td>
                  <td className={`heatmap-cell ${heatClass(m.mean_normalized_field_accuracy, true, 0.85, 0.65)}`} title={`Norm. Field Acc: ${fmtPct(m.mean_normalized_field_accuracy)}`}>
                    {fmtPct(m.mean_normalized_field_accuracy)}
                  </td>
                  <td className={`heatmap-cell ${heatClass(m.mean_field_coverage, true, 0.9, 0.7)}`} title={`Field Coverage: ${fmtPct(m.mean_field_coverage)}`}>
                    {fmtPct(m.mean_field_coverage)}
                  </td>
                  <td className={`heatmap-cell ${heatClass(m.failure_rate, false, 0.05, 0.2)}`} title={`Failure Rate: ${fmtPct(m.failure_rate)}`}>
                    {fmtPct(m.failure_rate)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="legend-strip">
          <span className="legend-swatch">
            <span className="legend-dot seg-exact" /> Strong
          </span>
          <span className="legend-swatch">
            <span className="legend-dot seg-partial" /> Moderate
          </span>
          <span className="legend-swatch">
            <span className="legend-dot seg-incorrect" /> Degraded
          </span>
          <span className="legend-swatch">
            <span className="legend-dot seg-missing" /> Unavailable (—)
          </span>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <div>
            <h3 className="panel-title">Scenario Metrics Breakdown</h3>
            <p className="panel-subtitle">
              CER = Character Error Rate · WER = Word Error Rate · Delta = CER increase vs baseline.
            </p>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Scenario</th>
                <th>Samples</th>
                <th>Mean CER</th>
                <th>CER Delta</th>
                <th>Mean WER</th>
                <th>Field Acc</th>
                <th>Norm. Acc</th>
                <th>Mean Latency</th>
              </tr>
            </thead>
            <tbody>
              {entries.map(([name, m]) => (
                <tr key={name} className={name === 'original' ? 'row-selected' : ''}>
                  <td>
                    <strong>{name}</strong>
                    {name === 'original' && (
                      <span className="badge badge-baseline" style={{ marginLeft: '8px' }}>
                        Baseline
                      </span>
                    )}
                  </td>
                  <td>
                    {m.success_count}/{m.sample_count}
                  </td>
                  <td className="mono">{fmtNum(m.mean_cer)}</td>
                  <td className="mono">
                    {m.cer_degradation !== undefined ? `+${fmtNum(m.cer_degradation)}` : '—'}
                  </td>
                  <td className="mono">{fmtNum(m.mean_wer)}</td>
                  <td>{fmtPct(m.mean_field_accuracy)}</td>
                  <td>{fmtPct(m.mean_normalized_field_accuracy)}</td>
                  <td className="mono">{fmtMs(m.mean_latency_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
