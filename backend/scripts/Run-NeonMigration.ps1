param(
    [switch]$UseRetainedSnapshot,
    [string]$PostgresBin = 'C:\Users\vonte\Documents\Codex\2026-11-04\15-minute-advance-customer-notification-system-3\work\runtime\postgres\pgsql\bin'
)
$ErrorActionPreference = 'Stop'
$backend = Split-Path -Parent $PSScriptRoot
$project = Split-Path -Parent $backend
$workspace = Split-Path -Parent (Split-Path -Parent $project)
$evidence = Join-Path $workspace 'outputs\migration-preflight-20261202-191826'
$source = Join-Path $evidence 'tara-local-backup.db'
$reportRoot = Join-Path $backend 'reports_generated'
$expectedHash = '11a49a9aac9861af944a4b6f9c8236431ee4da7406c872862ff5c83486e151f0'
$priorUrl = $env:DATABASE_URL
$priorEnvironment = $env:ENVIRONMENT
$priorPgBin = $env:TARA_TEST_PG_BIN
$privateConnection = $null
$connectionPointer = [IntPtr]::Zero
$priorLocation = Get-Location
try {
    if (-not (Test-Path -LiteralPath $source)) { throw 'Retained SQLite backup is missing.' }
    if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedHash) { throw 'Retained backup fingerprint changed. No migration attempted.' }
    $runtimeDb = Join-Path $backend 'tara.db'
    $baseline = Get-Content -LiteralPath (Join-Path $evidence 'local-inventory.json') -Raw | ConvertFrom-Json
    if ((Test-Path -LiteralPath $runtimeDb) -and -not $UseRetainedSnapshot) {
        if ((Get-FileHash -LiteralPath $runtimeDb -Algorithm SHA256).Hash.ToLowerInvariant() -ne $baseline.original_sha256_after) {
            throw 'Local runtime data changed after the retained backup. Stop: choose a newly verified snapshot, or explicitly authorize -UseRetainedSnapshot to exclude newer records. No Neon connection attempted.'
        }
    }
    foreach ($executable in @('initdb.exe','pg_ctl.exe')) {
        if (-not (Test-Path -LiteralPath (Join-Path $PostgresBin $executable))) { throw 'Disposable PostgreSQL test binaries unavailable. No migration attempted.' }
    }
    Set-Location -LiteralPath $backend
    $env:DATABASE_URL = 'sqlite:///:memory:'
    $env:ENVIRONMENT = 'test'
    $env:TARA_TEST_PG_BIN = $PostgresBin
    python -B -c "import psycopg"
    if ($LASTEXITCODE -ne 0) {
        python -m pip install 'psycopg[binary]>=3.2,<4'
        if ($LASTEXITCODE -ne 0) { throw 'Required PostgreSQL driver installation failed.' }
    }
    Write-Host 'Validating importer against a NEW disposable localhost PostgreSQL cluster. No Neon connection has been requested.'
    $testReport = Join-Path $evidence 'migration-tool-tests.xml'
    python -B -m pytest tests/test_migration_preflight.py tests/test_migration_import.py tests/test_migration_postgres.py tests/test_report_assurance.py tests/test_release_workflows.py::test_candidate_cve_and_evidence_based_remediation -q --tb=short "--junitxml=$testReport"
    if ($LASTEXITCODE -ne 0) { throw 'Migration tests failed. No production connection or migration attempted.' }
    [xml]$testResults = Get-Content -LiteralPath $testReport -Raw
    foreach ($suite in $testResults.SelectNodes('//testsuite')) {
        if ([int]$suite.skipped -gt 0 -or [int]$suite.failures -gt 0 -or [int]$suite.errors -gt 0) { throw 'Incomplete migration test coverage. Refusing production migration.' }
    }
    $privateConnection = Read-Host 'Paste the Neon PostgreSQL connection string privately (input hidden)' -AsSecureString
    $connectionPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($privateConnection)
    $env:DATABASE_URL = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($connectionPointer)
    $dryReport = Join-Path $evidence 'neon-authorized-dry-run.json'
    $applyReport = Join-Path $evidence 'neon-migration-result.json'
    python -B scripts/migrate_local_to_neon.py --source-sqlite $source --report-root $reportRoot --dry-run --report $dryReport
    if ($LASTEXITCODE -ne 0) { throw 'Production dry run refused. No production writes attempted. Review the sanitized reason.' }
    $plan = Get-Content -LiteralPath $dryReport -Raw | ConvertFrom-Json
    if ($plan.status -eq 'ALREADY IMPORTED') { Write-Host 'Source already imported; archive and native audit validated. No duplicate import.'; return }
    if (-not $plan.plan_sha256) { throw 'No validated plan fingerprint; refusing migration.' }
    Write-Host 'Applying the authorized, validated plan in one transaction; any conflict or validation failure rolls it back.'
    python -B scripts/migrate_local_to_neon.py --source-sqlite $source --report-root $reportRoot --apply --approved-plan $plan.plan_sha256 --report $applyReport
    if ($LASTEXITCODE -ne 0) { throw 'Apply failed or was refused. Inspect the sanitized message; do not assume migration completed.' }
    if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedHash) { throw 'Backup fingerprint changed unexpectedly.' }
    Write-Host "Completed. Sanitized report: $applyReport"
}
finally {
    if ($connectionPointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($connectionPointer) }
    if ($null -ne $privateConnection) { $privateConnection.Dispose() }
    $env:DATABASE_URL = $priorUrl
    $env:ENVIRONMENT = $priorEnvironment
    $env:TARA_TEST_PG_BIN = $priorPgBin
    Set-Location $priorLocation
    Remove-Variable priorUrl, privateConnection, connectionPointer -ErrorAction SilentlyContinue
}
