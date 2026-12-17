import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { authAPI } from '@services/api/endpoints';
import { apiClient, clearAuthState } from '@services/api/axios';
import { getTabSessionId, setTabAccessToken } from '@services/tabSession';

export interface EffectivePermissionsResponse {
  user: { id: string; email: string; username: string };
  organization: { id: string; name: string; slug: string };
  roles: string[];
  permissions: string[];
}

export const useEffectivePermissions = (enabled = true, organizationId?: string) =>
  useQuery({
    queryKey: ['effectivePermissions', getTabSessionId(), organizationId || 'default'],
    queryFn: async (): Promise<EffectivePermissionsResponse | null> => {
      try {
        const res = await apiClient.get<EffectivePermissionsResponse>(
          '/enterprise/permissions/me/',
          organizationId ? { headers: { 'X-Organization-ID': organizationId } } : undefined,
        );
        return res.data;
      } catch {
        return null;
      }
    },
    enabled,
    staleTime: 60 * 1000,
  });

export const useLogin = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (credentials: { email: string; password: string }) => {
      return authAPI.login(credentials);
    },
    onSuccess: (data) => {
      const token = (data as { data?: { access_token?: string } })?.data?.access_token;
      clearAuthState();
      if (token) {
        setTabAccessToken(token);
      }
      queryClient.clear();
    },
  });
};

export const useRegister = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (registration: {
      username?: string;
      first_name?: string;
      last_name?: string;
      email: string;
      password: string;
      password_confirmation?: string;
      confirm_password?: string;
    }) => {
      await authAPI.register(registration as never);
      return { needsEmailConfirmation: false };
    },
    onSuccess: (data) => {
      const token = (data as { data?: { access_token?: string } })?.data?.access_token;
      clearAuthState();
      if (token) {
        setTabAccessToken(token);
      }
      queryClient.clear();
    },
  });
};

export const useCurrentUser = (enabled = true) =>
  useQuery({
    queryKey: ['currentUser'],
    queryFn: async () => {
      try {
        return await authAPI.getCurrentUser();
      } catch {
        return null;
      }
    },
    enabled,
    staleTime: 5 * 60 * 1000,
  });

export const useUpdateProfile = () =>
  useMutation({
    mutationFn: (profile: { username?: string; first_name?: string; last_name?: string }) =>
      authAPI.updateProfile(profile),
  });

export const useLogout = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      await authAPI.logout();
    },
    onSuccess: () => {
      clearAuthState();
      queryClient.clear();
      window.location.href = '/login';
    },
  });
};
