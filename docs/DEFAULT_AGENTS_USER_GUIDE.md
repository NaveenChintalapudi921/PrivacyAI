# Using default agents

1. Sign in, open **Agent Workspace**, and select an organization where you have an active eligible membership.
2. Select **Use Agent** on HR Assistant, Customer Support Agent, Finance Assistant, Legal Document Agent or Privacy Guardian.
3. Choose your own previously uploaded document or attach a TXT, PDF, DOCX or CSV file. Select an available inspection or summary task and choose **Run Agent**.
4. Review the actual state, decision, findings, risk, verification and recorded trace. Risk scoring and verification do not guarantee anonymity or complete detection.
5. If approval is required, a different eligible reviewer must decide in the approval center; the requester can then resume an approved task.

Inspection produces a privacy report, not a model response or downloadable protected file. Use Privacy Studio for its separate verified-release workflow. A summary requires a configured and available local Ollama model. If the provider is unavailable, the task reports failure; there is no automatic cloud fallback. The Legal Document Agent does not provide legal advice.

If no tasks are permitted, ask an administrator to review the agent scopes and gateway policies. An existing name conflict must be resolved by an administrator; the system will not silently convert a custom agent into a shared default. Auditors cannot provision or execute defaults. Existing custom agents still use their original credential workflow in the security console.

## Which agent should I choose?

Follow the same seven steps above for each card. Choose **Inspect** for the privacy report, or **Summarize** for a local-model summary when it is available and permitted:

- **HR Assistant**: choose an employee document, such as a synthetic HR policy, and inspect it for sensitive information or request a protected summary.
- **Customer Support Agent**: choose a support document, such as a synthetic customer issue, and inspect it or request a protected summary.
- **Finance Assistant**: choose a financial document, such as a synthetic invoice, and inspect it or request a protected summary.
- **Legal Document Agent**: choose a legal document, such as a synthetic contract, and inspect it or request a protected summary. It does not provide legal advice.
- **Privacy Guardian**: choose any supported document and inspect it for a privacy report or request a protected summary.

These are labels for the same two bounded tasks, not five specialized models. Only tasks shown on the card are available under the current agent scopes and gateway policy.

## Illustrative protection example

This example uses invented data, not a saved execution. Actual detections, rules and decisions vary:

- Original document: `Contact: person@example.test`
- Detected entity: email address.
- Example protected text under full redaction: `Contact: [REDACTED]`.
- For a summary, the gateway sends verified protected text to the local model as untrusted document data; a model result is shown only if it passes the applicable checks. Inspection does not call the model.
- The report shows the actual verification and residual risk. A score of zero does not guarantee anonymity. The agent workspace does not display or offer a download of the protected document; use the separate Privacy Studio release flow when needed.
