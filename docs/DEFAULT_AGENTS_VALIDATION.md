# Default agents: validation

## Automated

- Full backend suite before final policy-availability and residual-risk additions: **165 passed**, with Django checks passing and no migration drift, using isolated SQLite test settings.
- After those additions, focused default-agent and gateway suites: **68 passed**. Coverage includes repeated provisioning, preservation of policy and agent state, collision rollback, eligible roles, policy-filtered tasks, revoked membership, task and tenant isolation, all ten bounded tasks with mocked summary transport, rotation, disable, approval separation, provider restrictions and real deterministic gateway processing.
- Final full frontend suite: **45 tests passed**, with type-check and production build passing. The focused workspace suite passed **8 tests**.
- Existing warnings included missing collected static files, React Router future flags, test-chart sizing, and a large Vite bundle.

## Isolated browser run

Using a disposable SQLite database and synthetic users/documents, the workspace showed five defaults without a credential field. Login and logout worked. A real HR inspection completed with redaction, confidential classification, verification passed and a backend trace. A real local summary failed safely with `PROVIDER_UNAVAILABLE`; no live model response was verified.

A separate reviewer approved a policy-held inspection: self-approval returned 403, independent approval returned 200, and requester resume completed. The audit API contained execution and approval events. An unsupported task returned 400, forged organization 403, cross-tenant agent 404 and cross-tenant document 404. Page-level overflow was not observed at widths 1440, 1280, 768 and 390 pixels in the tested state.

The final policy-aware filtering, membership recheck and residual-risk display were validated by automated tests, not repeated in this browser session. Tests do not establish production accessibility, Supabase concurrency, external deployment configuration or a successful live-model summary.

The synthetic browser session was logged out and its isolated origin storage cleared; only the two owned test servers were stopped, and the inspected disposable validation directory was removed.
