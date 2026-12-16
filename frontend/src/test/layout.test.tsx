import { fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AxiosHeaders } from 'axios';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AppLayout } from '../app/App';
import { enterpriseApi } from '@services/api/enterpriseApi';
import type { ReactNode } from 'react';

vi.mock('@hooks/useAuth', () => ({
  useCurrentUser: () => ({
    data: { data: { id: 1, email: 'layout@example.invalid' } },
    isLoading: false,
  }),
  useLogout: () => ({ mutate: vi.fn() }),
  useEffectivePermissions: () => ({
    data: { roles: ['ORGANIZATION_ADMIN'], permissions: ['documents.view'] },
    isLoading: false,
    isError: false,
  }),
}));

function renderLayout(path = '/', children: ReactNode = <div>Page content</div>) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><MemoryRouter initialEntries={[path]}><AppLayout>{children}</AppLayout></MemoryRouter></QueryClientProvider>);
}

describe('application layout', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal('matchMedia', vi.fn().mockReturnValue({ matches: true }));
    vi.spyOn(enterpriseApi, 'organizations').mockResolvedValue({
      data: { results: [{ id: 'org', name: 'Test organization', slug: 'test', profile: {}, created_at: '' }] },
      status: 200, statusText: 'OK', headers: new AxiosHeaders(), config: { headers: new AxiosHeaders() },
    });
    vi.spyOn(enterpriseApi, 'memberships').mockResolvedValue({
      data: { results: [] },
      status: 200, statusText: 'OK', headers: new AxiosHeaders(), config: { headers: new AxiosHeaders() },
    });
  });
  afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });
  it('keeps the mobile navigation closed initially and exposes an accessible toggle', () => {
    const { container } = renderLayout();
    const sidebar = container.querySelector('aside');
    expect(sidebar).toHaveClass('-translate-x-full');
    expect(screen.getByRole('button', { name: 'Open navigation' })).toHaveAttribute('aria-expanded', 'false');

    fireEvent.click(screen.getByRole('button', { name: 'Open navigation' }));
    expect(sidebar).toHaveClass('translate-x-0');
    expect(screen.getByRole('button', { name: 'Close navigation' })).toHaveAttribute('aria-expanded', 'true');
  });

  it('exposes authorized destinations and highlights one enterprise destination', async () => {
    localStorage.setItem('organizationId', 'org');
    vi.spyOn(enterpriseApi, 'memberships').mockResolvedValue({
      data: { results: [{ id: 'm', organization: 'org', user: 1, role: 'ORGANIZATION_ADMIN', is_active: true, created_at: '' }] },
      status: 200, statusText: 'OK', headers: new AxiosHeaders(), config: { headers: new AxiosHeaders() },
    });
    renderLayout('/enterprise?tab=Policies');
    await screen.findByText('Policy Management');
    const links = screen.getAllByRole('link', { hidden: true });
    expect(links.every((link) => link.getAttribute('href') !== '#')).toBe(true);
    expect(screen.queryByText('Coming Soon')).not.toBeInTheDocument();
    expect(screen.queryByText('Settings')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Policy Management', hidden: true })).toHaveAttribute('aria-current', 'page');
    expect(links.filter((link) => link.getAttribute('aria-current') === 'page')).toHaveLength(1);
    expect(screen.getByRole('link', { name: 'Approvals', hidden: true })).toHaveAttribute('href', '/approvals');
    expect(screen.queryByRole('link', { name: 'System Status', hidden: true })).not.toBeInTheDocument();
  });

  it('closes the mobile drawer with Escape and restores focus to the opener', () => {
    renderLayout();
    const opener = screen.getByRole('button', { name: 'Open navigation' });
    opener.focus();
    fireEvent.click(opener);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.getByRole('button', { name: 'Open navigation' })).toHaveAttribute('aria-expanded', 'false');
    expect(opener).toHaveFocus();
  });

  it('clears document drafts when the active organization changes', async () => {
    localStorage.setItem('organizationId', 'org');
    vi.mocked(enterpriseApi.organizations).mockResolvedValue({
      data: { results: [
        { id: 'org', name: 'First organization', slug: 'first', profile: {}, created_at: '' },
        { id: 'other', name: 'Other organization', slug: 'other', profile: {}, created_at: '' },
      ] },
      status: 200, statusText: 'OK', headers: new AxiosHeaders(), config: { headers: new AxiosHeaders() },
    });
    renderLayout('/ai-processing', <input aria-label="Document draft" defaultValue="" />);
    fireEvent.change(screen.getByRole('textbox', { name: 'Document draft' }), { target: { value: 'Synthetic private draft' } });
    fireEvent.change(await screen.findByRole('combobox', { name: 'Active organization' }), { target: { value: 'other' } });
    expect(screen.getByRole('textbox', { name: 'Document draft' })).toHaveValue('');
    expect(localStorage.getItem('organizationId')).toBe('other');
  });

  it('does not show reviewer or agent administration links to standard members', async () => {
    localStorage.setItem('organizationId', 'org');
    const memberships = vi.spyOn(enterpriseApi, 'memberships').mockResolvedValue({
      data: { results: [{ id: 'm', organization: 'org', user: 1, role: 'STANDARD_USER', is_active: true, created_at: '' }] },
      status: 200, statusText: 'OK', headers: new AxiosHeaders(), config: { headers: new AxiosHeaders() },
    });
    renderLayout('/workspace');
    await screen.findByRole('link', { name: 'Agent Workspace', hidden: true });
    await vi.waitFor(() => expect(memberships).toHaveBeenCalled());
    expect(screen.queryByText('Approval Center')).not.toBeInTheDocument();
    expect(screen.queryByText('Agent Registry')).not.toBeInTheDocument();
    expect(screen.queryByText('Agent Administration')).not.toBeInTheDocument();
    expect(screen.getByText('Members & Permissions')).toBeInTheDocument();
    for (const name of ['Dashboard', 'Privacy Studio', 'Agent Workspace', 'Documents', 'Approvals', 'Privacy Reports', 'Activity History']) {
      expect(screen.getByRole('link', { name, hidden: true })).toBeInTheDocument();
    }
  });
});
