import { Link } from 'react-router-dom';
import { Footer } from '@components/layout/Footer';
import { ScrollToTop } from '@components/shared/ScrollToTop';
import { useTheme } from '@hooks/useTheme';
import { Moon, Sun } from 'lucide-react';
import {
  Activity,
  ArrowRight,
  Bot,
  FileSearch,
  Lock,
  MessageSquareText,
  Shield,
  ShieldCheck,
  UploadCloud,
} from 'lucide-react';

const FEATURES = [
  {
    title: 'Intelligent AI Agents',
    description: 'Deploy purpose-built agents for HR, Finance, Legal, and Security workflows.',
    icon: Bot,
  },
  {
    title: 'Secure Document Processing',
    description: 'Extract, analyze, and protect sensitive PII and confidential records locally.',
    icon: FileSearch,
  },
  {
    title: 'Role-Based Access Control',
    description: 'Enforce organization and department-level permissions for every user and agent.',
    icon: Lock,
  },
  {
    title: 'Context-Aware Q&A',
    description: 'Ask natural-language questions grounded strictly in authorized documents.',
    icon: MessageSquareText,
  },
  {
    title: 'Enterprise Data Privacy',
    description: 'Fail-closed authorization ensures unauthorized records never reach an LLM.',
    icon: ShieldCheck,
  },
  {
    title: 'Access Monitoring',
    description: 'Track document processing, approvals, and agent executions with audit logs.',
    icon: Activity,
  },
];

const STEPS = [
  { step: '01', title: 'Upload enterprise documents', desc: 'Upload TXT, PDF, DOCX, or CSV files into your organization.', icon: UploadCloud },
  { step: '02', title: 'Process & organize', desc: 'Detect sensitive entities and classify privacy risk.', icon: FileSearch },
  { step: '03', title: 'Apply permissions', desc: 'Enforce user and agent-level department boundaries.', icon: Lock },
  { step: '04', title: 'Ask & receive answers', desc: 'Query authorized documents in the conversational workspace.', icon: Bot },
];

export function LandingPage() {
  const { theme, toggleTheme } = useTheme();
  return (
    <div className="relative min-h-screen overflow-x-hidden bg-[#F8FAFC] text-[#0F172A] transition-colors selection:bg-cyan-500/30 dark:bg-[#080F1D] dark:text-[#F8FAFC]">
      <div aria-hidden="true" className="pointer-events-none fixed inset-x-0 top-0 -z-0 h-[520px] bg-[radial-gradient(ellipse_at_top_left,rgba(37,99,235,0.10),transparent_55%),radial-gradient(ellipse_at_top_right,rgba(124,58,237,0.08),transparent_55%)] dark:bg-[radial-gradient(ellipse_at_top_left,rgba(37,99,235,0.18),transparent_55%),radial-gradient(ellipse_at_top_right,rgba(124,58,237,0.15),transparent_55%)]" />
      {/* Liquid Glass Capsule Navbar */}
      <header className="sticky top-5 z-30 mx-auto w-full max-w-7xl px-4 sm:px-8">
        <div className="flex h-[76px] items-center justify-between rounded-[36px] border border-white/75 bg-white/70 px-6 shadow-[inset_0_1px_1px_rgba(255,255,255,0.85),0_12px_36px_rgba(37,99,235,0.12)] backdrop-blur-2xl backdrop-saturate-[180%] transition-all dark:border-white/15 dark:bg-[rgba(12,22,40,0.68)] dark:shadow-[inset_0_1px_1px_rgba(255,255,255,0.12),0_16px_40px_rgba(6,182,212,0.12)] sm:px-9">
          <Link to="/" className="flex items-center gap-2.5 text-lg font-semibold text-[#0F172A] dark:text-white">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 via-cyan-500 to-violet-600 shadow-lg shadow-blue-500/25">
              <Shield className="h-5 w-5 text-white" />
            </span>
            Privacy Shield AI
          </Link>
          <nav aria-label="Primary" className="hidden items-center gap-7 text-sm text-[#64748B] dark:text-[#94A3B8] md:flex">
            <a href="#home" className="hover:text-[#0F172A] dark:hover:text-white">Home</a>
            <a href="#features" className="hover:text-[#0F172A] dark:hover:text-white">Features</a>
            <a href="#how-it-works" className="hover:text-[#0F172A] dark:hover:text-white">How It Works</a>
            <a href="#security" className="hover:text-[#0F172A] dark:hover:text-white">Security</a>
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
              className="rounded-lg bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2 text-sm font-medium text-white shadow-lg shadow-blue-500/25 hover:opacity-95"
            >
              Sign Up
            </Link>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section id="home" className="relative px-4 py-20 sm:px-8 lg:py-28">
        <div className="relative mx-auto grid max-w-7xl items-center gap-12 lg:grid-cols-2">
          <div>
            <span className="inline-flex items-center gap-2 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3.5 py-1 text-xs font-medium text-[#0891B2] dark:text-cyan-300">
              <ShieldCheck className="h-3.5 w-3.5" />
              Enterprise AI Privacy & Governance
            </span>
            <h1 className="mt-5 text-4xl font-bold tracking-tight text-[#0F172A] dark:text-white sm:text-5xl lg:text-6xl">
              Your Data. Your Privacy. Your Control.
            </h1>
            <p className="mt-4 text-lg font-medium text-[#0891B2] dark:text-cyan-300">
              Intelligent AI Agents. Secure Enterprise Intelligence.
            </p>
            <p className="mt-4 max-w-xl text-base leading-relaxed text-[#64748B] dark:text-slate-300">
              Privacy Shield AI transforms enterprise document intelligence with AI-powered question answering, secure information access and role-based permissions.
            </p>
            <div className="mt-8 flex flex-wrap gap-3.5">
              <Link
                to="/register"
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#2563EB] via-[#06B6D4] to-[#7C3AED] px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-500/30 hover:opacity-95"
              >
                Get Started <ArrowRight className="h-4 w-4" />
              </Link>
              <a
                href="#features"
                className="inline-flex items-center gap-2 rounded-xl border border-[#E2E8F0] bg-white px-6 py-3 text-sm font-semibold text-[#0F172A] shadow-sm hover:bg-[#F1F5F9] dark:border-slate-700 dark:bg-slate-900/70 dark:text-slate-200 dark:hover:border-slate-500"
              >
                Explore Platform
              </a>
            </div>
          </div>

          <div className="flex justify-center">
            <div className="relative w-full max-w-lg overflow-hidden rounded-3xl border border-[#E2E8F0] bg-white shadow-2xl dark:border-[#263750] dark:bg-[#101C30]">
              <img
                src="/assets/hero-human-ai.jpg"
                alt="Business professional interacting with Privacy Shield AI analytics on a laptop"
                className="h-auto w-full object-cover"
              />
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="mx-auto max-w-7xl px-4 py-20 sm:px-8">
        <div className="text-center">
          <h2 className="text-3xl font-bold text-[#0F172A] dark:text-white">Enterprise-Grade Capabilities</h2>
          <p className="mt-3 text-[#64748B] dark:text-slate-400">Built for organizations that require strict document boundaries and AI governance.</p>
        </div>
        <div className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ title, description, icon: Icon }) => (
            <div
              key={title}
              className="rounded-2xl border border-[#E2E8F0] bg-white p-6 shadow-sm transition-all hover:-translate-y-0.5 hover:border-cyan-500/40 dark:border-[#263750] dark:bg-[#101C30]"
            >
              <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-blue-500/10 text-[#0891B2] dark:text-cyan-400">
                <Icon className="h-5 w-5" />
              </span>
              <h3 className="mt-4 text-lg font-semibold text-[#0F172A] dark:text-white">{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-[#64748B] dark:text-slate-400">{description}</p>
            </div>
          ))}
        </div>
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="border-y border-[#E2E8F0] bg-[#F1F5F9] px-4 py-20 dark:border-[#263750] dark:bg-[#0B1424] sm:px-8">
        <div className="mx-auto max-w-7xl">
          <h2 className="text-center text-3xl font-bold text-[#0F172A] dark:text-white">How It Works</h2>
          <div className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map(({ step, title, desc, icon: Icon }) => (
              <div key={step} className="rounded-2xl border border-[#E2E8F0] bg-white p-6 shadow-sm dark:border-[#263750] dark:bg-[#101C30]">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold tracking-widest text-[#0891B2] dark:text-cyan-400">{step}</span>
                  <Icon className="h-5 w-5 text-[#2563EB] dark:text-blue-400" />
                </div>
                <h3 className="mt-4 text-base font-semibold text-[#0F172A] dark:text-white">{title}</h3>
                <p className="mt-2 text-sm text-[#64748B] dark:text-slate-400">{desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Product Showcase */}
      <section className="mx-auto max-w-6xl px-4 py-20 sm:px-8">
        <div className="overflow-hidden rounded-3xl border border-[#E2E8F0] bg-white p-3 shadow-xl dark:border-[#263750] dark:bg-[#101C30]">
          <img
            src="/assets/product-showcase.jpg"
            alt="Privacy Shield AI workspace, document intelligence, and risk analytics preview"
            className="h-auto w-full rounded-2xl object-cover"
          />
        </div>
      </section>

      {/* Human-AI Collaboration */}
      <section className="mx-auto max-w-6xl px-4 py-20 sm:px-8">
        <div className="grid items-center gap-10 lg:grid-cols-2">
          <div>
            <span className="inline-flex items-center gap-2 rounded-full border border-blue-500/30 bg-blue-500/10 px-3 py-1 text-xs font-medium text-[#2563EB] dark:text-blue-400">
              Human-AI Collaboration
            </span>
            <h2 className="mt-4 text-3xl font-bold text-[#0F172A] dark:text-white">
              Empowering People with Secure AI Intelligence
            </h2>
            <p className="mt-3 text-[#64748B] dark:text-slate-400">
              Bring people, enterprise knowledge and intelligent AI agents together in one privacy-conscious workspace.
            </p>
          </div>
          <div className="overflow-hidden rounded-3xl border border-[#E2E8F0] bg-white shadow-xl dark:border-[#263750] dark:bg-[#101C30]">
            <img
              src="/assets/team-collaboration.jpg"
              alt="Diverse enterprise professionals collaborating around a laptop in a modern office"
              className="h-auto w-full object-cover"
            />
          </div>
        </div>
      </section>

      {/* Security & Final CTA */}
      <section id="security" className="mx-auto max-w-6xl px-4 py-20 sm:px-8">
        <div className="grid items-center gap-10 lg:grid-cols-2">
          <div className="overflow-hidden rounded-3xl border border-[#E2E8F0] bg-white shadow-xl dark:border-[#263750] dark:bg-[#101C30]">
            <img
              src="/assets/security-team.jpg"
              alt="Cybersecurity professionals monitoring enterprise access control and data protection"
              className="h-auto w-full object-cover"
            />
          </div>
          <div>
            <h2 className="text-3xl font-bold text-[#0F172A] dark:text-white">Make Enterprise Intelligence More Secure.</h2>
            <p className="mt-3 text-[#64748B] dark:text-slate-400">
              Experience intelligent document access with privacy at its core—authentication, role-based document access, and agent-level restrictions enforced before any LLM call.
            </p>
            <div className="mt-8 flex flex-wrap gap-4">
              <Link
                to="/register"
                className="rounded-xl bg-gradient-to-r from-[#2563EB] via-[#06B6D4] to-[#7C3AED] px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-500/25"
              >
                Create Your Account
              </Link>
              <Link
                to="/login"
                className="rounded-xl border border-[#E2E8F0] bg-white px-6 py-3 text-sm font-semibold text-[#0F172A] shadow-sm hover:bg-[#F1F5F9] dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:border-slate-500"
              >
                Login
              </Link>
            </div>
          </div>
        </div>
      </section>

      <Footer />
      <ScrollToTop />
    </div>
  );
}
