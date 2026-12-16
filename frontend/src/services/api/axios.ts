import axios, { AxiosInstance, AxiosError } from 'axios';
import { setActiveOrganization } from '../organization';
import { getSupabaseAccessToken, getSupabaseClient } from '../supabase';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1';
const ACCESS_TOKEN_KEY = 'authToken';
const REFRESH_TOKEN_KEY = 'refreshToken';

let refreshPromise: Promise<string> | null = null;

export function clearAuthState() {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
  setActiveOrganization('');
}

async function refreshAccessToken(): Promise<string> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = getSupabaseClient().auth.refreshSession()
    .then(({ data, error }) => {
      if (error) throw error;
      if (!data.session) throw new Error('Supabase session could not be refreshed.');
      return data.session.access_token;
    })
    .finally(() => {
      refreshPromise = null;
    });

  return refreshPromise;
}

class ApiClient {
  private client: AxiosInstance;

  constructor(baseURL: string) {
    this.client = axios.create({
      baseURL,
      withCredentials: true,
      headers: {
        'Content-Type': 'application/json',
      },
    });

    this.client.interceptors.request.use(async (config) => {
      const organizationId = localStorage.getItem('organizationId');
      const token = await getSupabaseAccessToken();
      if (token && config.headers) {
        config.headers.set('Authorization', `Bearer ${token}`);
      }
      const csrfMatch = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
      if (csrfMatch && config.headers && !config.headers.has('X-CSRFToken')) {
        config.headers.set('X-CSRFToken', decodeURIComponent(csrfMatch[1]));
      }
      if (organizationId && config.headers && !config.headers.has('X-Organization-ID')) {
        config.headers.set('X-Organization-ID', organizationId);
      }
      return config;
    });

    this.client.interceptors.response.use(
      (response) => response,
      async (error: AxiosError) => {
        const originalRequest = error.config as typeof error.config & { _retry?: boolean };

        if (
          error.response?.status !== 401 ||
          !originalRequest ||
          originalRequest._retry
        ) {
          return Promise.reject(error);
        }

        originalRequest._retry = true;
        try {
          const accessToken = await refreshAccessToken();
          originalRequest.headers.set('Authorization', `Bearer ${accessToken}`);
          return this.client(originalRequest);
        } catch {
          clearAuthState();
          if (window.location.pathname !== '/login') {
            window.location.href = '/login';
          }
          return Promise.reject(error);
        }
      }
    );
  }

  get<T>(url: string, config?: any) {
    return this.client.get<T>(url, config);
  }

  post<T>(url: string, data?: any, config?: any) {
    return this.client.post<T>(url, data, config);
  }

  put<T>(url: string, data?: any, config?: any) {
    return this.client.put<T>(url, data, config);
  }

  patch<T>(url: string, data?: any, config?: any) {
    return this.client.patch<T>(url, data, config);
  }

  delete<T>(url: string, config?: any) {
    return this.client.delete<T>(url, config);
  }
}

export const apiClient = new ApiClient(API_BASE_URL);
