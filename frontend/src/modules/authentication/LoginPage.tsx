import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Eye, EyeOff } from 'lucide-react';
import { AuthLayout } from '@components/layout/AuthLayout';
import { useLogin } from '@hooks/useAuth';
import { Button } from '@components/ui/button';
import { Input } from '@components/ui/input';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { ErrorState } from '@components/shared/ErrorState';

const loginSchema = z.object({
  email: z.string().email('Invalid email address'),
  password: z.string().min(1, 'Password is required'),
});

type LoginFormData = z.infer<typeof loginSchema>;

export function LoginPage() {
  const navigate = useNavigate();
  const [showPassword, setShowPassword] = useState(false);
  const { mutate: login, isPending, isError, error } = useLogin();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginFormData>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = (data: LoginFormData) => {
    login(data, {
      onSuccess: () => {
        navigate('/workspace');
      },
    });
  };

  return (
    <AuthLayout title="Welcome back" subtitle="Sign in to your PrivacyShield AI workspace."
      footer={<>New to PrivacyShield AI? <Link to="/register">Create an account</Link></>}>
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-5">
            {isError && (
              <ErrorState
                title="Login Failed"
                message={error?.message || 'Invalid email or password'}
              />
            )}

            <div>
              <label htmlFor="login-email" className="block text-sm font-medium text-slate-300">
                Email
              </label>
              <Input
                {...register('email')}
                id="login-email"
                autoComplete="username"
                aria-invalid={!!errors.email}
                type="email"
                placeholder="Enter your email"
                className="mt-1"
              />
              {errors.email && (
                <p className="mt-1 text-xs text-red-400">{errors.email.message}</p>
              )}
            </div>

            <div>
              <label htmlFor="login-password" className="block text-sm font-medium text-slate-300">
                Password
              </label>
              <div className="relative">
                <Input
                  {...register('password')}
                  id="login-password"
                  autoComplete="current-password"
                  aria-invalid={!!errors.password}
                  type={showPassword ? 'text' : 'password'}
                  placeholder="Enter your password"
                  className="mt-1 pr-10"
                />
                <button
                  type="button"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200"
                >
                  {showPassword ? (
                    <EyeOff className="h-5 w-5" />
                  ) : (
                    <Eye className="h-5 w-5" />
                  )}
                </button>
              </div>
              {errors.password && (
                <p className="mt-1 text-xs text-red-400">{errors.password.message}</p>
              )}
            </div>

            <Button
              type="submit"
              disabled={isPending}
              className="w-full rounded-xl bg-gradient-to-r from-[#2563EB] via-[#06B6D4] to-[#7C3AED] py-2.5 font-semibold text-white shadow-lg shadow-blue-500/25 transition-all hover:opacity-95 disabled:opacity-50"
            >
              {isPending ? <LoadingSpinner size="sm" /> : 'Sign In'}
            </Button>
          </form>

    </AuthLayout>
  );
}
