import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { authAPI } from '@services/api/endpoints';
import { clearAuthState } from '@services/api/axios';
import { getSupabaseClient } from '@services/supabase';

export const useLogin = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (credentials: { email: string; password: string }) => {
      const { error } = await getSupabaseClient().auth.signInWithPassword(credentials);
      if (error) throw error;
    },
    onSuccess: () => {
      clearAuthState();
      queryClient.clear();
    },
  });
};

export const useRegister = () => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (registration: {
      username: string;
      email: string;
      password: string;
      password_confirmation: string;
    }) => {
      const { data, error } = await getSupabaseClient().auth.signUp({
        email: registration.email,
        password: registration.password,
        options: { data: { username: registration.username } },
      });
      if (error) throw error;
      return { needsEmailConfirmation: !data.session };
    },
    onSuccess: () => {
      clearAuthState();
      queryClient.clear();
    },
  });
};

export const useCurrentUser = (enabled = true) =>
  useQuery({
    queryKey: ['currentUser'],
    queryFn: async () => {
      const { data, error } = await getSupabaseClient().auth.getSession();
      if (error) throw error;
      if (!data.session) return null;
      return authAPI.getCurrentUser();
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
      const { error } = await getSupabaseClient().auth.signOut({ scope: 'local' });
      if (error) throw error;
    },
    onSuccess: () => {
      clearAuthState();
      queryClient.clear();
      window.location.href = '/login';
    },
  });
};
