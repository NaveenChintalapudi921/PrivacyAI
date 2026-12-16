import type { ReactNode } from 'react';
import { FileCheck2, LockKeyhole, Shield, Sparkles } from 'lucide-react';

export function AuthLayout({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer: ReactNode;
}) {
  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden bg-[#0B1220] px-4 py-8 text-slate-100 sm:px-8">
      {/* Subtle ambient background gradients */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-40 -top-40 h-96 w-96 rounded-full bg-[#4F46E5]/20 blur-3xl motion-safe:animate-pulse"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-40 -right-40 h-96 w-96 rounded-full bg-[#38BDF8]/15 blur-3xl motion-safe:animate-pulse"
      />

      <div className="relative z-10 grid w-full max-w-5xl overflow-hidden rounded-2xl border border-slate-800/80 bg-[#111C32]/90 shadow-2xl shadow-indigo-950/40 backdrop-blur-xl lg:grid-cols-2">
        {/* Left Panel: Brand Experience */}
        <section className="relative hidden flex-col justify-between overflow-hidden border-r border-slate-800/80 bg-gradient-to-br from-[#111C32] via-[#0F172A] to-[#0B1220] p-10 lg:flex">
          <div className="flex items-center gap-3 text-lg font-semibold tracking-tight text-white">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#4F46E5] to-[#6366F1] shadow-lg shadow-indigo-500/30">
              <Shield className="h-5 w-5 text-white" />
            </span>
            PrivacyShield AI
          </div>

          <div className="my-auto py-8">
            {/* 3D Glassmorphic Shield Illustration */}
            <div className="mb-8 flex justify-center">
              <div className="relative flex h-40 w-40 items-center justify-center">
                <div
                  aria-hidden="true"
                  className="absolute inset-2 rounded-full bg-gradient-to-tr from-[#4F46E5]/30 via-[#6366F1]/20 to-[#38BDF8]/30 blur-2xl"
                />
                <svg
                  viewBox="0 0 160 160"
                  className="relative h-36 w-36 drop-shadow-[0_12px_28px_rgba(79,70,229,0.45)] motion-safe:animate-[pulse_6s_ease-in-out_infinite]"
                  aria-hidden="true"
                >
                  <defs>
                    <linearGradient id="shieldGlass" x1="0%" y1="0%" x2="100%" y2="100%">
                      <stop offset="0%" stopColor="#6366F1" stopOpacity="0.85" />
                      <stop offset="50%" stopColor="#4F46E5" stopOpacity="0.65" />
                      <stop offset="100%" stopColor="#38BDF8" stopOpacity="0.75" />
                    </linearGradient>
                  </defs>
                  <circle cx="80" cy="80" r="68" fill="none" stroke="#38BDF8" strokeOpacity="0.18" strokeDasharray="4 6" />
                  <circle cx="80" cy="80" r="52" fill="none" stroke="#6366F1" strokeOpacity="0.25" />
                  <path
                    d="M80 22 L126 40 V78 C126 108 106 130 80 140 C54 130 34 108 34 78 V40 L80 22 Z"
                    fill="url(#shieldGlass)"
                    stroke="#93C5FD"
                    strokeOpacity="0.55"
                    strokeWidth="2"
                  />
                  <path
                    d="M66 80 L76 90 L98 66"
                    fill="none"
                    stroke="#F8FAFC"
                    strokeWidth="5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </svg>
              </div>
            </div>

            <p className="mb-3 text-xs font-semibold uppercase tracking-[0.2em] text-[#38BDF8]">
              Enterprise AI Security
            </p>
            <h2 className="max-w-sm text-3xl font-semibold leading-tight tracking-tight text-white">
              Privacy starts with intelligence.
            </h2>
            <p className="mt-4 max-w-sm text-sm leading-relaxed text-slate-300">
              Analyze sensitive information, protect your documents, and govern AI interactions with confidence.
            </p>

            <ul className="mt-7 space-y-3.5 text-sm text-slate-200">
              <li className="flex items-center gap-3">
                <FileCheck2 className="h-4 w-4 shrink-0 text-[#38BDF8]" />
                Privacy-aware document intelligence
              </li>
              <li className="flex items-center gap-3">
                <LockKeyhole className="h-4 w-4 shrink-0 text-[#6366F1]" />
                Organization-scoped access
              </li>
              <li className="flex items-center gap-3">
                <Sparkles className="h-4 w-4 shrink-0 text-[#38BDF8]" />
                Human-controlled AI governance
              </li>
            </ul>
          </div>

          <p className="text-xs text-slate-400">
            Zero-trust document protection · Fail-closed authorization
          </p>
        </section>

        {/* Right Panel: Authentication Form */}
        <section className="flex flex-col justify-center bg-[#111C32]/60 px-6 py-10 sm:px-10">
          <div className="mb-8">
            <div className="mb-5 flex items-center gap-2.5 lg:hidden">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-[#4F46E5] to-[#6366F1]">
                <Shield className="h-4 w-4 text-white" />
              </span>
              <span className="text-base font-semibold text-white">PrivacyShield AI</span>
            </div>
            <h1 className="text-2xl font-semibold tracking-tight text-white">{title}</h1>
            <p className="mt-2 text-sm leading-relaxed text-slate-400">{subtitle}</p>
          </div>
          {children}
          <div className="mt-6 text-center text-sm text-slate-400 [&_a]:font-medium [&_a]:text-[#38BDF8] [&_a]:hover:underline">
            {footer}
          </div>
        </section>
      </div>
    </main>
  );
}
