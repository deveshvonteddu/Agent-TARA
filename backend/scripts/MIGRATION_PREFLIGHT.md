# SQLite to Neon: read-only preflight and proposed historical audit archive

Status: comparison utility only. No production writes or archive DDL are implemented.

## Proposed archive representation (not yet installed)

- `historical_audit_chains`: archive_id (deterministic SHA-256 fingerprint), source_label, source_database_sha256, event_count, first_sequence, last_sequence, first_event_hash, last_event_hash, imported_at (UTC), verification_result, archive_format_version.
- `historical_audit_events`: archive_id FK, original_sequence, original_record_bytes BYTEA; composite PK (archive_id, original_sequence). Bytes contain canonical UTF-8 JSON of ALL original SQLite row columns, retaining original strings/numbers/nulls, including original ID, sequence, timestamp text, hash pointers, hashes, actor, type, payload string and IP address. Payload strings must not be parsed and reserialized. PostgreSQL JSONB/timestamp conversion must not replace original bytes.
- Verify archive fingerprint over the complete ordered original rows. Independently recompute each original TARA digest using its original inputs and validate sequence and previous-hash continuity. Never use the new fingerprint as a replacement for original hashes.
- Deterministic archive identity makes repeated imports detectable. A repeated identical archive is a no-op; differing content under an existing identity is a hard error.
- Store the original SQLite snapshot securely outside source control. It remains the independent source evidence.
- Archive tables are separate from native `audit_events`. Existing verification and audit counts continue to cover the native chain only. Historical records must be explicitly labeled imported wherever later exposed. No UI or native audit behavior changes are included now.
- A future authorized importer must insert archive records and one native `HISTORICAL_AUDIT_CHAIN_IMPORTED` provenance event atomically. That event records source, archive fingerprint, event count, original range/hash endpoints, verification result and import timestamp. It must coordinate with ALL native audit writers; the existing AuditService commits internally and cannot simply be called inside an outer import transaction. Until safe transaction/concurrency handling is implemented and tested, actual import remains blocked.
- Original events are never renumbered, rehashed or presented as originally generated in production. Archive permissions should prevent application updates/deletes; backups remain necessary (hash chains are tamper-evident, not tamper-proof).

## Preflight behavior

`python -B scripts/migration_preflight.py --source-sqlite <existing SQLite file> --dry-run`

Target is read ONLY from the process environment `DATABASE_URL`; do not supply it on the command line. No dotenv loading or normal app startup occurs. A SQLite file signature is required; target must be PostgreSQL with explicit host and database. No source/target auto-detection or swapping occurs.

PostgreSQL uses startup `default_transaction_read_only=on`, a repeatable-read transaction, statement timeout and no connection pooling. It checks server read-only state before introspection. It never runs DDL, INSERT, UPDATE, DELETE, setval or application initialization. Driver errors are suppressed rather than risking disclosure of credentials or data. The report prints only target host/database, counts, schema issues and archive fingerprint metadata, never accounts/password hashes/push credentials or row payloads.

The utility checks reviewed table presence, columns/primary keys, basic type families, declared foreign keys, unique-key and primary-key collisions, original and native audit chains, source file stability and PostgreSQL sequence associations. All differing key collisions require manual review; no automatic overwrite or ID mapping is performed. Identical rows are proposed skips. Explicit environment-sensitive skips are reported. Water device references and embedded historical evidence references need special care beyond SQL foreign keys.

This is a conservative preliminary comparison, NOT a certified migration plan. Report-file transfer, embedded evidence-ID references, account provenance, archive schema, target constraints and concurrency/sequence finalization still need review and implementation before any write tool is authorized. Exit 2 means refused/review required; it does not imply any rows were written. Even a future exit 0 from a dry run would not authorize writes. No --apply option exists.

The original local snapshot contained 46 audit events. Counts are read from the actual selected source rather than hardcoded.

## Local validation

`python -B -m pytest tests/test_migration_preflight.py -q --tb=short`

Nine tests passed: archive value preservation; payload/sequence/hash tamper rejection; collision detection; source/target validation; mandatory dry run; secret-safe error handling; read-only startup settings. Tests do not connect to PostgreSQL or production. Actual PostgreSQL introspection and server-side enforcement remain unverified until the user runs the dry run with a private connection.
