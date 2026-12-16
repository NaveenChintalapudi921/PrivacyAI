import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Eye, EyeOff } from 'lucide-react';
import { AuthLayout } from '@components/layout/AuthLayout';
import { useRegister } from '@hooks/useAuth';
import { Button } from '@components/ui/button';
import { Input } from '@components/ui/input';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { ErrorState } from '@components/shared/ErrorState';

const registerSchema = z.object({
  username: z.string().min(3, 'Username must be at least 3 characters'),
  email: z.string().email('Invalid email address'),
  password: z.string().min(8, 'Password must be at least 8 characters'),
  password_confirmation: z.string().min(1, 'Password confirmation is required'),
}).refine((data) => data.password === data.password_confirmation, {
  message: 'Passwords do not match',
  path: ['password_confirmation'],
});

type RegisterFormData = z.infer<typeof registerSchema>;

export function RegisterPage() {
  const navigate = useNavigate();
  const [showPassword, setShowPassword] = useState(false);
  const [confirmationEmail, setConfirmationEmail] = useState<string | null>(null);
  const { mutate: register, isPending, isError, error } = useRegister();
  const { register: registerField, handleSubmit, formState: { errors } } =
    useForm<RegisterFormData>({ resolver: zodResolver(registerSchema) });

  const onSubmit = (data: RegisterFormData) => {
    register(data, {
      onSuccess: ({ needsEmailConfirmation }) => {
        if (needsEmailConfirmation) {
          setConfirmationEmail(data.email);
        } else {
          navigate('/workspace');
        }
      },
    });
  };

  return (
    <AuthLayout title="Create your account" subtitle="Start a workspace for document privacy and governance."
      footer={<>Already have an account? <Link to="/login">Sign in</Link></>}>
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            {confirmationEmail && (
              <p role="status" className="rounded-md border border-emerald-500/30 bg-emerald-500/10 p-3 text-sm text-emerald-200">
                Check {confirmationEmail} for a confirmation link, then sign in.
              </p>
            )}
            {isError && (
              <ErrorState
                title="Registration Failed"
                message={(error as Error & { response?: { data?: { detail?: string } } }).response?.data?.detail || error?.message || 'Could not create account'}
              />
            )}

            {[
              { name: 'username' as const, label: 'Username', type: 'text', placeholder: 'Choose a username' },
              { name: 'email' as const, label: 'Email', type: 'email', placeholder: 'Enter your email' },
            ].map((field) => (
              <div key={field.name}>
                <label htmlFor={`register-${field.name}`} className="block text-sm font-medium text-slate-300">{field.label}</label>
                <Input {...registerField(field.name)} id={`register-${field.name}`} autoComplete={field.name === 'email' ? 'email' : 'username'} aria-invalid={!!errors[field.name]} type={field.type} placeholder={field.placeholder} className="mt-1" />
                {errors[field.name] && <p className="mt-1 text-xs text-red-400">{errors[field.name]?.message}</p>}
              </div>
            ))}

            {[
              { name: 'password' as const, label: 'Password' },
              { name: 'password_confirmation' as const, label: 'Confirm password' },
            ].map((field) => (
              <div key={field.name}>
                <label htmlFor={`register-${field.name}`} className="block text-sm font-medium text-slate-300">{field.label}</label>
                <div className="relative">
                  <Input
                    {...registerField(field.name)}
                    id={`register-${field.name}`}
                    autoComplete="new-password"
                    aria-invalid={!!errors[field.name]}
                    type={showPassword ? 'text' : 'password'}
                    placeholder={field.label}
                    className="mt-1 pr-10"
                  />
                  <button type="button" aria-label={`${showPassword ? 'Hide' : 'Show'} ${field.label.toLowerCase()}`} onClick={() => setShowPassword(!showPassword)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400">
                    {showPassword ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
                  </button>
                </div>
                {errors[field.name] && <p className="mt-1 text-xs text-red-400">{errors[field.name]?.message}</p>}
              </div>
            ))}

            <Button type="submit" disabled={isPending} className="w-full rounded-xl bg-gradient-to-r from-[#2563EB] via-[#06B6D4] to-[#7C3AED] py-2.5 font-semibold text-white shadow-lg shadow-blue-500/25 transition-all hover:opacity-95 disabled:opacity-50">
              {isPending ? <LoadingSpinner size="sm" /> : 'Create account'}
            </Button>
          </form>

    </AuthLayout>
  );
}
