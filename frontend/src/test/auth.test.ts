import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { LoginPage } from '@modules/authentication/LoginPage';
import { RegisterPage } from '@modules/authentication/RegisterPage';
import { ProtectedRoute } from '@components/shared/ProtectedRoute';
import { clearAuthState } from '@services/api/axios';
import { Route, Routes } from 'react-router-dom';

vi.mock('@hooks/useAuth', () => ({
  useEffectivePermissions: () => ({
    data: null,
    isLoading: false,
    isError: false,
  }),
  useLogin: () => ({
    mutate: vi.fn(),
    isPending: false,
    isError: false,
  }),
  useRegister: () => ({
    mutate: vi.fn((_registration, options) => {
      options?.onSuccess({ needsEmailConfirmation: true });
    }),
    isPending: false,
    isError: false,
  }),
  useCurrentUser: () => ({
    data: undefined,
    isLoading: false,
    isError: false,
  }),
}));

describe('authentication pages', () => {
  it('validates login fields', async () => {
    render(React.createElement(MemoryRouter, null, React.createElement(LoginPage)));
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));
    await waitFor(() => {
      expect(screen.getByText('Invalid email address')).toBeInTheDocument();
    });
  });

  it('shows registration password mismatch validation', async () => {
    render(React.createElement(MemoryRouter, null, React.createElement(RegisterPage)));
    fireEvent.change(screen.getByPlaceholderText('Choose a username'), { target: { value: 'phaseone' } });
    fireEvent.change(screen.getByPlaceholderText('Enter your email'), { target: { value: 'phase1@example.com' } });
    fireEvent.change(screen.getByPlaceholderText('Password'), { target: { value: 'StrongPass!923' } });
    fireEvent.change(screen.getByPlaceholderText('Confirm password'), { target: { value: 'DifferentPass!923' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));
    await waitFor(() => {
      expect(screen.getByText('Passwords do not match')).toBeInTheDocument();
    });
  });

  it('asks users to confirm their email when Supabase returns no session', async () => {
    render(React.createElement(MemoryRouter, null, React.createElement(RegisterPage)));
    fireEvent.change(screen.getByPlaceholderText('Choose a username'), { target: { value: 'phaseone' } });
    fireEvent.change(screen.getByPlaceholderText('Enter your email'), { target: { value: 'phase1@example.com' } });
    fireEvent.change(screen.getByPlaceholderText('Password'), { target: { value: 'StrongPass!923' } });
    fireEvent.change(screen.getByPlaceholderText('Confirm password'), { target: { value: 'StrongPass!923' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create account' }));
    expect(await screen.findByRole('status')).toHaveTextContent(
      'Check phase1@example.com for a confirmation link, then sign in.',
    );
  });

  it('redirects protected routes without a token', () => {
    render(React.createElement(
      MemoryRouter,
      { initialEntries: ['/dashboard'] },
      React.createElement(
        Routes,
        null,
        React.createElement(Route, { path: '/login', element: React.createElement('div', null, 'Login page') }),
        React.createElement(Route, {
          path: '/dashboard',
          element: React.createElement(ProtectedRoute, null, React.createElement('div', null, 'Protected')),
        }),
      ),
    ));
    expect(screen.getByText('Login page')).toBeInTheDocument();
  });

  it('clears legacy access and refresh tokens for logout', () => {
    localStorage.setItem('authToken', 'access');
    localStorage.setItem('refreshToken', 'refresh');
    localStorage.setItem('organizationId', 'organization');
    clearAuthState();
    expect(localStorage.getItem('authToken')).toBeNull();
    expect(localStorage.getItem('refreshToken')).toBeNull();
    expect(localStorage.getItem('organizationId')).toBeNull();
  });
});
