# Shared default agents: architecture

The authenticated workspace provisions five organization-shared profiles on first use: HR Assistant, Customer Support Agent, Finance Assistant, Legal Document Agent and Privacy Guardian. They are task profiles over the same privacy gateway, not five different AI models.

Each profile supports a bounded INSPECT task (`privacy_analysis`) and SUMMARIZE task (`summarization`). Both accept an authorized, requester-owned TXT, PDF, DOCX or CSV document. The server binds task identifiers to operation and purpose; it rejects unrecognized tasks or client-supplied overrides. Availability also reflects the agent's scope and existing gateway policies. Document-specific enterprise policy, retention, risk and approval decisions are evaluated when the gateway runs.

The request passes through user and agent identity checks, organization membership and document ownership, detection, risk assessment, policy, protection, verification, optional human review and audit. Only a verified, authorized result is released. INSPECT is deterministic. SUMMARIZE uses the configured local Ollama provider after protection and verification; there is no automatic cloud fallback.

Provisioning is atomic and uses organization-scoped stable codes, a unique constraint, and a setup marker. It creates a restrictive `full_redaction` gateway policy only when no gateway policy exists. Existing policies and agent states are not overwritten. If a custom agent already has a conflicting name, setup returns a conflict rather than taking ownership of it. A deliberately removed policy is not recreated after setup.

An eligible member can use shared defaults without receiving an agent credential. The server derives an internal credential from Django's secret key, organization, agent and credential generation; the database stores a password hash. Disable and rotation revoke the previous identity. Custom agents retain their existing owner-and-credential model. See [security](DEFAULT_AGENTS_SECURITY.md) for the trust-boundary tradeoff.

The additive `privacy_gateway` migration adds the setup marker, default identifiers, credential generation and execution task identifier. No existing migrations are removed. Applying it to an existing database requires an explicit approval and backup; the isolated validation did not apply it to the demo or Supabase database.

## Main endpoints

All require authenticated organization context and enforce server-side authorization:

- `POST /api/v1/default-agents/`: provision once and return profiles and permitted tasks.
- `GET /api/v1/default-agents/`: list already-provisioned profiles.
- `POST /api/v1/default-agents/{id}/execute/`: submit `document_id`, bounded `task_id` and `idempotency_key`.
- `POST /api/v1/default-executions/{id}/{cancel|resume|retry}/`: requester-scoped actions.
- `GET /api/v1/privacy-gateway/provider-status/`: local model availability.

Existing execution, approval and audit endpoints remain in use. The workspace shows the latest 100 authorized executions filtered to the current requester, not persistent conversations.
