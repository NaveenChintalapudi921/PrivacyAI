# Supabase application setup

The application runtime uses Supabase PostgreSQL for Django data, Supabase Auth for user identities, and a private Supabase Storage bucket for original and protected documents. SQLite and the local private-media directory are only used by isolated tests.

## Configure Supabase

1. In Supabase, create or select a project and copy its project URL, anon/publishable key, and service-role key.
2. Create a **private** Storage bucket (the example name is `private-documents`). Do not enable public access.
3. Configure `backend/.env` using `backend/.env.example`:
   - `DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, and `DB_PORT` must point to the project's PostgreSQL database.
   - Set `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_STORAGE_BUCKET`.
   - The service-role key is backend-only. Never put it in a `VITE_` variable or commit it.
4. Configure `frontend/.env` using `frontend/.env.example`. Set `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY`; the frontend must never receive the service-role key.

Keep both `.env` files out of version control. The checked-in `.env.example` files contain placeholders, not usable credentials.

## Migrate and start the application

From the project root in PowerShell:

```powershell
.\setup_demo.ps1
.\start_backend.ps1
.\start_frontend.ps1
```

`setup_demo.ps1` verifies the PostgreSQL and Supabase settings, then applies pending Django migrations without resetting or flushing data. `start_backend.ps1` refuses to start unless PostgreSQL, Supabase Auth, and Storage are configured and migrations are current. SQLite is not a runtime fallback.

Create accounts through the application's registration page. Supabase Auth is the source of credentials; Django creates or links the application profile when that user first calls the authenticated API. Linking an existing Django profile requires a matching, **confirmed** Supabase email, even when automatic email confirmation is disabled for new registrations. Its old Django password is not migrated to Supabase Auth. The user must have a Supabase Auth identity and sign in with that identity. If email confirmation is enabled in Supabase, registration displays a confirmation prompt.

Do not run setup or file migration commands against an existing project until its backup and migration plan have been reviewed and the changes approved. Starting the backend does not apply migrations automatically.

After configuration, use the [product report and demonstration steps](./PRODUCT_WORKFLOW_REPORT.md). A reachable PostgreSQL database alone does not establish that Supabase Auth or private Storage is configured.

## Move existing local document files

Existing database rows may refer to local file paths. Those paths are not silently read by the PostgreSQL runtime. First ensure the old files are available on the machine running the backend and that each owner has signed in at least once to link their Supabase Auth identity.

Run a dry inspection, then explicitly apply the migration:

```powershell
Set-Location .\backend
.\venv\Scripts\python.exe manage.py migrate_private_files_to_supabase
.\venv\Scripts\python.exe manage.py migrate_private_files_to_supabase --apply
```

The command uploads legacy files under the linked user's Supabase UUID and updates document and version references only after successful uploads. It never deletes local source files. The dry run makes no uploads or database changes; missing files or unlinked accounts stop the operation with an explicit error. Back up the database and source files before applying it.

## Tests

The backend `pytest.ini` selects `config.test_settings`, which uses in-memory SQLite and temporary test media. Keep that setting for automated tests; do not point test runs at a production Supabase database.
