# Default agents: limitations

- All five profiles use the same gateway and local provider; they are not specialized independently trained models.
- Supported tasks are bounded document inspection and local summary, not arbitrary conversation, connectors or free-form tool use.
- Inspections do not create downloadable protected documents. Privacy Studio uses a separate verified-release flow.
- A live Ollama summary was not verified; mocked summary transport passed tests and the isolated real provider was unavailable.
- A same-named custom agent causes setup to fail safely instead of being adopted or overwritten. A removed gateway policy is not recreated automatically.
- Existing policies and dynamic document-level requirements can block a task even when it is listed. Detection, verification and risk scores are not guarantees.
- A missing or compromised Django secret key affects server-derived agent identity. Existing localStorage access tokens remain exposed to XSS.
- The in-process executor is not durable. PostgreSQL/Supabase concurrent provisioning, production deployment, complete accessibility and all combinations of role, policy and network failure were not verified.
- Existing demo and Supabase databases were not migrated during this work. Review, backup and explicit approval are required before applying migrations or restarting shared services.
