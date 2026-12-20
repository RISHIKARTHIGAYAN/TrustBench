import { useCallback, useEffect, useState } from 'react';
import { logoutUser, refreshSession } from './api/auth';
import {
  API_BASE_URL,
  extractErrorMessage,
  getExperiment,
  getExperimentResults,
  listExperiments,
  setAccessToken,
  setActiveWorkspaceId,
  setOnUnauthorized,
} from './api/client';
import { AccountModal } from './components/AccountModal';
import { AuthScreen } from './components/AuthScreen';
import { LoadingState } from './components/StatusStates';
import { DatasetsSection } from './sections/DatasetsSection';
import { ExperimentDetailsSection } from './sections/ExperimentDetailsSection';
import { ExperimentHistorySection } from './sections/ExperimentHistorySection';
import { FieldAnalysisSection } from './sections/FieldAnalysisSection';
import { OverviewSection } from './sections/OverviewSection';
import { RunBenchmarkSection } from './sections/RunBenchmarkSection';
import { SaasWorkspaceSection } from './sections/SaasWorkspaceSection';
import { ScenarioAnalysisSection } from './sections/ScenarioAnalysisSection';
import type { UserProfile } from './types/auth';
import type {
  ExperimentDetailResponse,
  ExperimentResultItem,
  ExperimentSummaryResponse,
} from './types/experiments';
import { classifyBenchmark } from './utils/format';
import './App.css';

type NavKey =
  | 'overview'
  | 'datasets'
  | 'run'
  | 'scenarios'
  | 'fields'
  | 'history'
  | 'details'
  | 'saas';

const NAV_GROUPS: Array<{
  label: string;
  items: Array<{ key: NavKey; label: string }>;
}> = [
  {
    label: 'Workspace',
    items: [
      { key: 'overview', label: 'Overview' },
      { key: 'datasets', label: 'Datasets' },
      { key: 'run', label: 'Run Benchmark' },
      { key: 'saas', label: 'Workspaces & API' },
    ],
  },
  {
    label: 'Analysis',
    items: [
      { key: 'scenarios', label: 'Scenario Analysis' },
      { key: 'fields', label: 'Field Analysis' },
    ],
  },
  {
    label: 'Records',
    items: [
      { key: 'history', label: 'Experiment History' },
      { key: 'details', label: 'Experiment Details' },
    ],
  },
];

const NAV_ITEMS = NAV_GROUPS.flatMap((group) => group.items);

const NAV_ICONS: Record<NavKey, string> = {
  overview: 'M3 12l2-2m0 0l7-7 7 7M5 10v10h4v-6h6v6h4V10',
  datasets:
    'M4 7c0-1.66 3.58-3 8-3s8 1.34 8 3-3.58 3-8 3-8-1.34-8-3zm0 5c0 1.66 3.58 3 8 3s8-1.34 8-3M4 7v10c0 1.66 3.58 3 8 3s8-1.34 8-3V7',
  run: 'M14.752 11.168l-6.518-3.76A1 1 0 007 8.276v7.448a1 1 0 001.234.868l6.518-3.76a1 1 0 000-1.664z',
  scenarios: 'M9 19v-6m4 6V5m4 14v-9',
  fields: 'M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5h6',
  history: 'M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z',
  details:
    'M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586L17 7.414V19a2 2 0 01-2 2z',
  saas: 'M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4',
};

function ShieldMark() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 3l7 3v5c0 4.4-2.9 7.9-7 10-4.1-2.1-7-5.6-7-10V6l7-3z" />
      <path d="M9.4 12.2l1.9 1.9 3.5-3.7" />
    </svg>
  );
}

function ServerIcon() {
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
      <rect x="3.5" y="4.5" width="17" height="6" rx="1.5" />
      <rect x="3.5" y="13.5" width="17" height="6" rx="1.5" />
      <path d="M7 7.5h.01M7 16.5h.01" />
    </svg>
  );
}

function ShieldBadgeIcon() {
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

function MenuIcon() {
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
      <path d="M4 7h16M4 12h16M4 17h16" />
    </svg>
  );
}

export function App() {
  const [authChecking, setAuthChecking] = useState(true);
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [sessionExpiredMsg, setSessionExpiredMsg] = useState<string | null>(null);
  const [showAccountModal, setShowAccountModal] = useState(false);

  const [activeNav, setActiveNav] = useState<NavKey>('overview');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [experiments, setExperiments] = useState<ExperimentSummaryResponse[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedExp, setSelectedExp] = useState<ExperimentDetailResponse | null>(null);
  const [selectedResults, setSelectedResults] = useState<ExperimentResultItem[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const loadExperiments = useCallback(async () => {
    setListLoading(true);
    setListError(null);
    try {
      const data = await listExperiments(50);
      setExperiments(data);
      if (data.length > 0) {
        setSelectedId((prev) => prev ?? data[0].experiment_id);
      }
    } catch (err) {
      setListError(extractErrorMessage(err));
    } finally {
      setListLoading(false);
    }
  }, []);

  const loadDetail = useCallback(async (experimentId: string) => {
    setDetailLoading(true);
    setDetailError(null);
    try {
      const [exp, res] = await Promise.all([
        getExperiment(experimentId),
        getExperimentResults(experimentId),
      ]);
      setSelectedExp(exp);
      setSelectedResults(res);
    } catch (err) {
      setDetailError(extractErrorMessage(err));
    } finally {
      setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    setOnUnauthorized(() => {
      setCurrentUser(null);
      setSessionExpiredMsg('Your session expired. Please sign in again.');
    });
    let active = true;
    refreshSession()
      .then((res) => {
        if (active) setCurrentUser(res.user);
      })
      .catch(() => {
        if (active) setAccessToken(null);
      })
      .finally(() => {
        if (active) setAuthChecking(false);
      });
    return () => {
      active = false;
      setOnUnauthorized(null);
    };
  }, []);

  useEffect(() => {
    if (!currentUser) return;
    let cancelled = false;
    listExperiments(50)
      .then((data) => {
        if (cancelled) return;
        setExperiments(data);
        setListError(null);
        if (data.length > 0) {
          const preferred =
            data.find((e) => classifyBenchmark(e.sample_count) === 'Full benchmark') ??
            data.find((e) => classifyBenchmark(e.sample_count) === 'Custom benchmark') ??
            data[0];
          setSelectedId((prev) => prev ?? preferred.experiment_id);
        }
      })
      .catch((err) => {
        if (!cancelled) setListError(extractErrorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setListLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [currentUser]);

  useEffect(() => {
    if (!selectedId) return;
    let cancelled = false;
    Promise.all([getExperiment(selectedId), getExperimentResults(selectedId)])
      .then(([exp, res]) => {
        if (cancelled) return;
        setSelectedExp(exp);
        setSelectedResults(res);
        setDetailError(null);
      })
      .catch((err) => {
        if (!cancelled) setDetailError(extractErrorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  useEffect(() => {
    if (!mobileNavOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileNavOpen(false);
    };
    document.addEventListener('keydown', onKeyDown);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.body.style.overflow = previousOverflow;
    };
  }, [mobileNavOpen]);

  const handleSelectExperiment = (experimentId: string) => {
    setSelectedId(experimentId);
    setActiveNav('details');
  };

  const handleRunCompleted = (exp: ExperimentDetailResponse) => {
    setSelectedId(exp.experiment_id);
    setSelectedExp(exp);
    void loadExperiments();
    void loadDetail(exp.experiment_id);
    setActiveNav('details');
  };

  const handleNavigate = (key: NavKey) => {
    setActiveNav(key);
    setMobileNavOpen(false);
  };

  const activeLabel = NAV_ITEMS.find((item) => item.key === activeNav)?.label ?? 'Overview';

  const handleLogout = async () => {
    await logoutUser();
    setCurrentUser(null);
    setExperiments([]);
    setSelectedId(null);
    setSelectedExp(null);
    setSelectedResults([]);
  };

  if (authChecking) {
    return (
      <div style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <LoadingState message="Restoring workspace session..." />
      </div>
    );
  }

  if (!currentUser) {
    return (
      <AuthScreen
        sessionExpiredMessage={sessionExpiredMsg}
        onAuthenticated={(user) => {
          setSessionExpiredMsg(null);
          setCurrentUser(user);
        }}
      />
    );
  }

  return (
    <div className={`app-shell ${sidebarCollapsed ? 'is-collapsed' : ''}`}>
      {mobileNavOpen && (
        <button
          type="button"
          className="sidebar-scrim"
          aria-label="Close navigation"
          onClick={() => setMobileNavOpen(false)}
        />
      )}

      <aside
        id="app-sidebar"
        className={`sidebar ${mobileNavOpen ? 'is-open' : ''}`}
        aria-label="TrustBench navigation"
      >
        <div className="sidebar-header-row">
          <div className="brand">
            <span className="brand-mark">
              <ShieldMark />
            </span>
            <div className="brand-text">
              <div className="brand-title">TrustBench</div>
              <div className="brand-sub">Document AI Reliability</div>
            </div>
          </div>
          <button
            type="button"
            className="sidebar-toggle"
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            onClick={() => setSidebarCollapsed((collapsed) => !collapsed)}
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.9"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d={sidebarCollapsed ? 'M9 18l6-6-6-6' : 'M15 18l-6-6 6-6'} />
            </svg>
          </button>
        </div>

        <nav className="nav-list" aria-label="Dashboard sections">
          {NAV_GROUPS.map((group) => (
            <div className="nav-group" key={group.label}>
              <div className="nav-group-label">{group.label}</div>
              {group.items.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  title={item.label}
                  className={`nav-item ${activeNav === item.key ? 'active' : ''}`}
                  aria-current={activeNav === item.key ? 'page' : undefined}
                  onClick={() => handleNavigate(item.key)}
                >
                  <svg
                    className="nav-icon"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.8"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <path d={NAV_ICONS[item.key]} />
                  </svg>
                  <span className="nav-label">{item.label}</span>
                </button>
              ))}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="api-chip" title={API_BASE_URL}>
            <span className="api-icon">
              <ServerIcon />
            </span>
            <div className="api-meta">
              <div className="api-label">API endpoint</div>
              <div className="api-url">{API_BASE_URL}</div>
            </div>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="menu-button"
              aria-label="Open navigation"
              aria-controls="app-sidebar"
              aria-expanded={mobileNavOpen}
              onClick={() => setMobileNavOpen(true)}
            >
              <MenuIcon />
            </button>
            <div className="topbar-context">
              <div className="topbar-eyebrow">
                <span>TrustBench</span>
                <span className="sep">/</span>
                <span>{activeLabel}</span>
              </div>
              <h1 className="page-title">{activeLabel}</h1>
              <p className="page-subtitle">
                Synthetic KYC document evaluation · No real customer PII
              </p>
            </div>
          </div>

          <div className="topbar-actions">
            <span className="topbar-badge">
              <ShieldBadgeIcon />
              Synthetic data only
            </span>
            {experiments.length > 0 && (
              <label className="experiment-picker">
                <span>Active experiment</span>
                <select
                  value={selectedId ?? ''}
                  onChange={(event) => setSelectedId(event.target.value)}
                >
                  {experiments.map((exp) => (
                    <option key={exp.experiment_id} value={exp.experiment_id}>
                      {exp.experiment_id.slice(0, 8)} · {exp.ocr_model} (n={exp.sample_count})
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
        </header>

        <div className="content-body">
          <div className="content-inner">
            {activeNav === 'overview' && (
              <OverviewSection
                experiments={experiments}
                loading={listLoading}
                error={listError}
                onRetry={() => void loadExperiments()}
                onNavigateRun={() => handleNavigate('run')}
                onSelectExperiment={handleSelectExperiment}
              />
            )}
            {activeNav === 'datasets' && <DatasetsSection />}
            {activeNav === 'run' && <RunBenchmarkSection onCompleted={handleRunCompleted} />}
            {activeNav === 'scenarios' && (
              <ScenarioAnalysisSection
                experiment={selectedExp}
                loading={detailLoading}
                error={detailError}
                onRetry={() => selectedId && void loadDetail(selectedId)}
              />
            )}
            {activeNav === 'fields' && (
              <FieldAnalysisSection
                experiment={selectedExp}
                loading={detailLoading}
                error={detailError}
                onRetry={() => selectedId && void loadDetail(selectedId)}
              />
            )}
            {activeNav === 'history' && (
              <ExperimentHistorySection
                experiments={experiments}
                loading={listLoading}
                error={listError}
                onRetry={() => void loadExperiments()}
                onSelectExperiment={handleSelectExperiment}
              />
            )}
            {activeNav === 'details' && (
              <ExperimentDetailsSection
                experiment={selectedExp}
                results={selectedResults}
                loading={detailLoading}
                error={detailError}
                onRetry={() => selectedId && void loadDetail(selectedId)}
              />
            )}
            {activeNav === 'saas' && (
              <SaasWorkspaceSection
                activeWorkspaceId={currentUser.workspace_id}
                userRole={currentUser.role ?? 'viewer'}
                onSwitchWorkspace={(ws) => {
                  setActiveWorkspaceId(ws.workspace_id);
                  setCurrentUser((prev) =>
                    prev
                      ? { ...prev, workspace_id: ws.workspace_id, workspace_name: ws.name, role: ws.role }
                      : prev,
                  );
                  setExperiments([]);
                  setSelectedId(null);
                  setSelectedExp(null);
                  setSelectedResults([]);
                  void loadExperiments();
                }}
              />
            )}
          </div>
        </div>
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            padding: '12px 24px',
            borderTop: '1px solid var(--tb-line)',
            fontSize: '0.84rem',
            color: 'var(--tb-text-secondary)',
            flexWrap: 'wrap',
            gap: '10px',
          }}
        >
          <span>
            Workspace: <strong>{currentUser.workspace_name}</strong>{' '}
            <span className="badge badge-accent" style={{ marginLeft: '6px' }}>
              {(currentUser.role ?? 'admin').toUpperCase()}
            </span>{' '}
            · Signed in as <strong>{currentUser.full_name}</strong> ({currentUser.email})
          </span>
          <div style={{ display: 'flex', gap: '8px' }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setShowAccountModal(true)}
            >
              Account Settings
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => void handleLogout()}
            >
              Sign Out
            </button>
          </div>
        </div>
      </main>
      {showAccountModal && (
        <AccountModal
          user={currentUser}
          onClose={() => setShowAccountModal(false)}
          onPasswordChanged={() => {
            setShowAccountModal(false);
            void handleLogout();
          }}
        />
      )}
    </div>
  );
}

export default App;
