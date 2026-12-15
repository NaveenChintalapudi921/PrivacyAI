import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { AIProcessingPage } from '@modules/ai/AIProcessingPage';
import { aiApi } from '@services/api/aiApi';

vi.mock('@services/api/aiApi', () => ({
  aiApi: {
    upload: vi.fn(),
    startJob: vi.fn(),
    getJob: vi.fn(),
    cancelJob: vi.fn(),
    report: vi.fn(),
    download: vi.fn(),
    restore: vi.fn(),
  },
}));

const mockDocument = {
  id: 'synthetic-document',
  original_filename: 'synthetic.txt',
  file_type: 'txt',
  file_size: 80,
  checksum: 'synthetic-checksum',
  created_at: '2025-01-01T00:00:00Z',
};

const completedJob = {
  id: 'synthetic-job',
  status: 'COMPLETED' as const,
  provider: 'ollama',
  model_name: 'local',
  privacy_mode: 'LOCAL_ONLY',
  external_processing_consent: false,
  progress_stage: 'completed',
  error_code: '',
  created_at: '2025-01-01T00:00:00Z',
  completed_at: '2025-01-01T00:00:01Z',
};

const mockReport = (verificationStatus: string) => ({
  document_id: mockDocument.id,
  job_id: completedJob.id,
  total_detected_entities: 1,
  entity_summary: { EMAIL: 1 },
  risk_score: 25,
  risk_level: 'LOW',
  protection_methods: ['masking'],
  findings: [{
    finding_id: 'synthetic-email-finding',
    entity_type: 'EMAIL',
    safe_reference: '[EMAIL_001]',
    start_position: 0,
    end_position: 20,
    confidence: 0.99,
    confidence_class: 'CONFIRMED',
    sensitivity_category: 'personal',
    detection_method: 'deterministic_regex',
    explanation: 'Matched a configured local recognizer.',
    recommended_protection: 'pseudonymize',
    relationships: [],
  }],
  verification_status: verificationStatus,
  release_status: verificationStatus === 'PASSED' ? 'READY' as const : 'REVIEW_REQUIRED' as const,
  remaining_sensitive_entities: [],
  recommendations: ['Review the protected output.'],
  processing_summary: 'Local deterministic processing completed.',
  created_at: '2025-01-01T00:00:01Z',
});

describe('AI privacy page', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('accepts a dropped document and shows its measured size without starting a job', () => {
    render(React.createElement(MemoryRouter, null, React.createElement(AIProcessingPage)));
    const uploadArea = screen.getByLabelText(/Select a TXT, PDF/i).parentElement;
    expect(uploadArea).not.toBeNull();
    fireEvent.drop(uploadArea!, { dataTransfer: { files: [new File(['synthetic text'], 'dropped.txt')] } });
    expect(screen.getByText('Selected: dropped.txt')).toBeInTheDocument();
    expect(screen.getByText('0.0 KB')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Analyze and Protect' })).toBeEnabled();
    expect(aiApi.startJob).not.toHaveBeenCalled();
  });

  it('opens an existing job report through the authenticated API without uploading again', async () => {
    vi.mocked(aiApi.getJob).mockResolvedValue({ data: completedJob } as never);
    vi.mocked(aiApi.report).mockResolvedValue({ data: mockReport('PASSED') } as never);
    render(React.createElement(MemoryRouter, { initialEntries: ['/ai-processing?job=synthetic-job'] }, React.createElement(AIProcessingPage)));
    expect(await screen.findByRole('heading', { name: 'Processing report' })).toBeInTheDocument();
    expect(aiApi.getJob).toHaveBeenCalledWith('synthetic-job');
    expect(aiApi.report).toHaveBeenCalledWith('synthetic-job');
    expect(aiApi.upload).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Download protected document' })).toBeInTheDocument();
  });

  it('states that processing is local-only and validates the selected file type', async () => {
    render(React.createElement(MemoryRouter, null, React.createElement(AIProcessingPage)));
    expect(screen.getByText('LOCAL_ONLY processing')).toBeInTheDocument();
    expect(screen.getByText(/does not send documents or sanitized text to Gemini/i)).toBeInTheDocument();
    expect(screen.queryByLabelText('Provider')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Analyze and Protect' })).toBeDisabled();

    fireEvent.change(screen.getByLabelText(/Select a TXT, PDF/i), {
      target: { files: [new File(['synthetic'], 'unsupported.exe')] },
    });
    expect(await screen.findByText('Choose a TXT, PDF, DOCX, or CSV document.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Analyze and Protect' })).toBeDisabled();
  });

  it('uploads, starts the local job, and gates download on verified output', async () => {
    vi.mocked(aiApi.upload).mockResolvedValue({ data: { document: mockDocument, job: completedJob } } as never);
    vi.mocked(aiApi.startJob).mockResolvedValue({ data: completedJob } as never);
    vi.mocked(aiApi.report).mockResolvedValue({ data: mockReport('PASSED') } as never);
    vi.mocked(aiApi.download).mockResolvedValue({ data: new Blob(['protected output']) } as never);
    vi.stubGlobal('URL', {
      createObjectURL: vi.fn().mockReturnValue('blob:synthetic'),
      revokeObjectURL: vi.fn(),
    });
    const clickedDownloads: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      clickedDownloads.push(this.download);
    });

    render(React.createElement(MemoryRouter, null, React.createElement(AIProcessingPage)));
    fireEvent.change(screen.getByLabelText(/Select a TXT, PDF/i), {
      target: { files: [new File(['Ada Example ada@example.invalid'], 'synthetic.txt', { type: 'text/plain' })] },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Analyze and Protect' }));

    await screen.findByText('Entities detected:');
    expect(screen.getByRole('heading', { name: 'Protection methods applied' })).toBeInTheDocument();
    expect(screen.getByText('Recommended protection: pseudonymize')).toBeInTheDocument();
    expect(aiApi.startJob).toHaveBeenCalledWith(mockDocument.id, 'LOCAL_ONLY', 'ollama', false);
    fireEvent.click(await screen.findByRole('button', { name: 'Download protected document' }));
    await waitFor(() => expect(aiApi.download).toHaveBeenCalledWith(mockDocument.id));
    expect(clickedDownloads).toEqual(['protected-document.txt']);
    await new Promise<void>((resolve) => window.setTimeout(resolve, 1100));
  });

  it('does not offer protected download when verification did not pass', async () => {
    vi.mocked(aiApi.upload).mockResolvedValue({ data: { document: mockDocument, job: completedJob } } as never);
    vi.mocked(aiApi.startJob).mockResolvedValue({ data: completedJob } as never);
    vi.mocked(aiApi.report).mockResolvedValue({ data: {
      ...mockReport('FAILED'),
      remaining_sensitive_entities: ['SALARY'],
      protection_decisions: [{ finding_id: 'one', entity_type: 'EMAIL', action: 'pseudonymize', replacement: '[EMAIL_001]' }],
      verification: { verification_explanation: 'Residual sensitive information remains.', failed_checks: ['INDEPENDENT_SENSITIVE_DATA_REMAINS'] },
    } } as never);

    render(React.createElement(MemoryRouter, null, React.createElement(AIProcessingPage)));
    fireEvent.change(screen.getByLabelText(/Select a TXT, PDF/i), {
      target: { files: [new File(['synthetic'], 'synthetic.pdf', { type: 'application/pdf' })] },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Analyze and Protect' }));

    await screen.findByText('Verification:');
    expect(screen.getByText('Residual sensitive categories: SALARY')).toBeInTheDocument();
    expect(screen.getByText(/Release is blocked because protection verification did not pass/)).toBeInTheDocument();
    expect(screen.getByText('Protection actions recorded:')).toHaveTextContent('1');
    expect(screen.queryByRole('button', { name: 'Download protected document' })).not.toBeInTheDocument();
    await waitFor(() => expect(aiApi.report).toHaveBeenCalled());
  });

  it('offers download for an approved review hold without relabeling the policy result', async () => {
    vi.mocked(aiApi.upload).mockResolvedValue({ data: { document: mockDocument, job: completedJob } } as never);
    vi.mocked(aiApi.startJob).mockResolvedValue({ data: completedJob } as never);
    vi.mocked(aiApi.report).mockResolvedValue({
      data: {
        ...mockReport('PASSED'),
        release_status: 'READY',
        policy_evaluation: {
          result: 'VIOLATION',
          violations: ['HUMAN_REVIEW_REQUIRED'],
          explanations: ['An authorized reviewer approved release.'],
          recommended_actions: [],
        },
        approval: {
          status: 'APPROVED',
          requested_at: '2026-01-01T10:00:00Z',
          reviewer_id: 'reviewer-1',
          reviewer_role: 'PRIVACY_OFFICER',
          decided_at: '2026-01-01T10:05:00Z',
          separation_of_duties_required: true,
        },
      },
    } as never);

    render(React.createElement(MemoryRouter, null, React.createElement(AIProcessingPage)));
    fireEvent.change(screen.getByLabelText(/Select a TXT, PDF/i), {
      target: { files: [new File(['synthetic'], 'synthetic.txt', { type: 'text/plain' })] },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Analyze and Protect' }));

    expect(await screen.findByText('Release status:')).toBeInTheDocument();
    expect(screen.getByText(/Human review:/)).toHaveTextContent('APPROVED');
    expect(screen.getByText('Policy decision: VIOLATION')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Download protected document' })).toBeInTheDocument();
  });

  it('links pending review to the enterprise queue and refreshes the released report', async () => {
    const reviewJob = { ...completedJob, status: 'REVIEW_REQUIRED' as const };
    vi.mocked(aiApi.upload).mockResolvedValue({ data: { document: mockDocument, job: reviewJob } } as never);
    vi.mocked(aiApi.startJob).mockResolvedValue({ data: reviewJob } as never);
    vi.mocked(aiApi.report)
      .mockResolvedValueOnce({
        data: {
          ...mockReport('PASSED'),
          release_status: 'REVIEW_REQUIRED',
          policy_evaluation: {
            result: 'VIOLATION',
            violations: ['HUMAN_REVIEW_REQUIRED'],
            explanations: [],
            recommended_actions: [],
          },
          approval: {
            status: 'PENDING',
            requested_at: '2026-01-01T10:00:00Z',
            separation_of_duties_required: true,
          },
        },
      } as never)
      .mockResolvedValueOnce({
        data: {
          ...mockReport('PASSED'),
          release_status: 'READY',
          policy_evaluation: {
            result: 'VIOLATION',
            violations: ['HUMAN_REVIEW_REQUIRED'],
            explanations: [],
            recommended_actions: [],
          },
          approval: {
            status: 'APPROVED',
            requested_at: '2026-01-01T10:00:00Z',
            reviewer_id: 'reviewer-1',
            reviewer_role: 'PRIVACY_OFFICER',
            decided_at: '2026-01-01T10:05:00Z',
            separation_of_duties_required: true,
          },
        },
      } as never);
    vi.mocked(aiApi.getJob).mockResolvedValue({ data: completedJob } as never);

    render(React.createElement(MemoryRouter, null, React.createElement(AIProcessingPage)));
    fireEvent.change(screen.getByLabelText(/Select a TXT, PDF/i), {
      target: { files: [new File(['synthetic'], 'synthetic.txt', { type: 'text/plain' })] },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Analyze and Protect' }));

    expect(await screen.findByRole('link', { name: 'Enterprise review queue' })).toHaveAttribute(
      'href',
      '/approvals',
    );
    expect(screen.getByRole('link', { name: 'Enterprise review queue' })).toHaveAttribute('target', '_blank');
    expect(screen.getByRole('link', { name: 'Enterprise review queue' })).toHaveAttribute(
      'rel',
      'noopener noreferrer',
    );
    fireEvent.click(screen.getByRole('button', { name: 'Refresh job status' }));
    expect(await screen.findByText('Human review:')).toHaveTextContent('APPROVED');
    expect(screen.getByRole('button', { name: 'Download protected document' })).toBeInTheDocument();
  });
});
