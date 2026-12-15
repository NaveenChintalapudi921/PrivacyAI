# Phase 6 — Hackathon Demonstration Script

## Preparation

- Start the backend and frontend using the safe, non-production configuration described in [PHASE_6_DEPLOYMENT.md](./PHASE_6_DEPLOYMENT.md).
- Use two synthetic accounts and a separate browser profile/device for the reviewer so the requester session stays open.
- Use only the synthetic TXT content below. Do not use real personal, health, credential, or financial data.
- The local pipeline is `LOCAL_ONLY`; no cloud fallback is part of the demo.

```text
Contact: alex.morgan@example.test
Phone: 9876543210
Customer ID: CUST-TEST-1001
Bank account: 123456789012
```

## Walkthrough

1. Register and sign in as the requester.
2. Open **Enterprise Workspace** and create an organization.
3. In **Policies**, create an active policy with local-only processing, a human-review requirement, and separation of duties enabled.
4. In **Members**, invite the synthetic reviewer email with the **Privacy officer** role. Deliver the one-time token securely; do not paste it into notes or recordings.
5. In a separate browser profile, register/sign in as the invited reviewer and accept the invitation.
6. As the requester, open **Privacy Studio**, upload the synthetic TXT, and select **Analyze and Protect**.
7. Explain the result honestly: local deterministic detections, risk contributors, selected protections, and independent verification. The observed sample produced email, phone, and bank-account findings, a HIGH risk score, and PASSED verification.
8. Show that the output is still `REVIEW_REQUIRED`, the requester cannot approve, and download is unavailable before review.
9. In the reviewer profile, open **Enterprise Workspace → Reviews** and approve the verified request. Point out that the queue contains counts and risk/verification metadata rather than source text or detected values.
10. In the requester tab, refresh job status. Once the backend reports `COMPLETED`, verification `PASSED`, and release `READY`, download the protected output.
11. Open **Audit Logs** and verify the chain and the review-decision event. Show the organization dashboard's stored release and pending-approval metrics.
12. State the boundary: approval releases only the protected output; it does not authorize restoring reversible mappings. Verification is not proof of absolute anonymity.

## If something fails

- A failed local processor is a failed demo step; do not switch to a cloud provider or claim a successful fallback.
- A failed verification, hard policy violation, inactive reviewer, or requester self-approval must remain blocked.
- Do not use a production database or real document to recover from a demo failure. Restart using an isolated test environment and synthetic records.

This script describes the intended user flow. See [PHASE_6_FINAL_VALIDATION.md](./PHASE_6_FINAL_VALIDATION.md) for what was actually observed and what remains unverified.
