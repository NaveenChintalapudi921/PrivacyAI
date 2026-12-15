import { AxiosHeaders, type AxiosResponse } from 'axios';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { healthAPI } from '@services/api/endpoints';
import { SystemStatusPage } from '@modules/system-status/SystemStatusPage';
import type { OperationalHealthResponse } from '../types';

const healthData: OperationalHealthResponse = {
  checked_at: '2025-01-01T00:00:00Z',
  api: { status: 'connected' },
  database: { status: 'connected' },
  redis: { status: 'unavailable' },
  worker: { status: 'unavailable', active_workers: 0, mode: 'local_executor' },
  ai: {
    mode: 'LOCAL_ONLY',
    status: 'local_only',
    provider: 'ollama',
    connectivity: 'disconnected',
    safe_error: 'AI_PROVIDER_UNAVAILABLE',
  },
  storage: { status: 'available', writable: true },
  last_backup: { status: 'unavailable', timestamp: null },
  audit_integrity: {
    status: 'unavailable',
    chain_valid: null,
    organization_id: null,
    signed_checkpoint: 'unavailable',
    external_anchor: false,
  },
};

describe('system status page', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('renders actual component availability and local-only AI state', async () => {
    const response: AxiosResponse<OperationalHealthResponse> = {
      data: healthData,
      status: 200,
      statusText: 'OK',
      headers: new AxiosHeaders(),
      config: { headers: new AxiosHeaders() },
    };
    vi.spyOn(healthAPI, 'getOperationalHealth').mockResolvedValue(response);

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: 0 } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <SystemStatusPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText('Celery workers')).toBeInTheDocument();
    expect(screen.getByText('Local-only mode')).toBeInTheDocument();
    expect(screen.getAllByText('AI execution mode')).toHaveLength(1);
    expect(screen.getAllByText('Background execution')).toHaveLength(1);
    expect(screen.getByText(/AI_PROVIDER_UNAVAILABLE/)).toBeInTheDocument();
    expect(screen.getAllByText('Unavailable').length).toBeGreaterThan(0);
    expect(screen.queryByText('React Frontend')).not.toBeInTheDocument();
  });
});
