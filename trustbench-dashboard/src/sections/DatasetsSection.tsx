import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  addDatasetSamples,
  createDataset,
  exportDatasetVersion,
  extractErrorMessage,
  listDatasets,
  listDatasetSamples,
  listDatasetVersions,
} from '../api/client';
import { MetricCard } from '../components/MetricCard';
import { EmptyState, ErrorState, LoadingState } from '../components/StatusStates';
import type { Dataset, DatasetSample, DatasetVersion } from '../types/experiments';
import { fmtDate } from '../utils/format';

type SortKey = 'updated_desc' | 'name_asc' | 'samples_desc';

export function DatasetsSection() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const [selectedDataset, setSelectedDataset] = useState<Dataset | null>(null);
  const [versions, setVersions] = useState<DatasetVersion[]>([]);
  const [selectedVersion, setSelectedVersion] = useState<string>('');
  const [samples, setSamples] = useState<DatasetSample[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);

  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('ALL');
  const [sortBy, setSortBy] = useState<SortKey>('updated_desc');

  // Create dataset form
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newId, setNewId] = useState('');
  const [newName, setNewName] = useState('');
  const [newCategory, setNewCategory] = useState('kyc');
  const [newDesc, setNewDesc] = useState('');
  const [creating, setCreating] = useState(false);

  // Upload samples form
  const [uploadVersion, setUploadVersion] = useState('');
  const [uploadJson, setUploadJson] = useState('');
  const [uploading, setUploading] = useState(false);
  const [exporting, setExporting] = useState(false);

  const fetchDatasets = useCallback(async (preferredId?: string) => {
    setLoading(true);
    setError(null);
    try {
      const data = await listDatasets(50);
      setDatasets(data);
      setSelectedDataset((prev) => {
        if (preferredId) {
          return data.find((d) => d.dataset_id === preferredId) ?? data[0] ?? null;
        }
        if (prev) {
          return data.find((d) => d.dataset_id === prev.dataset_id) ?? data[0] ?? null;
        }
        return data[0] ?? null;
      });
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    listDatasets(50)
      .then((data) => {
        if (!active) return;
        setDatasets(data);
        setSelectedDataset((prev) => prev ?? data[0] ?? null);
      })
      .catch((err) => {
        if (!active) return;
        setError(extractErrorMessage(err));
      })
      .finally(() => {
        if (!active) return;
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedDataset) return;
    let cancelled = false;
    listDatasetVersions(selectedDataset.dataset_id)
      .then((vers) => {
        if (cancelled) return;
        setVersions(vers);
        const ver = vers[0]?.version_number ?? selectedDataset.current_version;
        setSelectedVersion(ver);
        setUploadVersion(ver);
        return listDatasetSamples(selectedDataset.dataset_id, ver);
      })
      .then((samps) => {
        if (!cancelled && samps) setSamples(samps);
      })
      .catch((err) => {
        if (!cancelled) setFeedback({ type: 'error', text: extractErrorMessage(err) });
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedDataset]);

  const handleVersionChange = async (ver: string) => {
    if (!selectedDataset) return;
    setSelectedVersion(ver);
    setDetailLoading(true);
    setFeedback(null);
    try {
      const samps = await listDatasetSamples(selectedDataset.dataset_id, ver);
      setSamples(samps);
    } catch (err) {
      setFeedback({ type: 'error', text: extractErrorMessage(err) });
    } finally {
      setDetailLoading(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmedId = newId.trim();
    const trimmedName = newName.trim();
    if (!trimmedId || !trimmedName) {
      setFeedback({ type: 'error', text: 'Dataset ID and Name are required.' });
      return;
    }
    if (!/^[a-zA-Z0-9_-]+$/.test(trimmedId)) {
      setFeedback({
        type: 'error',
        text: 'Dataset ID may only contain letters, numbers, hyphens, and underscores.',
      });
      return;
    }
    setCreating(true);
    setFeedback(null);
    try {
      const created = await createDataset({
        dataset_id: trimmedId,
        name: trimmedName,
        category: newCategory,
        description: newDesc.trim() || undefined,
      });
      setNewId('');
      setNewName('');
      setNewDesc('');
      setShowCreateForm(false);
      setFeedback({ type: 'success', text: `Dataset "${created.name}" created.` });
      await fetchDatasets(created.dataset_id);
    } catch (err) {
      setFeedback({ type: 'error', text: extractErrorMessage(err) });
    } finally {
      setCreating(false);
    }
  };

  const handleUploadSamples = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDataset) return;
    if (!uploadVersion.trim()) {
      setFeedback({ type: 'error', text: 'Target version number is required.' });
      return;
    }
    let parsed: Array<Record<string, unknown>>;
    try {
      const raw = JSON.parse(uploadJson);
      if (!Array.isArray(raw) || raw.length === 0) {
        setFeedback({ type: 'error', text: 'Samples payload must be a non-empty JSON array.' });
        return;
      }
      parsed = raw;
    } catch {
      setFeedback({ type: 'error', text: 'Invalid JSON. Provide an array of sample objects.' });
      return;
    }

    setUploading(true);
    setFeedback(null);
    try {
      await addDatasetSamples(selectedDataset.dataset_id, uploadVersion.trim(), parsed);
      setUploadJson('');
      setFeedback({
        type: 'success',
        text: `Added ${parsed.length} sample(s) to ${selectedDataset.dataset_id} v${uploadVersion.trim()}.`,
      });
      await fetchDatasets(selectedDataset.dataset_id);
      const samps = await listDatasetSamples(selectedDataset.dataset_id, uploadVersion.trim());
      setSamples(samps);
      setSelectedVersion(uploadVersion.trim());
    } catch (err) {
      setFeedback({ type: 'error', text: extractErrorMessage(err) });
    } finally {
      setUploading(false);
    }
  };

  const handleExport = async () => {
    if (!selectedDataset || !selectedVersion) return;
    setExporting(true);
    setFeedback(null);
    try {
      const result = await exportDatasetVersion(selectedDataset.dataset_id, selectedVersion);
      const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${selectedDataset.dataset_id}-v${selectedVersion}.json`;
      a.click();
      URL.revokeObjectURL(url);
      setFeedback({
        type: 'success',
        text: `Exported ${selectedDataset.dataset_id} v${selectedVersion}.`,
      });
    } catch (err) {
      setFeedback({ type: 'error', text: extractErrorMessage(err) });
    } finally {
      setExporting(false);
    }
  };

  const categories = useMemo(
    () => Array.from(new Set(datasets.map((d) => d.category))).sort(),
    [datasets],
  );

  const filteredDatasets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return datasets
      .filter((d) => {
        if (categoryFilter !== 'ALL' && d.category !== categoryFilter) return false;
        if (!q) return true;
        return (
          d.dataset_id.toLowerCase().includes(q) ||
          d.name.toLowerCase().includes(q) ||
          d.category.toLowerCase().includes(q)
        );
      })
      .sort((a, b) => {
        if (sortBy === 'name_asc') return a.name.localeCompare(b.name);
        if (sortBy === 'samples_desc') return b.sample_count - a.sample_count;
        return new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime();
      });
  }, [datasets, searchQuery, categoryFilter, sortBy]);

  const totalSamples = useMemo(
    () => datasets.reduce((acc, d) => acc + d.sample_count, 0),
    [datasets],
  );

  const activeVersionObj = versions.find((v) => v.version_number === selectedVersion);

  if (loading) return <LoadingState message="Loading datasets..." />;
  if (error) return <ErrorState message={error} onRetry={() => void fetchDatasets()} />;

  return (
    <div className="section-stack">
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Dataset Management</h2>
            <p className="panel-subtitle">
              Inspect versioned document datasets, provenance metadata, and ground-truth samples.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setShowCreateForm((v) => !v)}
          >
            {showCreateForm ? 'Close Form' : '+ New Dataset'}
          </button>
        </div>

        <div className="kpi-grid-4">
          <MetricCard
            label="Registered Datasets"
            value={String(datasets.length)}
            subtitle="Versioned evaluation corpora"
          />
          <MetricCard
            label="Total Samples"
            value={String(totalSamples)}
            subtitle="Across all active datasets"
          />
          <MetricCard
            label="Selected Dataset"
            value={selectedDataset ? selectedDataset.dataset_id : '—'}
            subtitle={selectedDataset ? `Category: ${selectedDataset.category}` : 'None selected'}
          />
          <MetricCard
            label="Active Version"
            value={selectedVersion ? `v${selectedVersion}` : '—'}
            subtitle={
              activeVersionObj
                ? `${activeVersionObj.sample_count} samples`
                : 'Select a dataset version'
            }
          />
        </div>
      </div>

      {feedback && (
        <div
          className={`state-box ${feedback.type === 'error' ? 'state-error' : ''}`}
          role={feedback.type === 'error' ? 'alert' : 'status'}
        >
          <div className="state-copy">
            <strong>{feedback.type === 'error' ? 'Action failed' : 'Success'}</strong>
            <p>{feedback.text}</p>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => setFeedback(null)}
          >
            Dismiss
          </button>
        </div>
      )}

      {showCreateForm && (
        <form className="panel" onSubmit={(e) => void handleCreate(e)}>
          <div className="panel-header">
            <div>
              <h3 className="panel-title">Create New Dataset</h3>
              <p className="panel-subtitle">
                Register a new dataset container. Samples can be added to a version afterward.
              </p>
            </div>
          </div>
          <div className="form-grid">
            <label className="form-field">
              <span>Dataset ID *</span>
              <input
                type="text"
                value={newId}
                onChange={(e) => setNewId(e.target.value)}
                placeholder="e.g. kyc_id_v2"
                required
              />
            </label>
            <label className="form-field">
              <span>Display Name *</span>
              <input
                type="text"
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g. KYC Identity Documents v2"
                required
              />
            </label>
            <label className="form-field">
              <span>Category</span>
              <select value={newCategory} onChange={(e) => setNewCategory(e.target.value)}>
                <option value="kyc">kyc</option>
                <option value="synthetic">synthetic</option>
                <option value="invoice">invoice</option>
                <option value="receipt">receipt</option>
                <option value="other">other</option>
              </select>
            </label>
            <label className="form-field" style={{ gridColumn: '1 / -1' }}>
              <span>Description</span>
              <input
                type="text"
                value={newDesc}
                onChange={(e) => setNewDesc(e.target.value)}
                placeholder="Optional provenance or collection notes"
              />
            </label>
          </div>
          <div style={{ display: 'flex', gap: '10px', marginTop: '14px' }}>
            <button type="submit" className="btn btn-primary" disabled={creating}>
              {creating ? 'Creating...' : 'Create Dataset'}
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setShowCreateForm(false)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {datasets.length === 0 ? (
        <EmptyState
          title="No datasets found"
          description="Create a dataset to begin organizing document samples and running benchmarks."
          actionLabel="Create Dataset"
          onAction={() => setShowCreateForm(true)}
        />
      ) : (
        <div className="two-col-grid">
          {/* Left: Dataset list */}
          <div className="panel">
            <div className="panel-header">
              <div>
                <h3 className="panel-title">Datasets ({filteredDatasets.length})</h3>
                <p className="panel-subtitle">Select a dataset to inspect versions and samples.</p>
              </div>
            </div>

            <div className="filter-bar">
              <input
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search ID, name, category..."
                aria-label="Search datasets"
              />
              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                aria-label="Filter by category"
              >
                <option value="ALL">All categories</option>
                {categories.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as SortKey)}
                aria-label="Sort datasets"
              >
                <option value="updated_desc">Recently updated</option>
                <option value="name_asc">Name (A–Z)</option>
                <option value="samples_desc">Most samples</option>
              </select>
            </div>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Dataset</th>
                    <th>Category</th>
                    <th>Version</th>
                    <th>Samples</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredDatasets.map((d) => {
                    const isSelected = selectedDataset?.dataset_id === d.dataset_id;
                    return (
                      <tr
                        key={d.dataset_id}
                        className={isSelected ? 'row-selected' : ''}
                        onClick={() => setSelectedDataset(d)}
                        style={{ cursor: 'pointer' }}
                      >
                        <td>
                          <strong>{d.name}</strong>
                          <div className="mono-sub">{d.dataset_id}</div>
                        </td>
                        <td>
                          <span className="badge badge-accent">{d.category}</span>
                        </td>
                        <td className="mono">v{d.current_version}</td>
                        <td>{d.sample_count}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Right: Selected dataset & version details */}
          {selectedDataset && (
            <div className="section-stack">
              <div className="panel">
                <div className="panel-header">
                  <div>
                    <h3 className="panel-title">{selectedDataset.name}</h3>
                    <p className="panel-subtitle">
                      ID: <code>{selectedDataset.dataset_id}</code> · Updated{' '}
                      {fmtDate(selectedDataset.updated_at)}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => void handleExport()}
                    disabled={exporting || !selectedVersion}
                  >
                    {exporting ? 'Exporting...' : 'Export Version JSON'}
                  </button>
                </div>

                {selectedDataset.description && (
                  <p style={{ color: 'var(--tb-text-secondary)', marginBottom: '12px' }}>
                    {selectedDataset.description}
                  </p>
                )}

                <div className="filter-bar" style={{ marginBottom: '12px' }}>
                  <label className="form-field" style={{ flex: 1 }}>
                    <span>Version</span>
                    <select
                      value={selectedVersion}
                      onChange={(e) => void handleVersionChange(e.target.value)}
                    >
                      {versions.length === 0 ? (
                        <option value={selectedDataset.current_version}>
                          v{selectedDataset.current_version}
                        </option>
                      ) : (
                        versions.map((v) => (
                          <option key={v.version_id} value={v.version_number}>
                            v{v.version_number} ({v.sample_count} samples)
                          </option>
                        ))
                      )}
                    </select>
                  </label>
                </div>

                {activeVersionObj && (
                  <div className="meta-strip">
                    <span>
                      <strong>Hash:</strong>{' '}
                      <code>{activeVersionObj.content_hash?.slice(0, 12) ?? '—'}</code>
                    </span>
                    <span>
                      <strong>Created:</strong> {fmtDate(activeVersionObj.created_at)}
                    </span>
                    {activeVersionObj.version_notes && (
                      <span>
                        <strong>Notes:</strong> {activeVersionObj.version_notes}
                      </span>
                    )}
                  </div>
                )}

                <h4 style={{ marginTop: '16px', marginBottom: '8px' }}>
                  Samples ({samples.length})
                </h4>
                {detailLoading ? (
                  <LoadingState message="Loading samples..." />
                ) : samples.length === 0 ? (
                  <div className="empty-inline">
                    No samples recorded in v{selectedVersion}. Add samples below.
                  </div>
                ) : (
                  <div className="table-wrap" style={{ maxHeight: '280px', overflowY: 'auto' }}>
                    <table>
                      <thead>
                        <tr>
                          <th>Sample ID</th>
                          <th>Image Reference</th>
                          <th>Ground Truth Fields</th>
                        </tr>
                      </thead>
                      <tbody>
                        {samples.slice(0, 50).map((s) => (
                          <tr key={s.sample_id}>
                            <td className="mono">{s.sample_id}</td>
                            <td className="mono-sub">{s.image_reference ?? '—'}</td>
                            <td className="mono-sub">
                              {s.ground_truth_fields_json ? 'Present' : '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <form className="panel" onSubmit={(e) => void handleUploadSamples(e)}>
                <div className="panel-header">
                  <div>
                    <h3 className="panel-title">Add Samples to Version</h3>
                    <p className="panel-subtitle">
                      Paste a JSON array of sample objects to append to a dataset version.
                    </p>
                  </div>
                </div>
                <div className="form-grid">
                  <label className="form-field">
                    <span>Target Version *</span>
                    <input
                      type="text"
                      value={uploadVersion}
                      onChange={(e) => setUploadVersion(e.target.value)}
                      placeholder="e.g. 1.0.0"
                      required
                    />
                  </label>
                  <label className="form-field" style={{ gridColumn: '1 / -1' }}>
                    <span>Samples JSON Array *</span>
                    <textarea
                      rows={4}
                      value={uploadJson}
                      onChange={(e) => setUploadJson(e.target.value)}
                      placeholder='[{"sample_id": "doc_001", "ground_truth_fields": {"full_name": "Jane Doe"}}]'
                      required
                    />
                  </label>
                </div>
                <button
                  type="submit"
                  className="btn btn-primary"
                  style={{ marginTop: '12px' }}
                  disabled={uploading}
                >
                  {uploading ? 'Uploading...' : 'Upload Samples'}
                </button>
              </form>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
