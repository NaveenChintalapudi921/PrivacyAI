import type { ReactNode } from 'react';
import { Navigate } from 'react-router-dom';
import { useCurrentUser, useEffectivePermissions } from '@hooks/useAuth';
import { LoadingSpinner } from './LoadingSpinner';

interface ProtectedRouteProps {
  children: ReactNode;
  requiredPermission?: string;
}

export function ProtectedRoute({ children, requiredPermission }: ProtectedRouteProps) {
  const { data, isLoading, isError } = useCurrentUser();
  const permsQuery =
    typeof useEffectivePermissions === 'function'
      ? useEffectivePermissions(Boolean(data) && Boolean(requiredPermission))
      : { isLoading: false, data: null };

  if (isLoading || (Boolean(requiredPermission) && permsQuery.isLoading)) {
    return (
      <div className="flex h-screen items-center justify-center">
        <LoadingSpinner text="Loading..." />
      </div>
    );
  }

  if (isError || !data) {
    return <Navigate to="/login" replace />;
  }

  if (requiredPermission) {
    const permissions = permsQuery.data?.permissions ?? [];
    if (!permissions.includes(requiredPermission)) {
      return (
        <div className="flex min-h-[60vh] flex-col items-center justify-center gap-3 p-6 text-center">
          <h1 className="text-2xl font-semibold text-slate-900 dark:text-slate-100">Access Denied</h1>
          <p className="max-w-md text-sm text-slate-600 dark:text-slate-400">
            You do not have the required permission ({requiredPermission}) to view this page.
          </p>
        </div>
      );
    }
  }

  return <>{children}</>;
}
