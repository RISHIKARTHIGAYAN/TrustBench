import axios from 'axios';
import type { AuthTokenResponse, UserProfile } from '../types/auth';
import { API_BASE_URL, getAccessToken, setAccessToken, setRefreshHandler } from './client';

const authApi = axios.create({
  baseURL: API_BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  withCredentials: true,
});

export async function registerUser(
  fullName: string,
  email: string,
  password: string,
): Promise<AuthTokenResponse> {
  const { data } = await authApi.post<AuthTokenResponse>('/api/v1/auth/register', {
    full_name: fullName,
    email,
    password,
  });
  setAccessToken(data.access_token);
  return data;
}

export async function loginUser(email: string, password: string): Promise<AuthTokenResponse> {
  const { data } = await authApi.post<AuthTokenResponse>('/api/v1/auth/login', {
    email,
    password,
  });
  setAccessToken(data.access_token);
  return data;
}

let inFlightRefresh: Promise<AuthTokenResponse> | null = null;

export async function refreshSession(): Promise<AuthTokenResponse> {
  if (!inFlightRefresh) {
    inFlightRefresh = authApi
      .post<AuthTokenResponse>('/api/v1/auth/refresh')
      .then(({ data }) => {
        setAccessToken(data.access_token);
        return data;
      })
      .finally(() => {
        inFlightRefresh = null;
      });
  }
  return inFlightRefresh;
}

setRefreshHandler(async () => {
  const res = await refreshSession();
  return res.access_token;
});

export async function logoutUser(): Promise<void> {
  try {
    await authApi.post('/api/v1/auth/logout');
  } finally {
    setAccessToken(null);
  }
}

export async function getMe(): Promise<UserProfile> {
  const token = getAccessToken();
  const { data } = await authApi.get<UserProfile>('/api/v1/auth/me', {
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  });
  return data;
}

export async function changePassword(
  currentPassword: string,
  newPassword: string,
): Promise<void> {
  const token = getAccessToken();
  await authApi.post(
    '/api/v1/auth/change-password',
    { current_password: currentPassword, new_password: newPassword },
    { headers: token ? { Authorization: `Bearer ${token}` } : undefined },
  );
}
