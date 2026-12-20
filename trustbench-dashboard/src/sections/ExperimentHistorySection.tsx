import { useMemo, useState } from 'react';
import { compareExperiments, extractErrorMessage } from '../api/client';
import { BarChart } from '../components/BarChart';
import { EmptyState, ErrorState, LoadingState } from '../components/StatusStates';
import type { ExperimentCompareResponse, ExperimentSummaryResponse } from '../types/experiments';
import { classifyBenchmark, fmtDate, fmtMs, fmtNum, fmtPct } from '../utils/format';

interface ExperimentHistorySectionProps {
  experiments: ExperimentSummaryResponse[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  onSelectExperiment: (experimentId: string) => void;
}

export function ExperimentHistorySection({
  experiments,
  loading,
  error,
  onRetry,
  onSelectExperiment,
}: ExperimentHistorySectionProps) {
  const [baselineId, setBaselineId] = useState<string>('');
  const [candidateId, setCandidateId] = useState<string>('');
  const [comparing, setComparing] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [comparison, setComparison] = useState<ExperimentCompareResponse | null>(null);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [engineFilter, setEngineFilter] = useState<string>('ALL');
  const [trendMetric, setTrendMetric] = useState<'mean_cer' | 'mean_field_accuracy'>('mean_cer');

  const engines = useMemo(
    () => Array.from(new Set(experiments.map((e) => e.ocr_model))).sort(),
    [experiments],
  );

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return experiments.filter((exp) => {
      if (engineFilter !== 'ALL' && exp.ocr_model !== engineFilter) return false;
      if (!q) return true;
      return (
        exp.experiment_id.toLowerCase().includes(q) ||
        exp.ocr_model.toLowerCase().includes(q) ||
        exp.dataset_id.toLowerCase().includes(q) ||
        exp.dataset_version.toLowerCase().includes(q)
      );
    });
  }, [experiments, searchQuery, engineFilter]);

  const chronological = useMemo(
    () =>
      [...filtered].sort(
        (a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime(),
      ),
    [filtered],
  );

  const uniqueDatasets = useMemo(
    () => new Set(filtered.map((e) => `${e.dataset_id}@${e.dataset_version}`)).size,
    [filtered],
  );

  if (loading) return <LoadingState message="Loading experiment history..." />;
  if (error) return <ErrorState message={error} onRetry={onRetry} />;
  if (experiments.length === 0) {
    return (
      <EmptyState
        title="No saved experiments"
        description="Run a benchmark to persist experiments in SQLite."
      />
    );
  }

  const handleCompare = async () => {
    if (!baselineId || !candidateId) {
      setCompareError('Select both a baseline and a candidate experiment.');
      return;
    }
    if (baselineId === candidateId) {
      setCompareError('Select two different experiments to compare.');
      return;
    }
    setComparing(true);
    setCompareError(null);
    try {
      const res = await compareExperiments(baselineId, candidateId);
      setComparison(res);
    } catch (err) {
      setCompareError(extractErrorMessage(err));
    } finally {
      setComparing(false);
    }
  };

  return (
    <div className="section-stack">
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Experiment History</h2>
            <p className="panel-subtitle">
              Browse persisted benchmark runs, filter by OCR engine, or compare two experiments.
            </p>
          </div>
          <span className="badge badge-accent">{experiments.length} saved runs</span>
        </div>

        <div className="filter-bar">
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search experiment ID, engine, dataset..."
            aria-label="Search experiments"
          />
          <select
            value={engineFilter}
            onChange={(e) => setEngineFilter(e.target.value)}
            aria-label="Filter by OCR engine"
          >
            <option value="ALL">All OCR engines</option>
            {engines.map((eng) => (
              <option key={eng} value={eng}>
                {eng}
              </option>
            ))}
          </select>
        </div>

        {filtered.length === 0 ? (
          <div className="empty-inline">No experiments match the current filter.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Experiment</th>
                  <th>Dataset</th>
                  <th>OCR Engine</th>
                  <th>Type</th>
                  <th>Success</th>
                  <th>Mean CER</th>
                  <th>Field Acc</th>
                  <th>Latency</th>
                  <th>Created</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {filtered.map((exp) => (
                  <tr key={exp.experiment_id}>
                    <td className="mono">{exp.experiment_id}</td>
                    <td>
                      {exp.dataset_id}{' '}
                      <span className="mono-sub">v{exp.dataset_version}</span>
                    </td>
                    <td>
                      <span className="badge badge-accent">{exp.ocr_model}</span>
                    </td>
                    <td>{classifyBenchmark(exp.sample_count)}</td>
                    <td>
                      <span
                        className={`badge ${
                          exp.aggregate_metrics.success_rate >= 0.95 ? 'badge-good' : 'badge-bad'
                        }`}
                      >
                        {exp.success_count}/{exp.sample_count}
                      </span>
                    </td>
                    <td className="mono">{fmtNum(exp.aggregate_metrics.mean_cer)}</td>
                    <td>{fmtPct(exp.aggregate_metrics.mean_field_accuracy)}</td>
                    <td className="mono">{fmtMs(exp.aggregate_metrics.mean_latency_ms)}</td>
                    <td className="mono-sub">{fmtDate(exp.created_at)}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => onSelectExperiment(exp.experiment_id)}
                      >
                        Details
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* OCR Performance Trend */}
      {chronological.length > 0 && (
        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">OCR Performance Trend (Chronological)</h3>
              <p className="panel-subtitle">
                {trendMetric === 'mean_cer'
                  ? 'Mean CER across saved runs (lower is better).'
                  : 'Mean Field Accuracy across saved runs (higher is better).'}
              </p>
            </div>
            <select
              value={trendMetric}
              onChange={(e) =>
                setTrendMetric(e.target.value as 'mean_cer' | 'mean_field_accuracy')
              }
              aria-label="Select trend metric"
            >
              <option value="mean_cer">Mean CER (lower is better)</option>
              <option value="mean_field_accuracy">Field Accuracy (higher is better)</option>
            </select>
          </div>
          {uniqueDatasets > 1 && (
            <p style={{ fontSize: '0.82rem', color: 'var(--tb-warn)', marginBottom: '10px' }}>
              Note: Filtered runs span {uniqueDatasets} dataset/version combinations. Compare
              trends within the same dataset version for apples-to-apples evaluation.
            </p>
          )}
          <BarChart
            title=""
            maxValue={trendMetric === 'mean_field_accuracy' ? 1 : undefined}
            data={chronological.map((exp) => {
              const val =
                trendMetric === 'mean_cer'
                  ? exp.aggregate_metrics.mean_cer
                  : exp.aggregate_metrics.mean_field_accuracy;
              return {
                label: `${exp.experiment_id.slice(0, 12)} (${exp.ocr_model})`,
                value: val ?? 0,
                displayValue:
                  trendMetric === 'mean_cer' ? fmtNum(val) : fmtPct(val),
                meta: `${fmtDate(exp.created_at)} · n=${exp.sample_count}`,
                tone: trendMetric === 'mean_cer' ? 'primary' : 'good',
              };
            })}
          />
        </div>
      )}

      {/* Experiment Comparison */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h3 className="panel-title">Compare Two Experiments</h3>
            <p className="panel-subtitle">
              Compute metric deltas between a baseline run and a candidate run.
            </p>
          </div>
        </div>

        <div className="filter-bar">
          <select
            value={baselineId}
            onChange={(e) => setBaselineId(e.target.value)}
            aria-label="Baseline experiment"
          >
            <option value="">Select baseline experiment...</option>
            {experiments.map((exp) => (
              <option key={exp.experiment_id} value={exp.experiment_id}>
                {exp.experiment_id} ({exp.ocr_model} · {exp.dataset_id})
              </option>
            ))}
          </select>
          <select
            value={candidateId}
            onChange={(e) => setCandidateId(e.target.value)}
            aria-label="Candidate experiment"
          >
            <option value="">Select candidate experiment...</option>
            {experiments.map((exp) => (
              <option key={exp.experiment_id} value={exp.experiment_id}>
                {exp.experiment_id} ({exp.ocr_model} · {exp.dataset_id})
              </option>
            ))}
          </select>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void handleCompare()}
            disabled={comparing || !baselineId || !candidateId}
          >
            {comparing ? 'Comparing...' : 'Compare'}
          </button>
        </div>

        {compareError && (
          <div className="state-box state-error" role="alert" style={{ marginTop: '12px' }}>
            <div className="state-copy">
              <strong>Comparison failed</strong>
              <p>{compareError}</p>
            </div>
          </div>
        )}

        {comparison && (
          <div style={{ marginTop: '16px' }}>
            <div className="meta-strip" style={{ marginBottom: '12px' }}>
              <span>
                <strong>Baseline:</strong> {comparison.baseline_model} ({comparison.baseline_id})
              </span>
              <span>
                <strong>Candidate:</strong> {comparison.candidate_model} ({comparison.candidate_id})
              </span>
              <span>
                <strong>Pairing:</strong>{' '}
                {comparison.is_paired
                  ? `Paired (${comparison.paired_sample_count ?? 0} samples)`
                  : 'Unpaired'}
              </span>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Metric</th>
                    <th>Baseline</th>
                    <th>Candidate</th>
                    <th>Delta (Candidate − Baseline)</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>Mean CER</td>
                    <td className="mono">{fmtNum(comparison.baseline_aggregate.mean_cer)}</td>
                    <td className="mono">{fmtNum(comparison.candidate_aggregate.mean_cer)}</td>
                    <td className="mono">{fmtNum(comparison.aggregate_deltas.mean_cer)}</td>
                  </tr>
                  <tr>
                    <td>Mean WER</td>
                    <td className="mono">{fmtNum(comparison.baseline_aggregate.mean_wer)}</td>
                    <td className="mono">{fmtNum(comparison.candidate_aggregate.mean_wer)}</td>
                    <td className="mono">{fmtNum(comparison.aggregate_deltas.mean_wer)}</td>
                  </tr>
                  <tr>
                    <td>Field Accuracy</td>
                    <td>{fmtPct(comparison.baseline_aggregate.mean_field_accuracy)}</td>
                    <td>{fmtPct(comparison.candidate_aggregate.mean_field_accuracy)}</td>
                    <td className="mono">
                      {fmtPct(comparison.aggregate_deltas.mean_field_accuracy)}
                    </td>
                  </tr>
                  <tr>
                    <td>Mean Latency</td>
                    <td className="mono">
                      {fmtMs(comparison.baseline_aggregate.mean_latency_ms)}
                    </td>
                    <td className="mono">
                      {fmtMs(comparison.candidate_aggregate.mean_latency_ms)}
                    </td>
                    <td className="mono">
                      {fmtMs(comparison.aggregate_deltas.mean_latency_ms)}
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
