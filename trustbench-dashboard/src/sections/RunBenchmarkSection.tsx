import { useEffect, useState } from 'react';
import {
  extractErrorMessage,
  listDatasets,
  listDatasetVersions,
  listOcrEngines,
  runExperiment,
} from '../api/client';
import { MetricCard } from '../components/MetricCard';
import type {
  Dataset,
  DatasetVersion,
  ExperimentDetailResponse,
  OCREngineInfo,
  ScenarioConfigItem,
} from '../types/experiments';
import { fmtMs, fmtNum, fmtPct } from '../utils/format';

const DEFAULT_SCENARIOS: Array<{
  key: string;
  label: string;
  description: string;
  config: ScenarioConfigItem;
}> = [
  {
    key: 'original',
    label: 'Original (Baseline)',
    description: 'Unmodified document image used as reference.',
    config: { name: 'original', scenario_type: 'original', params: {} },
  },
  {
    key: 'brightness_dark',
    label: 'Brightness (-60)',
    description: 'Simulates underexposed or dimly lit captures.',
    config: { name: 'brightness_dark', scenario_type: 'brightness', params: { delta: -60 } },
  },
  {
    key: 'contrast_low',
    label: 'Contrast (alpha 0.5)',
    description: 'Simulates faded ink or low-contrast scans.',
    config: { name: 'contrast_low', scenario_type: 'contrast', params: { alpha: 0.5 } },
  },
  {
    key: 'gaussian_blur',
    label: 'Gaussian Blur (7x7, σ=2.0)',
    description: 'Simulates camera defocus or motion blur.',
    config: {
      name: 'gaussian_blur',
      scenario_type: 'gaussian_blur',
      params: { kernel_size: 7, sigma: 2.0 },
    },
  },
  {
    key: 'low_resolution',
    label: 'Low Resolution (0.4x)',
    description: 'Simulates downscaled or thumbnail document uploads.',
    config: {
      name: 'low_resolution',
      scenario_type: 'resolution_reduction',
      params: { scale_factor: 0.4 },
    },
  },
  {
    key: 'jpeg_compressed',
    label: 'JPEG Compression (Q=20)',
    description: 'Simulates aggressive lossy compression artifacts.',
    config: {
      name: 'jpeg_compressed',
      scenario_type: 'jpeg_compression',
      params: { quality: 20 },
    },
  },
  {
    key: 'combined_degradation',
    label: 'Combined Degradation',
    description: 'Compound stress test combining lighting, blur, scale, and JPEG.',
    config: {
      name: 'combined_degradation',
      scenario_type: 'combined_degradation',
      params: {
        delta: -40,
        alpha: 0.7,
        kernel_size: 5,
        sigma: 1.5,
        scale_factor: 0.6,
        quality: 30,
      },
    },
  },
];

interface RunBenchmarkSectionProps {
  onCompleted: (experiment: ExperimentDetailResponse) => void;
}

export function RunBenchmarkSection({ onCompleted }: RunBenchmarkSectionProps) {
  const [ocrModel, setOcrModel] = useState('rapidocr');
  const [engines, setEngines] = useState<OCREngineInfo[]>([
    {
      engine_id: 'rapidocr',
      display_name: 'RapidOCR (ONNX Runtime)',
      available: true,
      version: null,
      unavailable_reason: null,
      default_config: {},
    },
  ]);
  const [sampleCount, setSampleCount] = useState(2);
  const [seed, setSeed] = useState(42);
  const [mode, setMode] = useState<'synthetic' | 'dataset'>('synthetic');
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState('');
  const [versions, setVersions] = useState<DatasetVersion[]>([]);
  const [selectedVersion, setSelectedVersion] = useState('');
  const [selectedKeys, setSelectedKeys] = useState<string[]>(DEFAULT_SCENARIOS.map((s) => s.key));
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<ExperimentDetailResponse | null>(null);

  useEffect(() => {
    let active = true;
    listOcrEngines()
      .then((list) => {
        if (active && list.length > 0) {
          setEngines(list);
          const firstAvailable = list.find((e) => e.available);
          if (firstAvailable) {
            setOcrModel((prev) =>
              list.some((e) => e.engine_id === prev && e.available)
                ? prev
                : firstAvailable.engine_id,
            );
          }
        }
      })
      .catch(() => {
        // Keep fallback RapidOCR option if engine listing fails
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (mode !== 'dataset') return;
    let active = true;
    listDatasets(50)
      .then((list) => {
        if (!active) return;
        setDatasets(list);
        if (list.length > 0 && !selectedDatasetId) {
          setSelectedDatasetId(list[0].dataset_id);
        }
      })
      .catch((err) => {
        if (active) setError(extractErrorMessage(err));
      });
    return () => {
      active = false;
    };
  }, [mode, selectedDatasetId]);

  useEffect(() => {
    if (mode !== 'dataset' || !selectedDatasetId) return;
    let active = true;
    listDatasetVersions(selectedDatasetId)
      .then((vers) => {
        if (!active) return;
        setVersions(vers);
        if (vers.length > 0) {
          setSelectedVersion(vers[0].version_number);
        }
      })
      .catch((err) => {
        if (active) setError(extractErrorMessage(err));
      });
    return () => {
      active = false;
    };
  }, [mode, selectedDatasetId]);

  const toggleScenario = (key: string) => {
    setSelectedKeys((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key],
    );
  };

  const selectedEngine = engines.find((e) => e.engine_id === ocrModel);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (running) return;
    setError(null);

    if (selectedKeys.length === 0) {
      setError('Select at least one degradation scenario to evaluate.');
      return;
    }
    if (sampleCount < 1 || sampleCount > 500) {
      setError('Sample count must be between 1 and 500.');
      return;
    }
    if (mode === 'dataset' && !selectedDatasetId) {
      setError('Select a registered dataset or switch to Synthetic Document Generation.');
      return;
    }
    if (selectedEngine && !selectedEngine.available) {
      setError(
        `OCR engine "${selectedEngine.display_name}" is unavailable: ${selectedEngine.unavailable_reason ?? 'not installed'}.`,
      );
      return;
    }

    const scenarios = DEFAULT_SCENARIOS.filter((s) => selectedKeys.includes(s.key)).map(
      (s) => s.config,
    );

    setRunning(true);
    try {
      const result = await runExperiment({
        ocr_model: ocrModel,
        sample_count: sampleCount,
        seed,
        scenarios,
        dataset_id: mode === 'dataset' ? selectedDatasetId : null,
        dataset_version: mode === 'dataset' && selectedVersion ? selectedVersion : null,
      });
      setLastResult(result);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="section-stack">
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Run OCR Reliability Benchmark</h2>
            <p className="panel-subtitle">
              Configure a reproducible evaluation across baseline and degraded document conditions.
            </p>
          </div>
          <span className="badge badge-accent">
            {selectedKeys.length} × {sampleCount} = {selectedKeys.length * sampleCount} evaluations
          </span>
        </div>
      </div>

      {error && (
        <div className="state-box state-error" role="alert">
          <div className="state-copy">
            <strong>Benchmark configuration or execution error</strong>
            <p>{error}</p>
          </div>
        </div>
      )}

      {lastResult && (
        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">Benchmark Completed</h3>
              <p className="panel-subtitle">
                Experiment <code>{lastResult.experiment_id}</code> · {lastResult.ocr_model} on{' '}
                {lastResult.dataset_id} v{lastResult.dataset_version}
              </p>
            </div>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onCompleted(lastResult)}
            >
              Inspect Experiment Details →
            </button>
          </div>
          <div className="kpi-grid-4">
            <MetricCard
              label="Mean CER"
              value={fmtNum(lastResult.aggregate_metrics.mean_cer)}
              subtitle="Lower is better"
            />
            <MetricCard
              label="Field Accuracy"
              value={fmtPct(lastResult.aggregate_metrics.mean_field_accuracy)}
              subtitle="Exact field match"
              tone="good"
            />
            <MetricCard
              label="Success Rate"
              value={fmtPct(lastResult.aggregate_metrics.success_rate)}
              subtitle={`${lastResult.success_count}/${lastResult.sample_count} samples`}
            />
            <MetricCard
              label="Mean Latency"
              value={fmtMs(lastResult.aggregate_metrics.mean_latency_ms)}
              subtitle="Per-sample inference"
            />
          </div>
        </div>
      )}

      <form className="section-stack" onSubmit={(e) => void handleSubmit(e)}>
        <div className="two-col-grid">
          {/* Step 1: Dataset Source */}
          <div className="panel">
            <div className="panel-header">
              <div>
                <h3 className="panel-title">1. Evaluation Source</h3>
                <p className="panel-subtitle">
                  Choose synthetic KYC document generation or a registered dataset version.
                </p>
              </div>
            </div>
            <div className="form-grid">
              <label className="form-field" style={{ gridColumn: '1 / -1' }}>
                <span>Source Mode</span>
                <select
                  value={mode}
                  onChange={(e) => setMode(e.target.value as 'synthetic' | 'dataset')}
                >
                  <option value="synthetic">Synthetic KYC Document Generation</option>
                  <option value="dataset">Registered Dataset Version</option>
                </select>
              </label>

              {mode === 'dataset' && (
                <>
                  <label className="form-field">
                    <span>Dataset</span>
                    <select
                      value={selectedDatasetId}
                      onChange={(e) => setSelectedDatasetId(e.target.value)}
                    >
                      {datasets.length === 0 ? (
                        <option value="">No datasets available</option>
                      ) : (
                        datasets.map((d) => (
                          <option key={d.dataset_id} value={d.dataset_id}>
                            {d.name} ({d.sample_count} samples)
                          </option>
                        ))
                      )}
                    </select>
                  </label>
                  <label className="form-field">
                    <span>Version</span>
                    <select
                      value={selectedVersion}
                      onChange={(e) => setSelectedVersion(e.target.value)}
                    >
                      {versions.length === 0 ? (
                        <option value="">Latest</option>
                      ) : (
                        versions.map((v) => (
                          <option key={v.version_id} value={v.version_number}>
                            v{v.version_number} ({v.sample_count} samples)
                          </option>
                        ))
                      )}
                    </select>
                  </label>
                </>
              )}
            </div>
          </div>

          {/* Step 2: OCR Engine & Sampling */}
          <div className="panel">
            <div className="panel-header">
              <div>
                <h3 className="panel-title">2. OCR Engine & Sampling</h3>
                <p className="panel-subtitle">
                  Select an available OCR backend and deterministic seed.
                </p>
              </div>
            </div>
            <div className="form-grid">
              <label className="form-field" style={{ gridColumn: '1 / -1' }}>
                <span>OCR Engine</span>
                <select value={ocrModel} onChange={(e) => setOcrModel(e.target.value)}>
                  {engines.map((eng) => (
                    <option
                      key={eng.engine_id}
                      value={eng.engine_id}
                      disabled={!eng.available}
                    >
                      {eng.display_name}
                      {eng.version ? ` (${eng.version})` : ''}
                      {!eng.available
                        ? ` — Unavailable (${eng.unavailable_reason ?? 'not installed'})`
                        : ''}
                    </option>
                  ))}
                </select>
              </label>

              <label className="form-field">
                <span>Samples per Scenario</span>
                <input
                  type="number"
                  min={1}
                  max={500}
                  value={sampleCount}
                  onChange={(e) => setSampleCount(Number(e.target.value))}
                />
              </label>

              <label className="form-field">
                <span>Random Seed</span>
                <input
                  type="number"
                  value={seed}
                  onChange={(e) => setSeed(Number(e.target.value))}
                />
              </label>
            </div>
          </div>
        </div>

        {/* Step 3: Degradation Scenarios */}
        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">3. Degradation Scenarios</h3>
              <p className="panel-subtitle">
                Select which image perturbations to apply alongside the unmodified baseline.
              </p>
            </div>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setSelectedKeys(DEFAULT_SCENARIOS.map((s) => s.key))}
              >
                Select All
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setSelectedKeys(['original'])}
              >
                Baseline Only
              </button>
            </div>
          </div>

          <div className="scenario-grid">
            {DEFAULT_SCENARIOS.map((s) => {
              const checked = selectedKeys.includes(s.key);
              return (
                <label
                  key={s.key}
                  className={`scenario-option ${checked ? 'is-selected' : ''}`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleScenario(s.key)}
                  />
                  <div>
                    <div style={{ fontWeight: 600 }}>{s.label}</div>
                    <div style={{ fontSize: '0.82rem', color: 'var(--tb-text-secondary)' }}>
                      {s.description}
                    </div>
                  </div>
                </label>
              );
            })}
          </div>
        </div>

        {/* Step 4: Execute */}
        <div className="panel" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
          <div>
            <strong>Ready to execute</strong>
            <p style={{ color: 'var(--tb-text-secondary)', fontSize: '0.88rem' }}>
              Running {ocrModel} across {selectedKeys.length} scenario(s) × {sampleCount} sample(s)
              (seed {seed}). Results are persisted to SQLite.
            </p>
          </div>
          <button
            type="submit"
            className="btn btn-primary btn-lg"
            disabled={running || selectedKeys.length === 0}
          >
            {running ? 'Running Benchmark...' : 'Run Benchmark'}
          </button>
        </div>
      </form>
    </div>
  );
}
