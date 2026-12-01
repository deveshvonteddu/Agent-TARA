# TARA deployment and API permissions

The main API applies one policy to all operational routes. A request without an accepted credential receives HTTP 401. A signed-in account without the required role receives HTTP 403. The policy uses the current role stored in the database. The existing Security Analyst, OT Operator and Read-Only Viewer labels also accept their short forms Analyst, Operator and Viewer.

| Route group | Viewer | Analyst | Operator | Administrator |
|---|---|---|---|---|
| Dashboard, assets and findings detail, risk, audit history | Read | Read | Read | Read |
| Asset registration, editing, deletion and CSV import | | | | Execute |
| Water and electricity status, readings and consumption | Read | Read | Read | Read |
| Water ingestion, external water sync and electricity upload | | | Execute | Execute |
| Assessment runs | | Execute | | Execute |
| Remediation records | Read | Read | Read | Read |
| Remediation approve, start, record completion and verify | | | Execute | Execute |
| Existing report list and PDF download | Read | Read | Read | Read |
| Report generation and findings CSV export | | Execute | | Execute |
| Audit chain verification | | | | Execute |
| NVD lookup and search | | Execute | | Execute |
| CISA KEV catalog and integration status | Read | Read | Read | Read |
| CISA sync and integration probes | | | | Execute |
| Model registry and metrics, simulation state/scenarios, assistant status | Read | Read | Read | Read |
| Model inference and assistant chat | | Execute | Execute | Execute |
| Simulation selection, stepping and controls | | | Execute | Execute |
| Own profile and logout | Own session | Own session | Own session | Own session |

Login and the minimal health endpoint are public. The existing water gateway may submit a valid signed reading with the configured HMAC secret without a user JWT. A supplied bearer credential is always subject to the user role check. The standalone Simulation Lab is a separate synthetic demonstration process with no operational data. Keep it on loopback and outside the production reverse proxy.

## Production configuration

- Set `ENVIRONMENT=production` and `DEBUG=false`. External environment variables take precedence over the backend dotenv file.
- Supply separate, randomly generated `SECRET_KEY` and `TELEMETRY_HMAC_SECRET` values of at least 32 bytes. Rotate both defaults before production. Update authorized gateway configuration when rotating its HMAC secret.
- On a fresh production database, supply `ADMIN_BOOTSTRAP_PASSWORD` with a unique password of at least 16 characters. Remove the bootstrap variable after initial provisioning. On an existing database, rotate the development administrator's credential through the deployment's account provisioning process before starting production.
- Set `DATABASE_URL` to the intended persistent database and use a single HTTPS origin for the built frontend and its relative `/api` requests. Configure your reverse proxy to route `/api` to FastAPI. Start the Vite dev server only for local development.
- Live providers remain optional. Configure NVD, water, electricity, or assistant keys only for the integrations you use.

Startup creates the `revoked_access_tokens` table if needed. Existing database rows remain intact. Pre-upgrade tokens lack a session ID and require a fresh login. Logout revokes the current token through expiration, and other logins remain independent.

Historical finding labels remain in the database. Current finding views and new CSV exports identify unsupported historical confirmations and distinguish recorded completion from evidence-backed verification. Archived PDF files remain snapshots from their original generation time.

## Manual browser release check

1. Start FastAPI against a disposable database and open the frontend on the same origin or via the development Vite proxy. Confirm login and profile work and the console and network logs show no unexpected errors.
2. As Administrator, create and update a test asset, verify the audit trail, and confirm integration controls reject a Viewer. As Analyst, run a targeted assessment and create and download a PDF and CSV using the authenticated download actions.
3. As Operator, ingest a test reading for the test asset, run an allowed simulation control, and record remediation completion. Confirm the UI distinguishes recorded completion, unsupported verification, and a successful inventory metadata recheck.
4. As Viewer, read the dashboard, findings, models, and audit history. Confirm mutation requests show permission errors and the records remain unchanged. Sign out, confirm the revoked session is rejected, and sign in again.
5. Check NVD and CISA availability, stale/error labels, and report downloads on the intended deployment host. Keep the browser network evidence for the release decision.
