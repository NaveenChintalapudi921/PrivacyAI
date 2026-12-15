# Default agents: implementation report

## Changes

- Added `backend/apps/privacy_gateway/default_agents.py`, `test_default_agents.py` and additive migration `0003_defaultagentsetup_agentexecution_default_task_id_and_more.py`.
- Extended gateway models, runtime, authorization agents, serializers, views, URLs and provider status to support shared built-ins and bounded task execution.
- Updated the guided workspace, security console rotation messaging, typed API clients, organization-header handling and focused workspace tests.
- Added the seven `DEFAULT_AGENTS_*` documents. No new dependencies were installed.

Created code files: `backend/apps/privacy_gateway/default_agents.py`, `backend/apps/privacy_gateway/test_default_agents.py`, and `backend/apps/privacy_gateway/migrations/0003_defaultagentsetup_agentexecution_default_task_id_and_more.py`.

Modified code files: `backend/apps/privacy_gateway/models.py`, `runtime.py`, `agents.py`, `serializers.py`, `views.py`, `urls.py`, and `providers.py`; `frontend/src/modules/agents/EverydayAgentPage.tsx` and `AgentWorkspacePage.tsx`; `frontend/src/services/api/agentApi.ts`, `aiApi.ts`, and `axios.ts`; `frontend/src/types/agents.ts`; and `frontend/src/test/everyday-agent.test.tsx`.

Provisioning is transactional and idempotent for a normally configured organization. It does not silently adopt a same-named custom agent or overwrite existing policies. Explicit organization headers remain pinned for these requests, and an organization switch during upload prevents execution.

## Verification summary

Before the final small policy-availability and residual-risk additions, the full isolated backend suite passed 165 tests; Django checks and migration consistency passed. After those additions, the focused gateway and default-agent suite passed 68 tests. See [validation](DEFAULT_AGENTS_VALIDATION.md) for frontend and browser evidence and remaining gaps.

No live or demo database migration was run and no unrelated server was stopped. The new schema must be reviewed and applied separately after explicit authorization and backup. The running backend must then be restarted by its owner. No production-readiness claim is made.
