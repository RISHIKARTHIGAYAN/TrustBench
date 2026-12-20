import axios from 'axios';
import type {
  Dataset,
  DatasetCreateRequest,
  DatasetSample,
  DatasetVersion,
  ExperimentCompareResponse,
  ExperimentDetailResponse,
  ExperimentResultItem,
  ExperimentRunRequest,
  ExperimentSummaryResponse,
  OCREngineInfo,
} from '../types/experiments';

export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.trim() || 'http://localhost:8001';

let inMemoryAccessToken: string | null = null;
let inMemoryWorkspaceId: string | null = null;
let onUnauthorizedCallback: (() => void) | null = null;
let refreshHandler: (() => Promise<string>) | null = null;

export function setRefreshHandler(fn: () => Promise<string>): void {
  refreshHandler = fn;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token;
}

export function setActiveWorkspaceId(workspaceId: string | null): void {
  inMemoryWorkspaceId = workspaceId;
}

export function setOnUnauthorized(cb: (() => void) | null): void {
  onUnauthorizedCallback = cb;
}

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  withCredentials: true,
});

api.interceptors.request.use((config) => {
  if (inMemoryAccessToken) {
    config.headers.Authorization = `Bearer ${inMemoryAccessToken}`;
  }
  if (inMemoryWorkspaceId) {
    config.headers['X-Workspace-Id'] = inMemoryWorkspaceId;
  }
  return config;
});

api.interceptors.response.use(
  (res) => res,
  async (err) => {
    const original = err.config as (typeof err.config & { _retry?: boolean }) | undefined;
    if (axios.isAxiosError(err) && err.response?.status === 401 && original && !original._retry) {
      original._retry = true;
      try {
        const nextToken = refreshHandler
          ? await refreshHandler()
          : (
              await axios.post<{ access_token: string }>(
                `${API_BASE_URL}/api/v1/auth/refresh`,
                undefined,
                { withCredentials: true },
              )
            ).data.access_token;
        setAccessToken(nextToken);
        original.headers.Authorization = `Bearer ${nextToken}`;
        return api(original);
      } catch {
        setAccessToken(null);
        onUnauthorizedCallback?.();
      }
    }
    return Promise.reject(err);
  },
);

export function extractErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (typeof detail === 'string') return detail;
    return err.message || 'Network request failed.';
  }
  if (err instanceof Error) return err.message;
  return 'Unexpected error occurred.';
}

export async function listOcrEngines(): Promise<OCREngineInfo[]> {
  const { data } = await api.get<OCREngineInfo[]>('/api/v1/ocr/engines');
  return data;
}

export async function listExperiments(limit = 50): Promise<ExperimentSummaryResponse[]> {
  const { data } = await api.get<ExperimentSummaryResponse[]>('/api/v1/experiments', {
    params: { limit },
  });
  return data;
}

export async function getExperiment(experimentId: string): Promise<ExperimentDetailResponse> {
  const { data } = await api.get<ExperimentDetailResponse>(
    `/api/v1/experiments/${encodeURIComponent(experimentId)}`,
  );
  return data;
}

export async function getExperimentResults(experimentId: string): Promise<ExperimentResultItem[]> {
  const { data } = await api.get<ExperimentResultItem[]>(
    `/api/v1/experiments/${encodeURIComponent(experimentId)}/results`,
  );
  return data;
}

export async function runExperiment(
  payload: ExperimentRunRequest,
): Promise<ExperimentDetailResponse> {
  const { data } = await api.post<ExperimentDetailResponse>('/api/v1/experiments/run', payload);
  return data;
}

export async function compareExperiments(
  baselineId: string,
  candidateId: string,
): Promise<ExperimentCompareResponse> {
  const { data } = await api.get<ExperimentCompareResponse>('/api/v1/experiments/compare', {
    params: { baseline_id: baselineId, candidate_id: candidateId },
  });
  return data;
}

export async function listDatasets(limit = 50): Promise<Dataset[]> {
  const { data } = await api.get<Dataset[]>('/api/v1/datasets', { params: { limit } });
  return data;
}

export async function createDataset(payload: DatasetCreateRequest): Promise<Dataset> {
  const { data } = await api.post<Dataset>('/api/v1/datasets', payload);
  return data;
}

export async function getDataset(datasetId: string): Promise<Dataset> {
  const { data } = await api.get<Dataset>(`/api/v1/datasets/${encodeURIComponent(datasetId)}`);
  return data;
}

export async function listDatasetVersions(datasetId: string): Promise<DatasetVersion[]> {
  const { data } = await api.get<DatasetVersion[]>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/versions`,
  );
  return data;
}

export async function getDatasetVersion(
  datasetId: string,
  version: string,
): Promise<DatasetVersion> {
  const { data } = await api.get<DatasetVersion>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/versions/${encodeURIComponent(version)}`,
  );
  return data;
}

export async function listDatasetSamples(
  datasetId: string,
  version?: string,
): Promise<DatasetSample[]> {
  const { data } = await api.get<DatasetSample[]>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/samples`,
    { params: version ? { version } : undefined },
  );
  return data;
}

export async function addDatasetSamples(
  datasetId: string,
  versionNumber: string,
  samples: Array<Record<string, unknown>>,
): Promise<Dataset> {
  const { data } = await api.post<Dataset>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/samples`,
    { version_number: versionNumber, samples: JSON.stringify(samples) },
  );
  return data;
}

export async function exportDatasetVersion(
  datasetId: string,
  version: string,
): Promise<Record<string, unknown>> {
  const { data } = await api.post<Record<string, unknown>>(
    `/api/v1/datasets/${encodeURIComponent(datasetId)}/export/${encodeURIComponent(version)}`,
  );
  return data;
}

export async function downloadExperimentReport(
  experimentId: string,
  format: 'pdf' | 'csv' | 'json',
  csvScope: 'summary' | 'scenarios' | 'fields' | 'samples' = 'scenarios',
): Promise<void> {
  const path =
    format === 'pdf'
      ? `/api/v1/experiments/${encodeURIComponent(experimentId)}/report/pdf`
      : format === 'csv'
        ? `/api/v1/experiments/${encodeURIComponent(experimentId)}/report/csv?scope=${csvScope}`
        : `/api/v1/experiments/${encodeURIComponent(experimentId)}/export/json`;
  const { data } = await api.get<Blob>(path, { responseType: 'blob' });
  const url = URL.createObjectURL(data);
  const a = document.createElement('a');
  a.href = url;
  a.download =
    format === 'csv'
      ? `trustbench-${experimentId}-${csvScope}.csv`
      : `trustbench-${experimentId}.${format}`;
  a.click();
  URL.revokeObjectURL(url);
}
