import axios from 'axios';
import { API_BASE_URL, getAccessToken } from './client';

export interface WorkspaceItem {
  workspace_id: string;
  name: string;
  description?: string | null;
  owner_user_id: string;
  role: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface ProjectItem {
  project_id: string;
  workspace_id: string;
  name: string;
  description?: string | null;
  status: 'active' | 'archived';
  created_at: string;
  updated_at: string;
}

export interface ApiKeyItem {
  key_id: string;
  workspace_id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  status: string;
  expires_at?: string | null;
  last_used_at?: string | null;
  revoked_at?: string | null;
  created_at: string;
  raw_key?: string;
}

export interface UsageSummary {
  workspace_id: string;
  total_experiments: number;
  total_datasets: number;
  active_projects: number;
  active_api_keys: number;
  total_samples_evaluated: number;
  total_usage_events: number;
}

export interface UsageActivityItem {
  event_id: string;
  workspace_id: string;
  user_id?: string | null;
  event_type: string;
  resource_id?: string | null;
  created_at: string;
}

function authHeaders(workspaceId?: string | null) {
  const token = getAccessToken();
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (workspaceId) headers['X-Workspace-Id'] = workspaceId;
  return headers;
}

export async function listWorkspaces(): Promise<WorkspaceItem[]> {
  const { data } = await axios.get<WorkspaceItem[]>(`${API_BASE_URL}/api/v1/workspaces`, {
    headers: authHeaders(),
    withCredentials: true,
  });
  return data;
}

export async function createWorkspace(name: string, description?: string): Promise<WorkspaceItem> {
  const { data } = await axios.post<WorkspaceItem>(
    `${API_BASE_URL}/api/v1/workspaces`,
    { name, description },
    { headers: authHeaders(), withCredentials: true },
  );
  return data;
}

export async function listProjects(workspaceId?: string | null): Promise<ProjectItem[]> {
  const { data } = await axios.get<ProjectItem[]>(`${API_BASE_URL}/api/v1/projects`, {
    headers: authHeaders(workspaceId),
    withCredentials: true,
  });
  return data;
}

export async function createProject(
  name: string,
  description?: string,
  workspaceId?: string | null,
): Promise<ProjectItem> {
  const { data } = await axios.post<ProjectItem>(
    `${API_BASE_URL}/api/v1/projects`,
    { name, description },
    { headers: authHeaders(workspaceId), withCredentials: true },
  );
  return data;
}

export async function archiveProject(
  projectId: string,
  workspaceId?: string | null,
): Promise<ProjectItem> {
  const { data } = await axios.post<ProjectItem>(
    `${API_BASE_URL}/api/v1/projects/${encodeURIComponent(projectId)}/archive`,
    undefined,
    { headers: authHeaders(workspaceId), withCredentials: true },
  );
  return data;
}

export async function listApiKeys(workspaceId?: string | null): Promise<ApiKeyItem[]> {
  const { data } = await axios.get<ApiKeyItem[]>(`${API_BASE_URL}/api/v1/api-keys`, {
    headers: authHeaders(workspaceId),
    withCredentials: true,
  });
  return data;
}

export async function createApiKey(
  name: string,
  scopes: string[],
  expiresInDays: number,
  workspaceId?: string | null,
): Promise<ApiKeyItem> {
  const { data } = await axios.post<ApiKeyItem>(
    `${API_BASE_URL}/api/v1/api-keys`,
    { name, scopes, expires_in_days: expiresInDays },
    { headers: authHeaders(workspaceId), withCredentials: true },
  );
  return data;
}

export async function revokeApiKey(keyId: string, workspaceId?: string | null): Promise<void> {
  await axios.post(
    `${API_BASE_URL}/api/v1/api-keys/${encodeURIComponent(keyId)}/revoke`,
    undefined,
    { headers: authHeaders(workspaceId), withCredentials: true },
  );
}

export async function getUsageSummary(workspaceId?: string | null): Promise<UsageSummary> {
  const { data } = await axios.get<UsageSummary>(`${API_BASE_URL}/api/v1/usage/summary`, {
    headers: authHeaders(workspaceId),
    withCredentials: true,
  });
  return data;
}

export async function listUsageActivity(workspaceId?: string | null): Promise<UsageActivityItem[]> {
  const { data } = await axios.get<UsageActivityItem[]>(`${API_BASE_URL}/api/v1/usage/activity`, {
    headers: authHeaders(workspaceId),
    withCredentials: true,
  });
  return data;
}
