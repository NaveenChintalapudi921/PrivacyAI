import { apiClient } from './axios';
import type {
  User,
  HealthCheckResponse,
  DatabaseHealthResponse,
  SystemInfo,
  OperationalHealthResponse,
} from '../../types/index';

export const authAPI = {
  login: (data: { email: string; password: string }) =>
    apiClient.post<{ user: User }>('/auth/login/', data),

  register: (data: Record<string, unknown>) =>
    apiClient.post<{ user: User }>('/auth/register/', data),

  logout: () =>
    apiClient.post('/auth/logout/'),

  getCurrentUser: () =>
    apiClient.get<User>('/auth/me/'),

  updateProfile: (data: { username?: string; first_name?: string; last_name?: string }) =>
    apiClient.patch<User>('/auth/me/', data),
};

export const healthAPI = {
  checkHealth: () =>
    apiClient.get<HealthCheckResponse>('/health/'),

  checkDatabaseHealth: () =>
    apiClient.get<DatabaseHealthResponse>('/health/database/'),

  getSystemInfo: () =>
    apiClient.get<SystemInfo>('/system/info/'),

  getOperationalHealth: () =>
    apiClient.get<OperationalHealthResponse>('/system/operational/'),
};
