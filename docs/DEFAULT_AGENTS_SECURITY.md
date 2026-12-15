# Default agents: security and operational boundaries

Shared agents intentionally extend the owner-only model. Eligible active organization members may use the five built-ins with their own authorized documents; custom agents retain their owner-bound credential checks. The browser never receives a default-agent credential. The server derives one with HMAC using Django `SECRET_KEY`, organization ID, agent ID and credential generation, and stores its password hash. Rotation or disable changes the generation; workers recheck current membership, state and credential fingerprint.

This shifts the second agent credential into the server trust boundary: the user session and server-side authorization now protect shared-agent use. A compromised Django secret key compromises the derivation scheme. Rotating that key changes derived credentials and requires a planned recovery or rotation of built-in identities; do not expose or hardcode the key. Maintain secure deployment, key storage, backups, TLS and access controls.

The browser's existing access token remains in localStorage and is vulnerable to XSS; the existing refresh cookie is HttpOnly. These changes do not eliminate XSS risk. Only same-organization, requester-owned documents are accepted. Role checks, scope, policy, verification, approval separation, revocation and auditing remain server-enforced. Existing policy is not weakened to make a task available.

Provider configuration is restricted to loopback for this local workflow; redirects and environment proxies are not used for status checks. Local-only does not imply perfect privacy: detection, redaction, prompt-injection screening and output verification can miss cases. Review sensitive material before use and do not treat scores as proof of anonymity. Avoid putting secrets in documents or logs.

The static security review found no high-confidence exploitable findings in the reviewed new paths. It did not establish runtime race safety, production deployment security or PostgreSQL/Supabase concurrency behavior. The in-process worker is not durable production infrastructure.
