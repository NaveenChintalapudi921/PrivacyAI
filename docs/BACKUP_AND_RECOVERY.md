# Backup and Recovery

## Current scope

This is a manual procedure, not an implemented or tested backup system. It covers the existing PostgreSQL database and private filesystem media. Store backups encrypted, access-controlled, and separate from the live host. Back up the database and `backend/private_media` as a consistent set; database rows may refer to those files.

## Manual backup

1. Choose an approved, access-controlled destination with adequate free space.
2. Set `PGHOST`, `PGPORT`, `PGDATABASE`, and `PGUSER` in the current PowerShell session from a secure source. Do not put a password in the command line or this document. `pg_dump` should prompt for it or use an approved PostgreSQL password file/secret manager.
3. Use a unique timestamped output folder. Do not overwrite an existing backup.

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backupRoot = Join-Path 'D:\PrivacyShieldBackups' $stamp
New-Item -ItemType Directory -Path $backupRoot
pg_dump --format=custom --file (Join-Path $backupRoot 'database.dump')
robocopy 'C:\Users\<you>\OneDrive - TECHWAVE\Desktop\Privacy Shield AI\backend\private_media' (Join-Path $backupRoot 'private_media') /E /COPY:DAT /DCOPY:DAT /R:2 /W:2
Get-FileHash (Join-Path $backupRoot 'database.dump') -Algorithm SHA256
Get-ChildItem (Join-Path $backupRoot 'private_media') -File -Recurse | Get-FileHash -Algorithm SHA256
```

If PostgreSQL requires a password, provide it only at the interactive terminal prompt or use an approved PostgreSQL password file/secret manager; never place it in the command line. The example uses a placeholder path and must be adjusted locally. `robocopy` exit codes 0–7 indicate successful copy outcomes; 8 or greater indicates failure.

Encrypt the completed backup using the organization's approved encryption tooling before moving it off-host. Keep database credentials and encryption keys separate from the backup. Protect Fernet mapping keys and Django signing secrets in a separately secured, recoverable secret store; encrypted database backups without those keys may not be restorable.

## Restore test (isolated target only)

Never restore into the live database. Create a uniquely named, isolated test database on an isolated PostgreSQL instance, verify its connection target, and restore only there:

```powershell
$testDatabase = 'privacyshield_restore_test_YYYYMMDD'
createdb --maintenance-db=postgres $testDatabase
pg_restore --exit-on-error --dbname=$testDatabase 'D:\PrivacyShieldBackups\<timestamp>\database.dump'
```

Before using these commands, confirm `PGHOST` points to the isolated test server and not production. Restore `private_media` into an isolated copy of the media directory, verify saved SHA-256 checksums, and run application checks against the isolated database and storage only. Record row counts/integrity results without exporting document contents. Remove the isolated test database only through an explicitly reviewed test-environment cleanup procedure.

## Recovery limitations

- No scheduled backup, encryption wrapper, retention policy, restore automation, or successful restore test was verified in this audit.
- Hash-chain audit data has no independent external anchor; a database-only backup cannot prove that the local tail was not removed before backup.
- Recovery time and recovery point objectives are not defined.
- Do not run `docker compose down -v`, `flush`, `DROP DATABASE`, or destructive migrations as a recovery shortcut.
