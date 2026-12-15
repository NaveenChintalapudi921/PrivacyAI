# Local Windows Setup

The Windows app runtime connects to Supabase PostgreSQL, Supabase Auth, and a private Supabase Storage bucket. It does not use a local SQLite database or local document storage. Docker is not required.

Follow the [Supabase setup guide](./SUPABASE_SETUP.md) to configure credentials and run migrations. Once configured, start the services from the project root in separate PowerShell windows:

```powershell
.\setup_demo.ps1
.\start_backend.ps1
.\start_frontend.ps1
```

`setup_demo.ps1` verifies configuration and applies pending migrations; it does not create local demo accounts or reset database contents. Register users through Supabase Auth. `stop_demo.ps1` stops only processes recorded by the start scripts.

Automated backend tests are different from runtime: `backend\pytest.ini` selects `config.test_settings`, which uses in-memory SQLite and test-only local media. Keep tests isolated; do not use runtime settings for test runs.
