import { useState } from 'react';
import { BarChart } from '../components/BarChart';
import { MetricCard } from '../components/MetricCard';
import { EmptyState, ErrorState, LoadingState } from '../components/StatusStates';
import type { ExperimentDetailResponse } from '../types/experiments';
import { fmtPct } from '../utils/format';

interface FieldAnalysisSectionProps {
  experiment: ExperimentDetailResponse | null;
  loading: boolean;
  error: string | null;
  onRetry: () => void;
}

export function FieldAnalysisSection({
  experiment,
  loading,
  error,
  onRetry,
}: FieldAnalysisSectionProps) {
  const [selectedScenario, setSelectedScenario] = useState<string>('ALL');

  if (loading) return <LoadingState message="Loading field analysis..." />;
  if (error) return <ErrorState message={error} onRetry={onRetry} />;
  if (!experiment) {
    return (
      <EmptyState
        title="No experiment selected"
        description="Select or run an experiment to inspect per-field extraction performance."
      />
    );
  }

  const scenarioNames = Object.keys(experiment.per_scenario_metrics);
  const scopeMetrics =
    selectedScenario === 'ALL'
      ? experiment.aggregate_metrics
      : experiment.per_scenario_metrics[selectedScenario];
  const breakdown = scopeMetrics?.per_field_breakdown ?? {};
  const denomCount = scopeMetrics?.success_count ?? 0;

  const fields = Object.entries(breakdown);
  const sortedByExact = [...fields].sort((a, b) => b[1].exact_rate - a[1].exact_rate);
  const strongestField = sortedByExact[0];
  const weakestField = sortedByExact[sortedByExact.length - 1];
  const weakFields = fields
    .filter(([, b]) => b.exact_rate < 0.7)
    .map(([name]) => name);

  return (
    <div className="section-stack">
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Field-Level Extraction Analysis</h2>
            <p className="panel-subtitle">
              Per-field accuracy and failure classification for{' '}
              <code>{experiment.experiment_id}</code> ({experiment.ocr_model}).
            </p>
          </div>
          <label className="form-field" style={{ minWidth: '220px' }}>
            <span>Scenario Scope</span>
            <select
              value={selectedScenario}
              onChange={(e) => setSelectedScenario(e.target.value)}
            >
              <option value="ALL">All Scenarios (Aggregate)</option>
              {scenarioNames.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="kpi-grid-4">
          <MetricCard
            label="Fields Tracked"
            value={String(fields.length)}
            subtitle={`${denomCount} successful samples in scope`}
          />
          <MetricCard
            label="Strongest Field"
            value={strongestField ? strongestField[0] : '—'}
            subtitle={
              strongestField ? `${fmtPct(strongestField[1].exact_rate)} exact` : 'No field data'
            }
            tone="good"
          />
          <MetricCard
            label="Weakest Field"
            value={weakestField ? weakestField[0] : '—'}
            subtitle={
              weakestField ? `${fmtPct(weakestField[1].exact_rate)} exact` : 'No field data'
            }
            tone={weakestField && weakestField[1].exact_rate < 0.7 ? 'bad' : 'default'}
          />
          <MetricCard
            label="Fields Below 70%"
            value={String(weakFields.length)}
            subtitle={weakFields.length > 0 ? weakFields.join(', ') : 'All fields ≥ 70%'}
            tone={weakFields.length > 0 ? 'warn' : 'good'}
          />
        </div>
      </div>

      {fields.length === 0 ? (
        <EmptyState
          title="No field-level breakdown available"
          description="This experiment scope has no recorded field-level extraction results."
        />
      ) : (
        <>
          <div className="two-col-grid">
            <BarChart
              title="Exact Match Rate by Field"
              subtitle="Strict character-for-character match against ground truth"
              maxValue={1}
              data={sortedByExact.map(([name, b]) => ({
                label: name,
                value: b.exact_rate,
                displayValue: fmtPct(b.exact_rate),
                tone: b.exact_rate >= 0.85 ? 'good' : b.exact_rate >= 0.65 ? 'warn' : 'bad',
              }))}
            />
            <BarChart
              title="Normalized Match Rate by Field"
              subtitle="Match after whitespace, case, and punctuation normalization"
              maxValue={1}
              data={sortedByExact.map(([name, b]) => ({
                label: name,
                value: b.normalized_rate,
                displayValue: fmtPct(b.normalized_rate),
                tone: 'secondary',
              }))}
            />
          </div>

          <div className="panel">
            <div className="panel-header">
              <div>
                <h3 className="panel-title">Field Failure Breakdown (Stacked Distribution)</h3>
                <p className="panel-subtitle">
                  Proportion of Exact, Normalized, Partial, Missing, and Incorrect classifications
                  per extracted field.
                </p>
              </div>
            </div>
            <div className="stacked-bar-list">
              {sortedByExact.map(([name, b]) => {
                const total = Math.max(
                  1,
                  b.exact + b.normalized + b.partial + b.missing + b.incorrect,
                );
                const pct = (n: number) => `${((n / total) * 100).toFixed(1)}%`;
                return (
                  <div className="stacked-bar-row" key={`stack-${name}`}>
                    <div>
                      <strong>{name}</strong>
                      <div className="mono-sub">n={total}</div>
                    </div>
                    <div
                      className="stacked-track"
                      title={`Exact: ${b.exact}, Norm: ${b.normalized}, Partial: ${b.partial}, Missing: ${b.missing}, Incorrect: ${b.incorrect}`}
                    >
                      {b.exact > 0 && <div className="seg-exact" style={{ width: pct(b.exact) }} />}
                      {b.normalized > 0 && (
                        <div className="seg-normalized" style={{ width: pct(b.normalized) }} />
                      )}
                      {b.partial > 0 && (
                        <div className="seg-partial" style={{ width: pct(b.partial) }} />
                      )}
                      {b.missing > 0 && (
                        <div className="seg-missing" style={{ width: pct(b.missing) }} />
                      )}
                      {b.incorrect > 0 && (
                        <div className="seg-incorrect" style={{ width: pct(b.incorrect) }} />
                      )}
                    </div>
                    <div className="mono" style={{ textAlign: 'right' }}>
                      {fmtPct(b.exact_rate)} exact
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="legend-strip">
              <span className="legend-swatch">
                <span className="legend-dot seg-exact" /> Exact
              </span>
              <span className="legend-swatch">
                <span className="legend-dot seg-normalized" /> Normalized
              </span>
              <span className="legend-swatch">
                <span className="legend-dot seg-partial" /> Partial
              </span>
              <span className="legend-swatch">
                <span className="legend-dot seg-missing" /> Missing
              </span>
              <span className="legend-swatch">
                <span className="legend-dot seg-incorrect" /> Incorrect
              </span>
            </div>
          </div>

          <div className="panel">
            <div className="panel-header">
              <div>
                <h3 className="panel-title">Field Classification Breakdown</h3>
                <p className="panel-subtitle">
                  Exact = identical · Normalized = identical after formatting cleanup · Partial =
                  substring/overlap · Missing = not extracted · Incorrect = wrong value.
                </p>
              </div>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Field</th>
                    <th>Exact</th>
                    <th>Normalized</th>
                    <th>Partial</th>
                    <th>Missing</th>
                    <th>Incorrect</th>
                    <th>Exact Rate</th>
                    <th>Norm. Rate</th>
                  </tr>
                </thead>
                <tbody>
                  {sortedByExact.map(([name, b]) => (
                    <tr key={name}>
                      <td>
                        <strong>{name}</strong>
                      </td>
                      <td>
                        <span className="badge badge-cls-exact">{b.exact}</span>
                      </td>
                      <td>
                        <span className="badge badge-cls-normalized">{b.normalized}</span>
                      </td>
                      <td>
                        <span className="badge badge-cls-partial">{b.partial}</span>
                      </td>
                      <td>
                        <span className="badge badge-cls-missing">{b.missing}</span>
                      </td>
                      <td>
                        <span className="badge badge-cls-incorrect">{b.incorrect}</span>
                      </td>
                      <td className="mono">{fmtPct(b.exact_rate)}</td>
                      <td className="mono">{fmtPct(b.normalized_rate)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
