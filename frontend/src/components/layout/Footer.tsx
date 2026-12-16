import { Link } from 'react-router-dom';
import { Shield } from 'lucide-react';

export function Footer() {
  return (
    <footer className="relative overflow-hidden border-t border-[#E2E8F0] bg-[#F1F5F9] text-[#64748B] transition-colors dark:border-slate-800/80 dark:bg-[#091426] dark:text-slate-300">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-24 left-1/3 h-56 w-96 rounded-full bg-blue-600/10 blur-3xl"
      />
      <div className="relative mx-auto max-w-7xl px-4 py-12 sm:px-8">
        <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          {/* Column 1 – Brand */}
          <div className="space-y-3">
            <Link to="/" className="flex items-center gap-2.5 text-base font-semibold text-[#0F172A] dark:text-white">
              <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-[#2563EB] via-[#06B6D4] to-[#7C3AED]">
                <Shield className="h-4 w-4 text-white" />
              </span>
              Privacy Shield AI
            </Link>
            <p className="text-xs leading-relaxed text-[#64748B] dark:text-slate-400">
              Intelligent AI Agents. Secure Enterprise Intelligence. Protecting enterprise information through privacy-aware AI.
            </p>
          </div>

          {/* Column 2 – Product */}
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-[#0F172A] dark:text-white">Product</h3>
            <ul className="space-y-2 text-xs text-[#64748B] dark:text-slate-400">
              <li><Link to="/#home" className="transition-colors hover:text-[#0891B2] dark:hover:text-[#06B6D4]">Home</Link></li>
              <li><Link to="/#features" className="transition-colors hover:text-[#0891B2] dark:hover:text-[#06B6D4]">Features</Link></li>
              <li><Link to="/#how-it-works" className="transition-colors hover:text-[#0891B2] dark:hover:text-[#06B6D4]">How It Works</Link></li>
              <li><Link to="/#security" className="transition-colors hover:text-[#0891B2] dark:hover:text-[#06B6D4]">Security</Link></li>
            </ul>
          </div>

          {/* Column 3 – Account */}
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-[#0F172A] dark:text-white">Account</h3>
            <ul className="space-y-2 text-xs text-[#64748B] dark:text-slate-400">
              <li><Link to="/login" className="transition-colors hover:text-[#0891B2] dark:hover:text-[#06B6D4]">Login</Link></li>
              <li><Link to="/register" className="transition-colors hover:text-[#0891B2] dark:hover:text-[#06B6D4]">Create Account</Link></li>
              <li><Link to="/workspace" className="transition-colors hover:text-[#0891B2] dark:hover:text-[#06B6D4]">Workspace</Link></li>
            </ul>
          </div>

          {/* Column 4 – Resources & Legal */}
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-[#0F172A] dark:text-white">Resources & Legal</h3>
            <ul className="space-y-2 text-xs text-[#64748B] dark:text-slate-400">
              <li><Link to="/#features" className="transition-colors hover:text-[#0891B2] dark:hover:text-[#06B6D4]">Documentation</Link></li>
              <li><Link to="/#security" className="transition-colors hover:text-[#0891B2] dark:hover:text-[#06B6D4]">Privacy Policy</Link></li>
              <li><Link to="/#security" className="transition-colors hover:text-[#0891B2] dark:hover:text-[#06B6D4]">Terms of Service</Link></li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-wrap items-center justify-between gap-4 border-t border-[#E2E8F0] pt-6 text-xs text-[#64748B] dark:border-slate-800/80 dark:text-slate-500">
          <p>© {new Date().getFullYear()} Privacy Shield AI. All rights reserved.</p>
          <p className="text-[#64748B] dark:text-slate-400">Zero-trust document intelligence</p>
        </div>
      </div>
    </footer>
  );
}
