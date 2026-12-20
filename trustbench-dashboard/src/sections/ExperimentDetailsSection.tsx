import { Fragment, useState } from 'react';
import { downloadExperimentReport, extractErrorMessage } from '../api/client';
import { MetricCard } from '../components/MetricCard';
import { EmptyState, ErrorState, LoadingState } from '../components/StatusStates';
import type { ExperimentDetailResponse, ExperimentResultItem } from '../types/experiments';
import { fmtDate, fmtMs, fmtNum, fmtPct } from '../utils/format';

interface ExperimentDetailsSectionProps {
  experiment: ExperimentDetailResponse | null;
  results: ExperimentResultItem[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onBackToHistory?: () => void;
}

export function ExperimentDetailsSection({
  experiment,
  results,
  loading,
  error,
  onRetry,
  onBackToHistory,
}: ExperimentDetailsSectionProps) {
  const [scenarioFilter, setScenarioFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState<'ALL' | 'SUCCESS' | 'FAILED'>('ALL');
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const [exporting, setExporting] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const pageSize = 20;

  if (loading) return <LoadingState message="Loading experiment sample results..." />;
  if (error) return <ErrorState message={error} onRetry={onRetry} />;
  if (!experiment) {
    return (
      <EmptyState
        title="No experiment selected"
        description="Select an experiment from Overview or History to inspect per-sample OCR output and field classifications."
      />
    );
  }

  const scenarios = Array.from(new Set(results.map((r) => r.scenario_name)));
  const filtered = results.filter((r) => {
    if (scenarioFilter !== 'ALL' && r.scenario_name !== scenarioFilter) return false;
    if (statusFilter === 'SUCCESS' && !r.success) return false;
    if (statusFilter === 'FAILED' && r.success) return false;
    return true;
  });
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pageRows = filtered.slice((safePage - 1) * pageSize, safePage * pageSize);

  const agg = experiment.aggregate_metrics;

  return (
    <div className="section-stack">
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Experiment Details</h2>
            <p className="panel-subtitle">
              <code>{experiment.experiment_id}</code> · {experiment.ocr_model}
              {experiment.ocr_version ? ` (${experiment.ocr_version})` : ''} on{' '}
              {experiment.dataset_id} v{experiment.dataset_version}
            </p>
          </div>
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={exporting !== null}
              onClick={() => {
                setExporting('pdf');
                setExportError(null);
                downloadExperimentReport(experiment.experiment_id, 'pdf')
                  .catch((err) => setExportError(extractErrorMessage(err)))
                  .finally(() => setExporting(null));
              }}
            >
              {exporting === 'pdf' ? 'Generating PDF...' : 'Download PDF Report'}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={exporting !== null}
              onClick={() => {
                setExporting('csv');
                setExportError(null);
                downloadExperimentReport(experiment.experiment_id, 'csv', 'scenarios')
                  .catch((err) => setExportError(extractErrorMessage(err)))
                  .finally(() => setExporting(null));
              }}
            >
              {exporting === 'csv' ? 'Exporting CSV...' : 'Export CSV'}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={exporting !== null}
              onClick={() => {
                setExporting('json');
                setExportError(null);
                downloadExperimentReport(experiment.experiment_id, 'json')
                  .catch((err) => setExportError(extractErrorMessage(err)))
                  .finally(() => setExporting(null));
              }}
            >
              {exporting === 'json' ? 'Exporting JSON...' : 'Export JSON'}
            </button>
            {onBackToHistory && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={onBackToHistory}>
                ← Back to History
              </button>
            )}
          </div>
        </div>
        {exportError && (
          <div className="state-box state-error" role="alert" style={{ marginBottom: '12px' }}>
            <div className="state-copy">
              <strong>Export failed</strong>
              <p>{exportError}</p>
            </div>
          </div>
        )}

        <div className="meta-strip" style={{ marginBottom: '16px' }}>
          <span>
            <strong>Created:</strong> {fmtDate(experiment.created_at)}
          </span>
          <span>
            <strong>Seed:</strong> <code>{experiment.seed}</code>
          </span>
          <span>
            <strong>Samples:</strong> {experiment.success_count}/{experiment.sample_count} succeeded
          </span>
          {experiment.evaluation_version && (
            <span>
              <strong>Eval Version:</strong> <code>{experiment.evaluation_version}</code>
            </span>
          )}
        </div>

        <div className="kpi-grid-4">
          <MetricCard
            label="Mean CER"
            value={fmtNum(agg.mean_cer)}
            subtitle="Character Error Rate"
          />
          <MetricCard
            label="Mean WER"
            value={fmtNum(agg.mean_wer)}
            subtitle="Word Error Rate"
          />
          <MetricCard
            label="Field Accuracy"
            value={fmtPct(agg.mean_field_accuracy)}
            subtitle={`Norm: ${fmtPct(agg.mean_normalized_field_accuracy)}`}
            tone="good"
          />
          <MetricCard
            label="Field Coverage"
            value={fmtPct(agg.mean_field_coverage)}
            subtitle={`Latency: ${fmtMs(agg.mean_latency_ms)}`}
          />
        </div>
      </div>

      {experiment.sample_count < 30 && (
        <div className="state-box" role="note">
          <div className="state-copy">
            <strong>Small sample size ({experiment.sample_count} samples)</strong>
            <p>
              Metrics from small synthetic or pilot runs are directional and should not be
              interpreted as production KYC guarantees.
            </p>
          </div>
        </div>
      )}

      <div className="panel">
        <div className="panel-header">
          <div>
            <h3 className="panel-title">Per-Sample OCR Results ({filtered.length})</h3>
            <p className="panel-subtitle">
              Click any row to inspect extracted text and field-level ground-truth comparisons.
            </p>
          </div>
        </div>

        <div className="filter-bar">
          <select
            value={scenarioFilter}
            onChange={(e) => {
              setScenarioFilter(e.target.value);
              setPage(1);
              setExpandedIdx(null);
            }}
            aria-label="Filter by scenario"
          >
            <option value="ALL">All scenarios ({results.length})</option>
            {scenarios.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as 'ALL' | 'SUCCESS' | 'FAILED');
              setPage(1);
              setExpandedIdx(null);
            }}
            aria-label="Filter by status"
          >
            <option value="ALL">All statuses</option>
            <option value="SUCCESS">Succeeded only</option>
            <option value="FAILED">Failed only</option>
          </select>
        </div>

        {pageRows.length === 0 ? (
          <div className="empty-inline">No sample results match the current filter.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Sample ID</th>
                  <th>Scenario</th>
                  <th>Status</th>
                  <th>CER</th>
                  <th>WER</th>
                  <th>Field Acc</th>
                  <th>Latency</th>
                </tr>
              </thead>
              <tbody>
                {pageRows.map((row, idx) => {
                  const globalIdx = (safePage - 1) * pageSize + idx;
                  const isExpanded = expandedIdx === globalIdx;
                  return (
                    <Fragment key={`${row.sample_id}-${row.scenario_name}-${globalIdx}`}>
                      <tr
                        className={isExpanded ? 'row-selected' : ''}
                        onClick={() => setExpandedIdx(isExpanded ? null : globalIdx)}
                        style={{ cursor: 'pointer' }}
                      >
                        <td className="mono">{row.sample_id}</td>
                        <td>{row.scenario_name}</td>
                        <td>
                          <span className={`badge ${row.success ? 'badge-good' : 'badge-bad'}`}>
                            {row.success ? 'Success' : 'Failed'}
                          </span>
                        </td>
                        <td className="mono">{fmtNum(row.cer)}</td>
                        <td className="mono">{fmtNum(row.wer)}</td>
                        <td>{fmtPct(row.field_accuracy)}</td>
                        <td className="mono">{fmtMs(row.latency_ms)}</td>
                      </tr>
                      {isExpanded && (
                        <tr>
                          <td colSpan={7} style={{ background: 'var(--tb-surface-2)', padding: '14px' }}>
                            {row.error && (
                              <div style={{ color: 'var(--tb-bad)', marginBottom: '10px' }}>
                                <strong>Error:</strong> {row.error}
                              </div>
                            )}
                            {row.extracted_text !== null && (
                              <div style={{ marginBottom: '12px' }}>
                                <strong style={{ fontSize: '0.82rem', color: 'var(--tb-text-secondary)' }}>
                                  Extracted Text
                                </strong>
                                <pre className="code-block">{row.extracted_text || '(empty)'}</pre>
                              </div>
                            )}
                            {row.field_details && Object.keys(row.field_details).length > 0 && (
                              <div className="table-wrap">
                                <table>
                                  <thead>
                                    <tr>
                                      <th>Field</th>
                                      <th>Classification</th>
                                      <th>Predicted</th>
                                      <th>Ground Truth</th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {Object.entries(row.field_details).map(([field, detail]) => (
                                      <tr key={field}>
                                        <td>
                                          <strong>{field}</strong>
                                        </td>
                                        <td>
                                          <span className={`badge badge-cls-${detail.classification}`}>
                                            {detail.classification}
                                          </span>
                                        </td>
                                        <td className="mono">{detail.predicted || '—'}</td>
                                        <td className="mono">{detail.ground_truth || '—'}</td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            )}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {totalPages > 1 && (
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginTop: '14px',
            }}
          >
            <span style={{ fontSize: '0.85rem', color: 'var(--tb-text-secondary)' }}>
              Page {safePage} of {totalPages}
            </span>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={safePage <= 1}
                onClick={() => {
                  setPage((p) => Math.max(1, p - 1));
                  setExpandedIdx(null);
                }}
              >
                Previous
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={safePage >= totalPages}
                onClick={() => {
                  setPage((p) => Math.min(totalPages, p + 1));
                  setExpandedIdx(null);
                }}
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
