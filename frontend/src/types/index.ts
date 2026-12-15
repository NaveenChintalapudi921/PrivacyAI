export type User = {
  id: string | number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  created_at: string;
};

export type HealthCheckResponse = {
  status: 'healthy' | 'unhealthy';
  service: string;
  version: string;
};

export type DatabaseHealthResponse = {
  status: 'connected' | 'disconnected';
  message: string;
};

export type SystemInfo = {
  registered_agents: number;
  protected_datasets: number;
  blocked_requests: number;
  security_events: number;
  backend_status: 'healthy' | 'unhealthy';
  database_status: 'connected' | 'disconnected';
};

export type ComponentStatus =
  | 'connected'
  | 'disconnected'
  | 'unavailable'
  | 'authentication_failed'
  | 'available'
  | 'verified'
  | 'failed'
  | 'local_only';

export type OperationalHealthResponse = {
  checked_at: string;
  api: { status: ComponentStatus };
  database: { status: ComponentStatus };
  redis: { status: ComponentStatus };
  worker: { status: ComponentStatus; active_workers: number; mode: 'celery' | 'local_executor' };
  ai: {
    mode: string;
    status: ComponentStatus;
    provider: string | null;
    connectivity: ComponentStatus;
    safe_error: string | null;
  };
  storage: { status: ComponentStatus; writable: boolean };
  last_backup: { status: ComponentStatus; timestamp: string | null };
  audit_integrity: {
    status: ComponentStatus;
    chain_valid: boolean | null;
    organization_id: string | null;
    signed_checkpoint: ComponentStatus;
    external_anchor: boolean;
  };
};
