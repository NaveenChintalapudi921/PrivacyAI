# Synthetic Hackathon Demo Dataset

All records in this directory are invented placeholders for local demonstrations. Email addresses use the reserved `.test` suffix. Identifiers, phone numbers, and account strings are synthetic and must never be treated as usable customer or financial data.

## Files

- `customer.txt` — synthetic customer contact/profile sample.
- `employee.txt` — synthetic employee and department sample.
- `financial.txt` — synthetic finance identifiers for testing configured local patterns.
- `business.txt` — synthetic project, department, and contact sample.

All files are TXT so the demo uses the supported text path. The earlier Phase 5 E2E report separately records PDF and DOCX text extraction; the Phase 6 browser run exercised TXT. Protected output is UTF-8 text and does not preserve PDF/DOCX formatting.

## Detection expectations

The configured local recognizers may detect the sample email, phone, bank account/tax identifier, employee ID, name, department, role, or project patterns. Results depend on the exact recognizers installed/configured. A generic `CUST-TEST-1001` customer ID is included as contextual synthetic data; the default recognizer set does not guarantee a match for it.

These samples are not a benchmark, complete detector test, real account, validated payment instrument, or proof of anonymity. Use only in an isolated non-production database and local private-media directory.
