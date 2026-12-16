import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderHook, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { login, register, logout, getCurrentUser, clearAuthState } = vi.hoisted(() => ({
  login: vi.fn(),
  register: vi.fn(),
  logout: vi.fn(),
  getCurrentUser: vi.fn(),
  clearAuthState: vi.fn(),
}));

vi.mock('@services/api/endpoints', () => ({
  authAPI: {
    login,
    register,
    logout,
    getCurrentUser,
    updateProfile: vi.fn(),
  },
}));

vi.mock('@services/api/axios', () => ({
  clearAuthState,
}));

import { useCurrentUser, useLogin, useLogout, useRegister } from '../hooks/useAuth';

function createWrapper(client: QueryClient) {
  return ({ children }: { children: React.ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
}

describe('Django authentication hooks', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    login.mockResolvedValue({ data: { user: { id: 1, email: 'user@example.com' } } });
    register.mockResolvedValue({ data: { user: { id: 1, email: 'user@example.com' } } });
    logout.mockResolvedValue({ data: { detail: 'Logged out.' } });
    getCurrentUser.mockResolvedValue({ data: { id: 1, email: 'user@example.com' } });
  });

  it('authenticates login with Django authAPI and clears stale caches', async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(['documents'], ['stale-doc']);

    const { result } = renderHook(() => useLogin(), { wrapper: createWrapper(queryClient) });
    await result.current.mutateAsync({ email: 'user@example.com', password: 'Password123!' });

    expect(login).toHaveBeenCalledWith({ email: 'user@example.com', password: 'Password123!' });
    expect(clearAuthState).toHaveBeenCalled();
    expect(queryClient.getQueryData(['documents'])).toBeUndefined();
  });

  it('propagates failed login errors', async () => {
    login.mockRejectedValueOnce(new Error('Invalid email or password.'));
    const queryClient = new QueryClient();

    const { result } = renderHook(() => useLogin(), { wrapper: createWrapper(queryClient) });
    await expect(
      result.current.mutateAsync({ email: 'user@example.com', password: 'wrong' }),
    ).rejects.toThrow('Invalid email or password.');
  });

  it('registers a new user with Django authAPI without email confirmation', async () => {
    const queryClient = new QueryClient();
    const { result } = renderHook(() => useRegister(), { wrapper: createWrapper(queryClient) });

    const outcome = await result.current.mutateAsync({
      first_name: 'Test',
      last_name: 'User',
      email: 'user@example.com',
      password: 'Password123!',
      confirm_password: 'Password123!',
    });

    expect(register).toHaveBeenCalled();
    expect(outcome).toEqual({ needsEmailConfirmation: false });
  });

  it('restores current user or returns null when unauthenticated', async () => {
    const queryClient = new QueryClient();
    const { result } = renderHook(() => useCurrentUser(true), {
      wrapper: createWrapper(queryClient),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(getCurrentUser).toHaveBeenCalled();

    getCurrentUser.mockRejectedValueOnce(new Error('403'));
    const queryClient2 = new QueryClient();
    const { result: unauthResult } = renderHook(() => useCurrentUser(true), {
      wrapper: createWrapper(queryClient2),
    });
    await waitFor(() => expect(unauthResult.current.isSuccess).toBe(true));
    expect(unauthResult.current.data).toBeNull();
  });

  it('logs out via Django authAPI and clears state', async () => {
    const queryClient = new QueryClient();
    const { result } = renderHook(() => useLogout(), { wrapper: createWrapper(queryClient) });

    await result.current.mutateAsync();
    expect(logout).toHaveBeenCalled();
    expect(clearAuthState).toHaveBeenCalled();
  });
});
