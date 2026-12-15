import type { ReactNode } from 'react';
import { FileCheck2, Shield, LockKeyhole } from 'lucide-react';

export function AuthLayout({ title, subtitle, children, footer }: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer: ReactNode;
}) {
  return (
    <main className="flex min-h-screen items-center justify-center px-4 py-8 sm:px-8">
      <div className="grid w-full max-w-5xl overflow-hidden rounded-2xl border border-slate-700 bg-slate-800 shadow-xl lg:grid-cols-2">
        <section className="hidden flex-col justify-between border-r border-slate-700 bg-[#111c2f] p-10 lg:flex">
          <div className="flex items-center gap-3 text-lg font-semibold"><Shield className="h-7 w-7 text-blue-400" />PrivacyShield AI</div>
          <div className="py-14">
            <p className="mb-4 text-xs font-medium uppercase tracking-[0.18em] text-blue-400">Your privacy workspace</p>
            <h2 className="max-w-sm text-3xl font-semibold leading-tight tracking-tight">Understand risk.<br />Protect what matters.</h2>
            <p className="mt-5 max-w-sm text-sm leading-7 text-slate-400">Analyze sensitive information, apply protection, and review verified output in one workspace.</p>
            <div className="mt-8 space-y-4 text-sm text-slate-300">
              <p className="flex items-center gap-3"><FileCheck2 className="h-5 w-5 text-blue-400" />Document analysis and protection</p>
              <p className="flex items-center gap-3"><LockKeyhole className="h-5 w-5 text-blue-400" />Organization-scoped access and reviews</p>
            </div>
          </div>
          <p className="text-xs text-slate-500">Privacy-aware workflows. Human oversight.</p>
        </section>
        <section className="px-6 py-10 sm:px-10">
          <div className="mb-8">
            <Shield className="mb-5 h-8 w-8 text-blue-400 lg:hidden" />
            <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
            <p className="mt-2 text-sm leading-relaxed text-slate-400">{subtitle}</p>
          </div>
          {children}
          <div className="mt-6 text-center text-sm text-slate-400">{footer}</div>
        </section>
      </div>
    </main>
  );
}
