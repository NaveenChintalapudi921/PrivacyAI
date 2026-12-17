import { useState } from 'react';
import { AlertTriangle, Bot, CheckCircle2, ShieldAlert, ShieldCheck, XCircle } from 'lucide-react';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';

export interface InlineApprovalInfo {
  id: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'EXPIRED' | string;
  reason?: string;
  expiresAt?: string;
  documentName?: string;
  agentName?: string;
  operation?: string;
  canDecide: boolean;
}

export interface WorkspaceMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  agentName?: string;
  status?: 'loading' | 'done' | 'error';
  executionId?: string;
  timestamp: string;
  attachmentName?: string;
  approval?: InlineApprovalInfo;
  unassignedDocumentId?: string;
}

interface WorkspaceChatProps {
  messages: WorkspaceMessage[];
  availableDepartments?: string[];
  onRetry?: () => void;
  onAssignDepartment?: (documentId: string, department: string) => Promise<void>;
  onDecideApproval?: (approvalId: string, decision: 'APPROVED' | 'REJECTED', reason: string) => Promise<void>;
}

export function WorkspaceChat({ messages, availableDepartments = [], onRetry, onAssignDepartment, onDecideApproval }: WorkspaceChatProps) {
  const [rejectingId, setRejectingId] = useState<string | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);
  const [deptChoice, setDeptChoice] = useState<Record<string, string>>({});

  if (!messages.length) return null;

  return (
    <div className="mb-4 space-y-4" aria-label="Conversation">
      {messages.map((msg) => (
        <div key={msg.id} className={msg.role === 'user' ? 'flex justify-end' : 'flex items-start gap-3'}>
          {msg.role === 'assistant' && (
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400">
              {msg.status === 'error' ? <ShieldAlert className="h-4 w-4 text-rose-500" /> : <Bot className="h-4 w-4" />}
            </span>
          )}
          <div
            className={
              msg.role === 'user'
                ? 'max-w-[80%] rounded-2xl rounded-br-sm bg-emerald-600 px-4 py-2.5 text-sm text-white shadow-sm'
                : `min-w-0 flex-1 rounded-2xl rounded-tl-sm border p-4 shadow-sm ${
                    msg.status === 'error'
                      ? 'border-rose-200 bg-rose-50 text-rose-800 dark:border-rose-800 dark:bg-rose-950/30 dark:text-rose-200'
                      : 'border-slate-200 bg-white text-slate-900 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100'
                  }`
            }
          >
            {msg.role === 'assistant' && (
              <div className="mb-1 flex items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-wider text-emerald-700 dark:text-emerald-400">
                <span>{msg.agentName} · {msg.timestamp}</span>
                {msg.status === 'done' && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />}
                {msg.status === 'error' && <AlertTriangle className="h-3.5 w-3.5 text-rose-500" />}
              </div>
            )}
            {msg.attachmentName && (
              <p className="mb-1 text-xs opacity-80">Attached: {msg.attachmentName}</p>
            )}
            {msg.status === 'loading' && !msg.content && !msg.approval ? (
              <div className="flex items-center gap-2 text-sm text-slate-500">
                <LoadingSpinner size="sm" />
                <span>Validating permissions &amp; running Privacy Gateway…</span>
              </div>
            ) : (
              <div className="space-y-2">
                {msg.status === 'loading' && (
                  <div className="flex items-center gap-2 text-xs font-medium text-amber-600 dark:text-amber-400">
                    <LoadingSpinner size="sm" />
                    <span>In progress…</span>
                  </div>
                )}
                <p className="whitespace-pre-wrap text-sm leading-6">{msg.content}</p>
                {msg.status === 'error' && msg.unassignedDocumentId && onAssignDepartment && (
                  <div className="mt-3 flex flex-wrap items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs dark:border-amber-800/60 dark:bg-amber-950/20">
                    <select
                      aria-label="Assign document department"
                      value={deptChoice[msg.id] || availableDepartments[0] || ''}
                      onChange={(e) => setDeptChoice((prev) => ({ ...prev, [msg.id]: e.target.value }))}
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-900"
                    >
                      {availableDepartments.map((d) => (
                        <option key={d} value={d}>{d.toUpperCase()}</option>
                      ))}
                    </select>
                    <button
                      type="button"
                      disabled={busyId === msg.unassignedDocumentId || !(deptChoice[msg.id] || availableDepartments[0])}
                      onClick={async () => {
                        const dept = deptChoice[msg.id] || availableDepartments[0];
                        if (!dept) return;
                        setBusyId(msg.unassignedDocumentId!);
                        try {
                          await onAssignDepartment(msg.unassignedDocumentId!, dept);
                        } finally {
                          setBusyId(null);
                        }
                      }}
                      className="rounded-lg bg-emerald-600 px-3 py-1 font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                    >
                      Assign Department
                    </button>
                  </div>
                )}
                {msg.approval && (
                  <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50/70 p-3 text-xs dark:border-amber-800/60 dark:bg-amber-950/20">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-amber-800 dark:text-amber-300">
                        Approval: {msg.approval.status}
                      </span>
                      {msg.approval.status === 'PENDING' && msg.approval.canDecide && onDecideApproval && (
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            disabled={busyId === msg.approval.id}
                            onClick={async () => {
                              setBusyId(msg.approval!.id);
                              try {
                                await onDecideApproval(msg.approval!.id, 'APPROVED', 'Approved inline from Agent Workspace');
                              } finally {
                                setBusyId(null);
                              }
                            }}
                            className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                          >
                            <ShieldCheck className="h-3.5 w-3.5" /> Approve
                          </button>
                          <button
                            type="button"
                            disabled={busyId === msg.approval.id}
                            onClick={() => { setRejectingId(msg.approval!.id); setRejectReason(''); }}
                            className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-2.5 py-1 font-medium text-white hover:bg-rose-500 disabled:opacity-50"
                          >
                            <XCircle className="h-3.5 w-3.5" /> Reject
                          </button>
                        </div>
                      )}
                    </div>
                    {rejectingId === msg.approval.id && (
                      <div className="mt-2 space-y-2">
                        <input
                          type="text"
                          value={rejectReason}
                          onChange={(e) => setRejectReason(e.target.value)}
                          placeholder="Rejection reason (min 8 chars)..."
                          className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
                        />
                        <div className="flex gap-2">
                          <button
                            type="button"
                            disabled={rejectReason.trim().length < 8 || busyId === msg.approval.id}
                            onClick={async () => {
                              setBusyId(msg.approval!.id);
                              try {
                                await onDecideApproval!(msg.approval!.id, 'REJECTED', rejectReason.trim());
                                setRejectingId(null);
                              } finally {
                                setBusyId(null);
                              }
                            }}
                            className="rounded-lg bg-rose-600 px-2.5 py-1 font-medium text-white disabled:opacity-50"
                          >
                            Confirm Reject
                          </button>
                          <button type="button" onClick={() => setRejectingId(null)} className="text-slate-600 underline">Cancel</button>
                        </div>
                      </div>
                    )}
                  </div>
                )}
                {msg.status === 'error' && onRetry && (
                  <button type="button" onClick={onRetry} className="text-xs font-medium text-rose-700 underline dark:text-rose-300">
                    Retry
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
