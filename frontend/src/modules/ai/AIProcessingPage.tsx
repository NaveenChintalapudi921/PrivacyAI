import axios from 'axios';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Shield, Upload, FileText, Download, ScanLine, CheckCircle2, Clock3 } from 'lucide-react';
import { aiApi } from '@services/api/aiApi';
import type { AIJob, AIReport, CopilotResponse, ProtectedDocument } from '../../types/ai';
import { PageContainer, PageHeader } from '@components/layout/PageLayout';
import { Button } from '@components/ui/button';
import { LoadingSpinner } from '@components/shared/LoadingSpinner';
import { ErrorState } from '@components/shared/ErrorState';
import { EmptyState } from '@components/shared/EmptyState';
import { StatusBadge } from '@components/shared/StatusBadge';
import { DataTable } from '@components/shared/DataTable';
import { useActiveOrganization } from '@services/organization';

const TERMINAL_STATUSES: AIJob['status'][] = [
  'COMPLETED',
  'REVIEW_REQUIRED',
  'FAILED',
  'CANCELLED',
];
const ALLOWED_EXTENSIONS = new Set(['txt', 'pdf', 'docx', 'csv']);

type ApiErrorPayload = {
  detail?: string;
  error_code?: string;
  file?: string[];
};

function getErrorMessage(error: unknown) {
  if (axios.isAxiosError<ApiErrorPayload>(error)) {
    const data = error.response?.data;
    if (typeof data?.detail === 'string') return data.detail;
    if (typeof data?.error_code === 'string') {
      return data.error_code.replace(/_/g, ' ').toLowerCase();
    }
    if (Array.isArray(data?.file) && data.file.length > 0) return data.file[0];
  }
  return error instanceof Error ? error.message : 'The request could not be completed.';
}

function isTerminal(status: AIJob['status']) {
  return TERMINAL_STATUSES.includes(status);
}

export function AIProcessingPage() {
  const organizationId = useActiveOrganization();
  const active = useRef(true);
  const [searchParams] = useSearchParams();
  const selectedJobId = searchParams.get('job');
  const [file, setFile] = useState<File | null>(null);
  const [document, setDocument] = useState<ProtectedDocument | null>(null);
  const [job, setJob] = useState<AIJob | null>(null);
  const [report, setReport] = useState<AIReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState('');
  const [statusMessage, setStatusMessage] = useState('');
  const [placeholder, setPlaceholder] = useState('');
  const [restoredValue, setRestoredValue] = useState('');
  const [downloadMessage, setDownloadMessage] = useState('');
  const [copilotQuestion, setCopilotQuestion] = useState('');
  const [copilotResponse, setCopilotResponse] = useState<CopilotResponse | null>(null);
  const [copilotLoading, setCopilotLoading] = useState(false);
  const [copilotError, setCopilotError] = useState('');
  const [dragging, setDragging] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);

  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);

  useEffect(() => {
    if (!selectedJobId) return;
    let active = true;
    setLoading(true);
    setError('');
    setReport(null);
    setDocument(null);
    setJob(null);
    setStatusMessage('');
    const loadJob = async () => {
      try {
        const response = await aiApi.getJob(selectedJobId);
        if (!active) return;
        setJob(response.data);
        if (['COMPLETED', 'REVIEW_REQUIRED'].includes(response.data.status)) {
          const savedReport = await aiApi.report(selectedJobId);
          if (active) setReport(savedReport.data);
        }
      } catch (caught) {
        if (active) setError(getErrorMessage(caught));
      } finally {
        if (active) setLoading(false);
      }
    };
    void loadJob();
    return () => { active = false; };
  }, [selectedJobId]);

  const selectFile = (selected: File | null) => {
    setError('');
    setStatusMessage('');
    setReport(null);
    setJob(null);
    setDocument(null);
    setFile(null);
    setDownloadMessage('');
    setCopilotQuestion('');
    setCopilotResponse(null);
    setCopilotError('');
    setRestoredValue('');
    setUploadProgress(null);
    if (!selected) return;

    const extension = selected.name.split('.').pop()?.toLowerCase() || '';
    if (!ALLOWED_EXTENSIONS.has(extension)) {
      setError('Choose a TXT, PDF, DOCX, or CSV document.');
      return;
    }
    setFile(selected);
  };

  const processDocument = async () => {
    if (!file || loading) return;
    setLoading(true);
    setError('');
    setReport(null);
    setCopilotResponse(null);
    setCopilotError('');
    setDocument(null);
    setJob(null);
    setUploadProgress(null);
    setStatusMessage('Uploading the document to private application storage…');

    try {
      const upload = await aiApi.upload(file, setUploadProgress, organizationId || undefined);
      if (!active.current) return;
      setDocument(upload.data.document);
      setStatusMessage('Starting the local protection pipeline…');
      const started = await aiApi.startJob(upload.data.document.id, 'LOCAL_ONLY', 'ollama', false);
      if (!active.current) return;
      let current = started.data;
      setJob(current);

      for (let attempt = 0; attempt < 60 && !isTerminal(current.status); attempt += 1) {
        await new Promise<void>((resolve) => window.setTimeout(resolve, 1000));
        if (!active.current) return;
        current = (await aiApi.getJob(current.id)).data;
        if (!active.current) return;
        setJob(current);
      }

      if (!isTerminal(current.status)) {
        setStatusMessage('Processing is still running. You can wait here or cancel the job.');
        return;
      }

      let completedReport: AIReport | null = null;
      if (current.status === 'COMPLETED' || current.status === 'REVIEW_REQUIRED') {
        const reportResponse = await aiApi.report(current.id);
        completedReport = reportResponse.data;
        setReport(completedReport);
      }

      if (current.status === 'COMPLETED') {
        setStatusMessage('Processing finished. Download is enabled only when the server reports a verified, released output.');
      } else if (current.status === 'REVIEW_REQUIRED') {
        setStatusMessage(
          completedReport?.approval?.status === 'PENDING'
            ? 'A verified output is awaiting an authorized organization reviewer. Download remains disabled until approval.'
            : 'Processing requires additional review or has a blocking policy condition. Protected download remains disabled.',
        );
      } else if (current.status === 'CANCELLED') {
        setStatusMessage('The processing job was cancelled.');
      } else {
        setStatusMessage('Processing failed. No protected download is available.');
        setError(current.error_code || 'The document could not be processed.');
      }
    } catch (caught) {
      setError(getErrorMessage(caught));
      setStatusMessage('');
    } finally {
      setLoading(false);
    }
  };

  const cancelProcessing = async () => {
    if (!job || isTerminal(job.status)) return;
    setCancelling(true);
    setError('');
    try {
      const response = await aiApi.cancelJob(job.id);
      setJob(response.data);
      setStatusMessage(
        response.data.status === 'CANCELLED'
          ? 'The processing job was cancelled.'
          : 'The job is already being finalized and could not be cancelled.',
      );
    } catch (caught) {
      setError(getErrorMessage(caught));
    } finally {
      setCancelling(false);
    }
  };

  const refreshJobStatus = async () => {
    if (!job) return;
    setError('');
    try {
      const current = (await aiApi.getJob(job.id)).data;
      setJob(current);
      if (current.status === 'COMPLETED' || current.status === 'REVIEW_REQUIRED') {
        const response = await aiApi.report(current.id);
        setReport(response.data);
      }
      if (isTerminal(current.status)) {
        setStatusMessage(
          current.status === 'COMPLETED'
            ? 'Processing finished. Download is enabled only when the server reports a verified, released output.'
            : current.status === 'REVIEW_REQUIRED'
              ? 'Processing needs review. Check the approval state before attempting release.'
              : `The job is ${current.status.toLowerCase()}.`,
        );
      }
    } catch (caught) {
      setError(getErrorMessage(caught));
    }
  };

  const downloadProtected = async () => {
    const documentId = document?.id || report?.document_id;
    if (
      !documentId
      || job?.status !== 'COMPLETED'
      || report?.verification_status !== 'PASSED'
      || report.release_status !== 'READY'
    ) return;
    setError('');
    setDownloadMessage('');
    try {
      const response = await aiApi.download(documentId);
      const url = URL.createObjectURL(response.data);
      const link = window.document.createElement('a');
      link.href = url;
      link.download = 'protected-document.txt';
      window.document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setDownloadMessage('Protected document download started.');
    } catch (caught) {
      setError(getErrorMessage(caught));
    }
  };

  const askCopilot = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!job || !copilotQuestion.trim() || copilotLoading) return;
    setCopilotLoading(true);
    setCopilotError('');
    setCopilotResponse(null);
    try {
      const response = await aiApi.copilot(job.id, copilotQuestion.trim());
      setCopilotResponse(response.data);
    } catch (caught) {
      setCopilotError(getErrorMessage(caught));
    } finally {
      setCopilotLoading(false);
    }
  };

  const restorePseudonym = async () => {
    const documentId = document?.id || report?.document_id;
    if (!documentId || !placeholder.trim()) return;
    setError('');
    setRestoredValue('');
    try {
      const response = await aiApi.restore(documentId, placeholder.trim());
      setRestoredValue(response.data.restored_value);
    } catch (caught) {
      setError(getErrorMessage(caught));
    }
  };

  return (
    <PageContainer>
      <PageHeader
        title="Privacy Studio"
        subtitle="Local-first document protection and privacy analysis."
        action={
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-700 dark:text-emerald-300">
            <Shield className="h-3.5 w-3.5" />
            Local-first processing
          </span>
        }
      />
      <div className="page-content pb-0">
        <ol
          aria-label="Document protection workflow"
          className="grid gap-2 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-[#111C32]/90 sm:grid-cols-5"
        >
          {[
            { label: '1. Upload document', done: Boolean(document), active: Boolean(loading && !document) },
            { label: '2. Analyze sensitive info', done: Boolean(report || job?.status === 'COMPLETED' || job?.status === 'REVIEW_REQUIRED'), active: Boolean(job && !isTerminal(job.status)) },
            { label: '3. Assess privacy risk', done: Boolean(report?.risk_level), active: false },
            { label: '4. Apply protection', done: job?.status === 'COMPLETED', active: false },
            { label: '5. Verify protected output', done: report?.verification_status === 'PASSED', active: false, failed: job?.status === 'FAILED' || report?.verification_status === 'FAILED' },
          ].map((step) => (
            <li
              key={step.label}
              className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-xs font-medium transition-colors ${
                step.failed
                  ? 'border-red-500/30 bg-red-500/10 text-red-700 dark:text-red-300'
                  : step.done
                    ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                    : step.active
                      ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                      : 'border-slate-200 bg-slate-50 text-slate-500 dark:border-slate-700/70 dark:bg-slate-900/40 dark:text-slate-400'
              }`}
            >
              {step.done ? <CheckCircle2 className="h-3.5 w-3.5 shrink-0" /> : <Clock3 className="h-3.5 w-3.5 shrink-0" />}
              <span className="truncate">{step.label}</span>
            </li>
          ))}
        </ol>
      </div>
      <div className="page-content">
        {error && <ErrorState title="Processing Error" message={error} />}

        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
          <section className="surface min-w-0 p-5">
            <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold text-slate-900 dark:text-slate-100">
              <Upload className="h-5 w-5 text-emerald-600 dark:text-emerald-400" /> Document
            </h2>
            <div
              onDragOver={(event) => { event.preventDefault(); if (!loading && (!job || isTerminal(job.status))) setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                if (!loading && (!job || isTerminal(job.status))) selectFile(event.dataTransfer.files[0] || null);
              }}
              className={`relative rounded-xl border-2 border-dashed px-4 py-8 text-center transition-colors ${dragging ? 'border-emerald-500 bg-emerald-500/10' : 'border-slate-300 bg-slate-50 hover:border-emerald-400 hover:bg-emerald-50/40 dark:border-slate-600 dark:bg-slate-900/50 dark:hover:border-emerald-500/60'}`}
            >
              <Upload className="mx-auto mb-3 h-7 w-7 text-emerald-600 dark:text-emerald-400" />
              <label htmlFor="privacy-document" className="cursor-pointer text-sm font-medium text-slate-900 dark:text-slate-100">
                Select a TXT, PDF, DOCX, or CSV file
              </label>
              <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">Drop a document here or browse files</p>
              <input
              id="privacy-document"
              type="file"
              accept=".txt,.pdf,.docx,.csv"
              onChange={(event) => selectFile(event.target.files?.[0] || null)}
              disabled={loading || !!job && !isTerminal(job.status)}
              className="absolute inset-0 h-full w-full cursor-pointer opacity-0 focus:opacity-100"
            />
            </div>
            {file && <div className="mt-3 flex min-w-0 items-center gap-3 rounded-lg border border-slate-700 p-3"><FileText className="h-5 w-5 shrink-0 text-emerald-400" /><div className="min-w-0"><p className="truncate text-sm text-slate-200">Selected: {file.name}</p><p className="mt-1 text-xs text-slate-400">{(file.size / 1024).toFixed(1)} KB</p></div></div>}
            {uploadProgress !== null && <div className="mt-4"><p className="mb-2 text-xs text-slate-400">Upload transfer: {uploadProgress}%</p><progress aria-label="Document upload progress" value={uploadProgress} max={100} className="h-2 w-full accent-emerald-500" /></div>}

            <div className="mt-5 rounded border border-emerald-800 bg-emerald-950/40 p-3 text-sm text-emerald-100">
              <p className="font-semibold">LOCAL_ONLY processing</p>
              <p className="mt-1 text-xs text-emerald-200">
                The current pipeline runs locally. This screen does not send documents or sanitized text to Gemini or another cloud AI provider.
              </p>
            </div>
            <p className="mt-3 text-xs text-slate-400">
              Original files remain separate from protected output. The current pipeline extracts text and produces a protected UTF-8 .txt download; it does not recreate PDF or DOCX formatting. Downloads require verification to pass.
            </p>

            <Button
              type="button"
              disabled={!file || loading || !!job && !isTerminal(job.status)}
              onClick={processDocument}
              className="mt-5 w-full bg-emerald-600 text-white"
            >
              {loading ? <><LoadingSpinner size="sm" />Processing...</> : <><ScanLine className="h-4 w-4" />Analyze and Protect</>}
            </Button>
            {job && (job.status === 'REVIEW_REQUIRED' || !isTerminal(job.status)) && (
              <div className="mt-2 grid gap-2 sm:grid-cols-2">
                {!loading && (
                  <Button type="button" onClick={refreshJobStatus} className="w-full bg-slate-700 text-white">
                    Refresh job status
                  </Button>
                )}
                {!isTerminal(job.status) && (
                  <Button
                    type="button"
                    disabled={cancelling}
                    onClick={cancelProcessing}
                    className="w-full bg-slate-700 text-white"
                  >
                    {cancelling ? 'Cancelling…' : 'Cancel processing'}
                  </Button>
                )}
              </div>
            )}
          </section>

          <section className="surface min-w-0 p-5" aria-live="polite">
            <h2 className="mb-4 flex items-center gap-2 text-lg font-semibold text-slate-100">
              <Shield className="h-5 w-5 text-emerald-400" /> Processing Result
            </h2>
            {!job && !statusMessage && !loading && <EmptyState title="Ready when you are" description="No processing has started. Upload a document to see findings, risk explanations, protection methods, and verification results." icon={<ScanLine className="h-6 w-6" />} />}
            {selectedJobId && loading && !job && <LoadingSpinner text="Loading processing job..." />}
            {statusMessage && <p role="status" className="mb-3 text-sm text-slate-300">{statusMessage}</p>}
            {job && (
              <div className="space-y-3 rounded-lg border border-slate-700 bg-slate-900/50 p-4 text-sm text-slate-300">
                <div className="flex flex-wrap items-center justify-between gap-3"><p className="flex items-center gap-2"><Clock3 className="h-4 w-4 text-emerald-400" />Processing job</p><StatusBadge status={job.status === 'FAILED' ? 'error' : job.status === 'COMPLETED' ? 'success' : 'info'} label={job.status.replace(/_/g, ' ')} /></div>
                <div className="flex flex-wrap justify-between gap-2"><p className="break-all text-xs text-slate-500">Job: {job.id}</p>{report && <a className="text-xs font-medium" href="#processing-report">View report</a>}</div>
                <p className="text-xs">Mode: {job.privacy_mode} · provider: {job.provider}</p>
                {job.progress_stage && <p>Stage: {job.progress_stage}</p>}
                {job.error_code && <p className="text-rose-300">Error code: {job.error_code}</p>}
              </div>
            )}
            {report && (
              <div id="processing-report" className="mt-6 space-y-4 text-sm text-slate-300">
                <h3 className="flex items-center gap-2 font-semibold text-slate-100"><FileText className="h-4 w-4 text-emerald-400" />Processing report</h3>
                <div className="grid gap-3 sm:grid-cols-2">
                  <p className="rounded-xl border border-slate-700 bg-slate-900/50 p-4 text-xs">Entities detected: <strong className="mt-2 block text-xl font-semibold text-slate-100">{report.total_detected_entities}</strong></p>
                  <p className="rounded-xl border border-slate-700 bg-slate-900/50 p-4 text-xs">Protection actions recorded: <strong className="mt-2 block text-xl font-semibold text-slate-100">{report.protection_decisions?.length ?? 'Not reported'}</strong></p>
                  <p className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-4 text-xs">Risk: <strong className="mt-2 block text-xl font-semibold text-amber-200">{report.risk_score}/100 ({report.risk_band || report.risk_level})</strong></p>
                  <p className="rounded-xl border border-slate-700 bg-slate-900/50 p-4 text-xs">Verification: <strong className={`mt-2 block text-base ${report.verification_status === 'PASSED' ? 'text-emerald-300' : 'text-amber-300'}`}>{report.verification_status}</strong></p>
                  <p className="rounded-xl border border-slate-700 bg-slate-900/50 p-4 text-xs">Release status: <strong className="mt-2 block text-base text-slate-100">{report.release_status || 'Not reported'}</strong></p>
                </div>
                {report.approval && (
                  <p>
                    Human review: <strong>{report.approval.status}</strong>
                    {report.approval.reviewer_id && report.approval.decided_at && (
                      <> · reviewer {report.approval.reviewer_id} at {new Date(report.approval.decided_at).toLocaleString()}</>
                    )}
                  </p>
                )}
                {report.approval?.status === 'PENDING' && (
                  <p className="text-xs text-amber-200">
                    An authorized reviewer can decide this request in the{' '}
                    <Link
                      to="/approvals"
                      target="_blank"
                      rel="noopener noreferrer"
                      className="underline"
                    >
                      Enterprise review queue
                    </Link>.
                  </p>
                )}
                <p className="text-xs text-slate-400">{report.processing_summary}</p>
                {Object.entries(report.entity_summary).map(([name, count]) => (
                  <p key={name}>{name}: {count}</p>
                ))}
                {report.recommendations.length > 0 && (
                  <div className="pt-2">
                    <p className="font-medium">Recommendations</p>
                    <ul className="list-inside list-disc text-xs text-slate-400">
                      {report.recommendations.map((recommendation) => <li key={recommendation}>{recommendation}</li>)}
                    </ul>
                  </div>
                )}
                {report.protection_methods.length > 0 && (
                  <div className="rounded border border-slate-700 bg-slate-900 p-3">
                    <h4 className="font-medium text-slate-100">Protection methods applied</h4>
                    <ul className="mt-2 list-inside list-disc text-xs text-slate-400">
                      {report.protection_methods.map((method) => <li key={method}>{method.replace(/_/g, ' ')}</li>)}
                    </ul>
                  </div>
                )}
                {report.risk_contributors && report.risk_contributors.length > 0 && (
                  <div className="rounded border border-slate-700 bg-slate-900 p-3">
                    <h4 className="font-medium text-slate-100">Explainable risk contributors</h4>
                    <ul className="mt-2 space-y-1 text-xs text-slate-400">
                      {report.risk_contributors.map((contributor, index) => (
                        <li key={`${contributor.code}-${index}`}>
                          {contributor.entity_type || contributor.code}: {contributor.points} points — {contributor.explanation}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                {report.findings && report.findings.length > 0 && (
                  <div className="rounded border border-slate-700 bg-slate-900 p-3">
                    <h4 className="font-medium text-slate-100">Protected findings</h4>
                    <p className="my-3 text-xs text-slate-400">Safe references from the authorized report. Raw sensitive values are not exposed here.</p>
                    <DataTable label="Protected findings" rows={report.findings} rowKey={(finding) => finding.finding_id} emptyTitle="No findings recorded"
                      columns={[
                        { key: 'entity', title: 'Entity & reference', render: (finding) => <><strong className="block text-slate-200">{finding.entity_type}</strong><code className="mt-1 block text-xs text-emerald-300">{finding.safe_reference}</code><p className="mt-2 text-xs text-slate-400">Recommended protection: {finding.recommended_protection.replace(/_/g, ' ')}</p></> },
                        { key: 'confidence', title: 'Confidence', render: (finding) => <><span>{Math.round(finding.confidence * 100)}%</span><p className="mt-1 text-xs text-slate-400">{finding.confidence_class}</p></> },
                        { key: 'evidence', title: 'Evidence & explanation', render: (finding) => <div className="min-w-[180px] text-xs"><p>{finding.explanation}</p><p className="mt-2 text-slate-500">{finding.detection_method}</p>{finding.relationships.map((relationship) => <p className="mt-2" key={relationship.relationship_id}>{relationship.relationship_type} ({Math.round(relationship.confidence * 100)}%) {relationship.inferred ? ' · inferred' : ' · evidence-backed'}</p>)}</div> },
                      ]} />
                  </div>
                )}
                {report.verification && (
                  <div className="rounded border border-slate-700 bg-slate-900 p-3">
                    <h4 className="flex items-center gap-2 font-medium text-slate-100"><CheckCircle2 className="h-4 w-4 text-emerald-400" />Independent privacy verification</h4>
                    <p className="mt-1 text-xs text-slate-400">{report.verification.verification_explanation}</p>
                    <p className="mt-1 text-xs text-slate-400">Residual sensitive categories: {report.remaining_sensitive_entities.length ? report.remaining_sensitive_entities.join(', ') : 'None recorded'}</p>
                    {report.verification_status !== 'PASSED' && (
                      <p className="mt-1 text-xs text-rose-300">Release is blocked because protection verification did not pass. Correct the document and process it again.</p>
                    )}
                    <p className="mt-1 text-xs text-slate-400">
                      Residual risk: {report.residual_risk_score === undefined ? 'Not reported' : `${report.residual_risk_score}/100 (${report.residual_risk_level || 'Not reported'})`}
                    </p>
                    {report.verification.failed_checks && report.verification.failed_checks.length > 0 && (
                      <p className="mt-1 text-xs text-rose-300">Failed checks: {report.verification.failed_checks.join(', ')}</p>
                    )}
                    {report.reidentification_risk && (
                      <p className="mt-1 text-xs text-slate-400">
                        Re-identification exposure estimate: {report.reidentification_risk.score}/100 ({report.reidentification_risk.level}).
                        {' '}{report.reidentification_risk.explanation}
                      </p>
                    )}
                    <p className="mt-1 text-xs text-amber-300">Verification is not proof of absolute anonymity.</p>
                  </div>
                )}
                {report.policy_evaluation && (
                  <div className="rounded border border-slate-700 bg-slate-900 p-3">
                    <h4 className="font-medium text-slate-100">Policy decision: {report.policy_evaluation.result}</h4>
                    {report.policy_evaluation.violations.length > 0 && (
                      <p className="mt-1 text-xs text-amber-300">{report.policy_evaluation.violations.join(', ')}</p>
                    )}
                    {report.policy_evaluation.explanations.map((explanation) => (
                      <p key={explanation} className="mt-1 text-xs text-slate-400">{explanation}</p>
                    ))}
                  </div>
                )}
                <section className="rounded border border-emerald-800 bg-emerald-950/30 p-3">
                  <h4 className="font-medium text-emerald-100">Privacy Copilot</h4>
                  <p className="mt-1 text-xs text-emerald-200">
                    Deterministic explanation from this safe report only. No document text, sensitive values, or decrypted mappings are sent to a model.
                  </p>
                  <form onSubmit={(event) => void askCopilot(event)} className="mt-3 flex flex-col gap-2 sm:flex-row">
                    <input
                      aria-label="Ask the privacy copilot"
                      value={copilotQuestion}
                      onChange={(event) => setCopilotQuestion(event.target.value)}
                      maxLength={500}
                      placeholder="Why was this report classified as high risk?"
                      className="min-w-0 flex-1 rounded border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-100"
                    />
                    <Button type="submit" disabled={!copilotQuestion.trim() || copilotLoading} className="bg-emerald-700 text-white">
                      {copilotLoading ? 'Thinking…' : 'Ask'}
                    </Button>
                  </form>
                  {copilotError && <p role="alert" className="mt-2 text-xs text-rose-300">{copilotError}</p>}
                  {copilotResponse && (
                    <div role="status" className="mt-3 rounded bg-slate-900 p-3 text-xs text-slate-300">
                      <p>{copilotResponse.response}</p>
                      <p className="mt-1 text-slate-500">Mode: {copilotResponse.mode}; provider: {copilotResponse.provider}.</p>
                    </div>
                  )}
                </section>
              </div>
            )}
            {job
              && report?.verification_status === 'PASSED'
              && job.status === 'COMPLETED'
              && report.release_status === 'READY' && (
              <div className="mt-5 space-y-3">
                <Button type="button" onClick={downloadProtected} className="w-full bg-emerald-700 text-white">
                  <Download className="h-4 w-4" />Download protected document
                </Button>
                {report.approval ? (
                  <p className="text-xs text-amber-300">
                    Restoration remains disabled for policy-held documents; this approval authorizes protected output release only.
                  </p>
                ) : report.restoration_available ? (
                  <div>
                    <label htmlFor="restore-placeholder" className="mb-1 block text-xs text-slate-400">
                      Optional restoration placeholder
                    </label>
                    <div className="flex gap-2">
                      <input
                        id="restore-placeholder"
                        value={placeholder}
                        onChange={(event) => setPlaceholder(event.target.value)}
                        placeholder="[EMAIL_001]"
                        className="w-full rounded border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100"
                      />
                      <Button type="button" disabled={!placeholder.trim()} onClick={restorePseudonym} className="bg-slate-700 text-white">
                        Restore
                      </Button>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      Restoration is available only when an encrypted mapping was created for the protected document.
                    </p>
                  </div>
                ) : (
                  <p className="text-xs text-amber-300">
                    Restoration is unavailable because no encrypted mapping is stored for this document.
                  </p>
                )}
                {restoredValue && <p role="status" className="text-xs text-amber-300">Restored value: {restoredValue}</p>}
              </div>
            )}
            {downloadMessage && <p role="status" className="mt-3 text-xs text-emerald-300">{downloadMessage}</p>}
          </section>
        </div>
      </div>
    </PageContainer>
  );
}
