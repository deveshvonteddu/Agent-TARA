# Authorized local SQLite → Neon import

Run `Run-NeonMigration.ps1` with Windows PowerShell 5.1. It uses the retained,
SHA-256-pinned SQLite backup, not the runtime database. It never starts TARA.
The production URL is requested with a hidden prompt only after importer tests
pass against a new disposable local PostgreSQL cluster. Do not paste it in chat.
The runner uses the Python on PATH (with the existing backend dependencies).
It installs the PostgreSQL driver if missing. PostgreSQL binaries are supplied
by its `-PostgresBin` parameter; the default is the existing local runtime.

The runner refuses failures **and skips** in the migration tests. PostgreSQL
integration testing was previously interrupted by the Work execution environment;
it is mandatory locally before any Neon connection/write. Do not bypass this gate.

The current local database has changed since the retained snapshot (24 findings /
47 audit events versus 14 / 46). The runner therefore stops before connecting.
Choose a newly verified source backup, or explicitly use `-UseRetainedSnapshot`
only if excluding those newer records is intentional. This decision is pending;
neither source is changed automatically.

## Archive design

`public.tara_migration_archives` stores one source-fingerprint-keyed archive:
original audit rows as UTF-8 JSON bytes, their SHA-256, a chain manifest, original
operational evidence bytes, ID maps and import timestamp. Every original audit
field is retained, including its original timestamp string and JSON payload text.
Each original event hash and link is independently verified with TARA's existing
algorithm. No historical event is rehashed or inserted into `audit_events`.

`public.tara_migration_files` stores the original PDF bytes and SHA-256 per report.
The report metadata is in the historical archive. Reports are **archived**, not
published as broken Windows filesystem links in Render. No application archive
viewer/download endpoint is added. Native audit viewing continues unchanged.

One `HISTORICAL_AUDIT_CHAIN_IMPORTED` native event records source fingerprint,
event count, sequence range, chain fingerprints, validation and import time.
This is evidence of import, not a claim of production origin for historical events.
The existing native chain is checked before and after, and all its original rows
are compared unchanged. This preserves the current hash-chain guarantees; it does
not make the archive immune to a database administrator rewriting all its hashes.
The retained offline SQLite backup remains the independent reference.

## Transaction and conflict policy

The dry run uses a server-enforced read-only, repeatable-read transaction. It
prints sanitized source/target identifiers, counts, plans, remapping, sequence
implications and audit results. No DDL, sequence changes or INSERTs occur.

Apply revalidates the source and all target data against the dry-run fingerprint.
It locks the application tables during the transaction (short maintenance window;
normal requests may wait). Existing accounts are never imported, updated or deleted.
All foreign keys and known logical references are checked. Numeric collisions
receive deterministic new IDs; conflicting string IDs or inconsistent natural
keys stop the operation. Existing vulnerability records are retained by CVE ID.
Changed evidence references are remapped with explicit provenance; the originals
remain in the archive. Unique-key collisions are checked before insertion.

Only archive-table CREATEs, planned INSERTs and transactional `ALTER SEQUENCE ...
RESTART` occur; no production DROP/TRUNCATE/DELETE/UPDATE is issued. Any pre-commit
failure rolls back the entire transaction including archive DDL and sequences.
Post-insert validation checks rows, relationships, preserved accounts and audit
chains before commit. A second read verifies archive visibility after commit.
If connection loss makes commit outcome uncertain, rerun the dry run: the source
fingerprint detects an already imported archive and prevents duplicate imports.

Local users, subscriptions, revoked tokens, cache and connectivity status are
excluded. Local KEV records are archived, not installed as the current authoritative
catalog. The push dispatch ledger is retained to avoid re-notifying migrated findings.
Nonempty environment-specific model/dataset registries require separate review.

The runner writes sanitized `neon-authorized-dry-run.json`,
`neon-migration-result.json` and test XML beside the retained backup. It restores
the prior environment and clears/disposes its credential variables in `finally`.
As with any database client, managed process memory cannot promise secure erasure
of every temporary string; never enable PowerShell transcription/debug tracing.

Production-connected dry run, apply, administrator login and deployed data display
are not verified until this runner succeeds with the privately supplied URL and
the authenticated application is checked. No production credential is stored.
