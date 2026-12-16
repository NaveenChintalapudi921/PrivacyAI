import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { FileCheck2, LockKeyhole, Moon, Shield, Sparkles, Sun } from 'lucide-react';
import { Footer } from '@components/layout/Footer';
import { ScrollToTop } from '@components/shared/ScrollToTop';
import { useTheme } from '@hooks/useTheme';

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
  const { theme, toggleTheme } = useTheme();
  return (
    <div className="flex min-h-screen flex-col bg-[#F8FAFC] text-[#0F172A] transition-colors dark:bg-[#080F1D] dark:text-[#F8FAFC]">
      {/* Shared Liquid Glass Capsule Navbar */}
      <header className="sticky top-5 z-30 mx-auto w-full max-w-7xl px-4 sm:px-8">
        <div className="flex h-[76px] items-center justify-between rounded-[36px] border border-white/75 bg-white/70 px-6 shadow-[inset_0_1px_1px_rgba(255,255,255,0.85),0_12px_36px_rgba(37,99,235,0.12)] backdrop-blur-2xl backdrop-saturate-[180%] transition-all dark:border-white/15 dark:bg-[rgba(12,22,40,0.68)] dark:shadow-[inset_0_1px_1px_rgba(255,255,255,0.12),0_16px_40px_rgba(6,182,212,0.12)] sm:px-9">
          <Link to="/" className="flex items-center gap-2.5 text-lg font-semibold text-[#0F172A] dark:text-white">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#2563EB] via-[#06B6D4] to-[#7C3AED] shadow-lg shadow-blue-500/25">
              <Shield className="h-5 w-5 text-white" />
            </span>
            Privacy Shield AI
          </Link>
          <nav aria-label="Primary" className="hidden items-center gap-7 text-sm text-[#64748B] dark:text-[#94A3B8] md:flex">
            <Link to="/#home" className="hover:text-[#0F172A] dark:hover:text-white">Home</Link>
            <Link to="/#features" className="hover:text-[#0F172A] dark:hover:text-white">Features</Link>
            <Link to="/#how-it-works" className="hover:text-[#0F172A] dark:hover:text-white">How It Works</Link>
            <Link to="/#security" className="hover:text-[#0F172A] dark:hover:text-white">Security</Link>
          </nav>
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
              title={`Current theme: ${theme}`}
              className="rounded-lg border border-[#E2E8F0] bg-white p-2 text-[#64748B] transition-colors hover:text-[#0F172A] dark:border-[#263750] dark:bg-[#101C30] dark:text-[#94A3B8] dark:hover:text-white"
            >
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <Link to="/login" className="rounded-lg px-3.5 py-2 text-sm font-medium text-[#0F172A] hover:bg-slate-200/60 dark:text-slate-200 dark:hover:bg-slate-800">
              Login
            </Link>
            <Link
              to="/register"
              className="rounded-lg bg-gradient-to-r from-[#2563EB] to-[#06B6D4] px-4 py-2 text-sm font-medium text-white shadow-lg shadow-blue-500/25 hover:opacity-95"
            >
              Sign Up
            </Link>
          </div>
        </div>
      </header>

      <main className="relative flex flex-1 items-center justify-center overflow-hidden px-4 py-10 sm:px-8">
        <div aria-hidden="true" className="pointer-events-none absolute -left-40 -top-40 h-96 w-96 rounded-full bg-[#2563EB]/20 blur-3xl" />
        <div aria-hidden="true" className="pointer-events-none absolute -bottom-40 -right-40 h-96 w-96 rounded-full bg-[#7C3AED]/20 blur-3xl" />

        <div className="relative z-10 grid w-full max-w-5xl overflow-hidden rounded-[20px] border border-[#E2E8F0] bg-white shadow-xl shadow-blue-950/5 backdrop-blur-xl transition-colors dark:border-slate-800/80 dark:bg-[#101C30]/95 dark:shadow-blue-950/50 lg:grid-cols-2">
          {/* Left Panel */}
          <section className="hidden flex-col justify-between border-r border-[#E2E8F0] bg-gradient-to-br from-[#F8FAFC] via-white to-[#EFF6FF] p-10 dark:border-slate-800/80 dark:from-[#0B1424] dark:via-[#101C30] dark:to-[#070F1D] lg:flex">
            <div className="my-auto py-4">
              <div className="mb-6 overflow-hidden rounded-2xl border border-[#E2E8F0] bg-[#070F1D] shadow-sm dark:border-slate-800">
                <img
                  src="/assets/hero-shield.jpg"
                  alt="Privacy Shield AI 3D cybersecurity shield"
                  className="h-56 w-full object-cover object-center"
                />
              </div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-[0.2em] text-[#0891B2] dark:text-[#06B6D4]">
                Enterprise AI Security
              </p>
              <h2 className="text-3xl font-semibold leading-tight tracking-tight text-[#0F172A] dark:text-white">
                Privacy starts with intelligence.
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-[#64748B] dark:text-[#94A3B8]">
                Analyze sensitive information, protect your documents, and govern AI interactions with confidence.
              </p>
              <ul className="mt-6 space-y-3 text-sm text-[#334155] dark:text-slate-200">
                <li className="flex items-center gap-3">
                  <FileCheck2 className="h-4 w-4 shrink-0 text-[#0891B2] dark:text-[#06B6D4]" />
                  Privacy-aware document intelligence
                </li>
                <li className="flex items-center gap-3">
                  <LockKeyhole className="h-4 w-4 shrink-0 text-[#2563EB]" />
                  Organization-scoped access
                </li>
                <li className="flex items-center gap-3">
                  <Sparkles className="h-4 w-4 shrink-0 text-[#7C3AED]" />
                  Human-controlled AI governance
                </li>
              </ul>
            </div>
            <p className="text-xs text-[#64748B] dark:text-[#94A3B8]">
              Zero-trust document protection · Fail-closed authorization
            </p>
          </section>

          {/* Right Panel */}
          <section className="flex flex-col justify-center bg-white px-6 py-10 dark:bg-[#101C30]/70 sm:px-10">
            <div className="mb-8">
              <h1 className="text-2xl font-semibold tracking-tight text-[#0F172A] dark:text-white">{title}</h1>
              <p className="mt-2 text-sm leading-relaxed text-[#64748B] dark:text-[#94A3B8]">{subtitle}</p>
            </div>
            {children}
            <div className="mt-6 text-center text-sm text-[#64748B] dark:text-[#94A3B8] [&_a]:font-medium [&_a]:text-[#2563EB] dark:[&_a]:text-[#06B6D4] [&_a]:hover:underline">
              {footer}
            </div>
          </section>
        </div>
      </main>

      <Footer />
      <ScrollToTop />
    </div>
  );
}
