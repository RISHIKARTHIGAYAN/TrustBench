import { useCallback, useEffect, useState } from 'react';
import { extractErrorMessage } from '../api/client';
import {
  archiveProject,
  createApiKey,
  createProject,
  createWorkspace,
  getUsageSummary,
  listApiKeys,
  listProjects,
  listUsageActivity,
  listWorkspaces,
  revokeApiKey,
  type ApiKeyItem,
  type ProjectItem,
  type UsageActivityItem,
  type UsageSummary,
  type WorkspaceItem,
} from '../api/saas';
import { MetricCard } from '../components/MetricCard';
import { EmptyState, ErrorState, LoadingState } from '../components/StatusStates';
import { fmtDate } from '../utils/format';

interface SaasWorkspaceSectionProps {
  activeWorkspaceId: string;
  userRole?: string;
  onSwitchWorkspace: (ws: WorkspaceItem) => void;
}

const ALL_SCOPES = [
  'ocr:read',
  'ocr:analyze',
  'datasets:read',
  'datasets:write',
  'experiments:read',
  'experiments:run',
  'reports:read',
];

export function SaasWorkspaceSection({
  activeWorkspaceId,
  userRole = 'admin',
  onSwitchWorkspace,
}: SaasWorkspaceSectionProps) {
  const isAdmin = userRole === 'admin' || userRole === 'owner';
  const [tab, setTab] = useState<'workspaces' | 'projects' | 'keys' | 'usage'>('workspaces');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [apiKeys, setApiKeys] = useState<ApiKeyItem[]>([]);
  const [usage, setUsage] = useState<UsageSummary | null>(null);
  const [activity, setActivity] = useState<UsageActivityItem[]>([]);

  // Forms
  const [wsName, setWsName] = useState('');
  const [projName, setProjName] = useState('');
  const [keyName, setKeyName] = useState('');
  const [selectedScopes, setSelectedScopes] = useState<string[]>(['experiments:read', 'datasets:read']);
  const [newRawKey, setNewRawKey] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [wsList, projList, keyList, usageSum, actList] = await Promise.all([
        listWorkspaces(),
        listProjects(activeWorkspaceId),
        listApiKeys(activeWorkspaceId),
        getUsageSummary(activeWorkspaceId),
        listUsageActivity(activeWorkspaceId),
      ]);
      setWorkspaces(wsList);
      setProjects(projList);
      setApiKeys(keyList);
      setUsage(usageSum);
      setActivity(actList);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [activeWorkspaceId]);

  useEffect(() => {
    let active = true;
    Promise.all([
      listWorkspaces(),
      listProjects(activeWorkspaceId),
      listApiKeys(activeWorkspaceId),
      getUsageSummary(activeWorkspaceId),
      listUsageActivity(activeWorkspaceId),
    ])
      .then(([wsList, projList, keyList, usageSum, actList]) => {
        if (!active) return;
        setWorkspaces(wsList);
        setProjects(projList);
        setApiKeys(keyList);
        setUsage(usageSum);
        setActivity(actList);
        setError(null);
      })
      .catch((err) => {
        if (active) setError(extractErrorMessage(err));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [activeWorkspaceId]);

  const handleCreateWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!wsName.trim()) return;
    try {
      const created = await createWorkspace(wsName.trim());
      setWsName('');
      await loadAll();
      onSwitchWorkspace(created);
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleCreateProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!projName.trim()) return;
    try {
      await createProject(projName.trim(), undefined, activeWorkspaceId);
      setProjName('');
      await loadAll();
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleCreateKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!keyName.trim() || selectedScopes.length === 0) return;
    try {
      const created = await createApiKey(keyName.trim(), selectedScopes, 90, activeWorkspaceId);
      setKeyName('');
      setNewRawKey(created.raw_key ?? null);
      await loadAll();
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  if (loading) return <LoadingState message="Loading workspace administration..." />;
  if (error) return <ErrorState message={error} onRetry={() => void loadAll()} />;

  return (
    <div className="section-stack">
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Workspace & Developer Platform</h2>
            <p className="panel-subtitle">
              Manage workspaces, projects, scoped API keys, and workspace usage analytics.
            </p>
          </div>
          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
            {(['workspaces', 'projects', ...(isAdmin ? ['keys'] as const : []), 'usage'] as const).map((t) => (
              <button
                key={t}
                type="button"
                className={`btn btn-sm ${tab === t ? 'btn-primary' : 'btn-secondary'}`}
                onClick={() => setTab(t)}
              >
                {t === 'workspaces'
                  ? 'Workspaces'
                  : t === 'projects'
                    ? 'Projects'
                    : t === 'keys'
                      ? 'API Keys'
                      : 'Usage Analytics'}
              </button>
            ))}
          </div>
        </div>
      </div>

      {tab === 'workspaces' && (
        <div className="two-col-grid">
          <div className="panel">
            <h3 className="panel-title" style={{ marginBottom: '12px' }}>
              Your Workspaces ({workspaces.length})
            </h3>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Role</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {workspaces.map((ws) => (
                    <tr
                      key={ws.workspace_id}
                      className={ws.workspace_id === activeWorkspaceId ? 'row-selected' : ''}
                    >
                      <td>
                        <strong>{ws.name}</strong>
                        <div className="mono-sub">{ws.workspace_id}</div>
                      </td>
                      <td>
                        <span className="badge badge-accent">{ws.role}</span>
                      </td>
                      <td>
                        {ws.workspace_id === activeWorkspaceId ? (
                          <span className="badge badge-good">Active</span>
                        ) : (
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={() => onSwitchWorkspace(ws)}
                          >
                            Switch
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <form className="panel" onSubmit={(e) => void handleCreateWorkspace(e)}>
            <h3 className="panel-title" style={{ marginBottom: '12px' }}>
              Create Workspace
            </h3>
            <label className="form-field">
              <span>Workspace Name</span>
              <input
                type="text"
                value={wsName}
                onChange={(e) => setWsName(e.target.value)}
                placeholder="e.g. KYC Production Eval"
                required
              />
            </label>
            <button type="submit" className="btn btn-primary" style={{ marginTop: '12px' }}>
              Create & Switch
            </button>
          </form>
        </div>
      )}

      {tab === 'projects' && (
        <div className="two-col-grid">
          <div className="panel">
            <h3 className="panel-title" style={{ marginBottom: '12px' }}>
              Projects ({projects.length})
            </h3>
            {projects.length === 0 ? (
              <EmptyState
                title="No projects yet"
                description="Create a project to organize related datasets and benchmarks."
              />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Project</th>
                      <th>Status</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {projects.map((p) => (
                      <tr key={p.project_id}>
                        <td>
                          <strong>{p.name}</strong>
                          <div className="mono-sub">{p.project_id}</div>
                        </td>
                        <td>
                          <span className={`badge ${p.status === 'active' ? 'badge-good' : 'badge-bad'}`}>
                            {p.status}
                          </span>
                        </td>
                        <td>
                          {p.status === 'active' && (
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => void archiveProject(p.project_id, activeWorkspaceId).then(loadAll)}
                            >
                              Archive
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <form className="panel" onSubmit={(e) => void handleCreateProject(e)}>
            <h3 className="panel-title" style={{ marginBottom: '12px' }}>
              Create Project
            </h3>
            <label className="form-field">
              <span>Project Name</span>
              <input
                type="text"
                value={projName}
                onChange={(e) => setProjName(e.target.value)}
                placeholder="e.g. Passport OCR Q4"
                required
              />
            </label>
            <button type="submit" className="btn btn-primary" style={{ marginTop: '12px' }}>
              Create Project
            </button>
          </form>
        </div>
      )}

      {tab === 'keys' && (
        <div className="section-stack">
          {newRawKey && (
            <div className="state-box" role="status">
              <div className="state-copy">
                <strong>Copy your new API key now — it will not be shown again:</strong>
                <pre className="code-block">{newRawKey}</pre>
              </div>
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setNewRawKey(null)}
              >
                Dismiss
              </button>
            </div>
          )}

          <div className="two-col-grid">
            <div className="panel">
              <h3 className="panel-title" style={{ marginBottom: '12px' }}>
                API Keys ({apiKeys.length})
              </h3>
              {apiKeys.length === 0 ? (
                <EmptyState
                  title="No API keys"
                  description="Create a scoped API key for programmatic OCR and benchmark access."
                />
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Name</th>
                        <th>Prefix</th>
                        <th>Status</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {apiKeys.map((k) => (
                        <tr key={k.key_id}>
                          <td>
                            <strong>{k.name}</strong>
                            <div className="mono-sub">{k.scopes.join(', ')}</div>
                          </td>
                          <td className="mono">{k.key_prefix}…</td>
                          <td>
                            <span className={`badge ${k.status === 'active' ? 'badge-good' : 'badge-bad'}`}>
                              {k.status}
                            </span>
                          </td>
                          <td>
                            {k.status === 'active' && (
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                onClick={() => void revokeApiKey(k.key_id, activeWorkspaceId).then(loadAll)}
                              >
                                Revoke
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <form className="panel" onSubmit={(e) => void handleCreateKey(e)}>
              <h3 className="panel-title" style={{ marginBottom: '12px' }}>
                Create API Key
              </h3>
              <label className="form-field">
                <span>Key Name</span>
                <input
                  type="text"
                  value={keyName}
                  onChange={(e) => setKeyName(e.target.value)}
                  placeholder="e.g. CI Benchmark Runner"
                  required
                />
              </label>
              <div style={{ marginTop: '12px', display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                {ALL_SCOPES.map((scope) => {
                  const checked = selectedScopes.includes(scope);
                  return (
                    <label key={scope} className="badge badge-accent" style={{ cursor: 'pointer' }}>
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          setSelectedScopes((prev) =>
                            prev.includes(scope) ? prev.filter((s) => s !== scope) : [...prev, scope],
                          )
                        }
                        style={{ marginRight: '6px' }}
                      />
                      {scope}
                    </label>
                  );
                })}
              </div>
              <button type="submit" className="btn btn-primary" style={{ marginTop: '14px' }}>
                Generate API Key
              </button>
            </form>
          </div>
        </div>
      )}

      {tab === 'usage' && usage && (
        <div className="section-stack">
          <div className="kpi-grid-4">
            <MetricCard label="Experiments" value={String(usage.total_experiments)} subtitle="Workspace total" />
            <MetricCard label="Datasets" value={String(usage.total_datasets)} subtitle="Active corpora" />
            <MetricCard label="Samples Evaluated" value={String(usage.total_samples_evaluated)} subtitle="Across all runs" />
            <MetricCard label="Active API Keys" value={String(usage.active_api_keys)} subtitle={`${usage.active_projects} active projects`} />
          </div>

          <div className="panel">
            <h3 className="panel-title" style={{ marginBottom: '12px' }}>
              Recent Workspace Activity ({activity.length})
            </h3>
            {activity.length === 0 ? (
              <div className="empty-inline">No usage events recorded yet.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Event</th>
                      <th>Resource</th>
                      <th>Timestamp</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activity.map((ev) => (
                      <tr key={ev.event_id}>
                        <td>
                          <span className="badge badge-accent">{ev.event_type}</span>
                        </td>
                        <td className="mono">{ev.resource_id ?? '—'}</td>
                        <td className="mono-sub">{fmtDate(ev.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
