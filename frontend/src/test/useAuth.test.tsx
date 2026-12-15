import { createElement } from 'react';
import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const { signInWithPassword, signUp, signOut } = vi.hoisted(() => ({
  signInWithPassword: vi.fn(),
  signUp: vi.fn(),
  signOut: vi.fn(),
}));

vi.mock('@services/supabase', () => ({
  getSupabaseClient: () => ({
    auth: { signInWithPassword, signUp, signOut },
  }),
}));

import { useLogin, useLogout, useRegister } from '@hooks/useAuth';

function createWrapper(queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })) {
  return ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client: queryClient }, children);
}

describe('Supabase authentication hooks', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    signInWithPassword.mockResolvedValue({ error: null });
    signUp.mockResolvedValue({ data: { session: null }, error: null });
  });

  it('authenticates login directly with Supabase Auth', async () => {
    const { result } = renderHook(() => useLogin(), { wrapper: createWrapper() });

    await act(async () => {
      await result.current.mutateAsync({
        email: 'person@example.test',
        password: 'Synthetic-Password-27!',
      });
    });

    expect(signInWithPassword).toHaveBeenCalledWith({
      email: 'person@example.test',
      password: 'Synthetic-Password-27!',
    });
  });

  it('registers with username metadata and reports email confirmation when no session is returned', async () => {
    const { result } = renderHook(() => useRegister(), { wrapper: createWrapper() });

    await act(async () => {
      const response = await result.current.mutateAsync({
        username: 'new-person',
        email: 'person@example.test',
        password: 'Synthetic-Password-27!',
        password_confirmation: 'Synthetic-Password-27!',
      });
      expect(response).toEqual({ needsEmailConfirmation: true });
    });

    expect(signUp).toHaveBeenCalledWith({
      email: 'person@example.test',
      password: 'Synthetic-Password-27!',
      options: { data: { username: 'new-person' } },
    });
  });

  it('removes previous-user organization and document caches after login', async () => {
    const client = new QueryClient();
    client.setQueryData(['documentLibrary', 'previous-org'], ['previous-user-document']);
    localStorage.setItem('organizationId', 'previous-org');
    const { result } = renderHook(() => useLogin(), { wrapper: createWrapper(client) });

    await act(async () => {
      await result.current.mutateAsync({ email: 'person@example.test', password: 'Synthetic-Password-27!' });
    });

    expect(client.getQueryData(['documentLibrary', 'previous-org'])).toBeUndefined();
    expect(localStorage.getItem('organizationId')).toBeNull();
  });

  it('reports sign-out failure without pretending the session was cleared', async () => {
    const client = new QueryClient();
    client.setQueryData(['documentLibrary', 'org'], ['synthetic-document']);
    localStorage.setItem('organizationId', 'org');
    signOut.mockResolvedValue({ error: new Error('Synthetic sign-out failure') });
    const { result } = renderHook(() => useLogout(), { wrapper: createWrapper(client) });

    await act(async () => {
      await expect(result.current.mutateAsync()).rejects.toThrow('Synthetic sign-out failure');
    });

    expect(signOut).toHaveBeenCalledWith({ scope: 'local' });
    expect(localStorage.getItem('organizationId')).toBe('org');
    expect(client.getQueryData(['documentLibrary', 'org'])).toEqual(['synthetic-document']);
  });
});
