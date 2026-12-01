# Web Push security alerts

## Runtime configuration and independent status

VAPID environment variables must be available to the backend process at startup.
Variables set in one PowerShell window are not inherited by a backend launched
from a different/new window. Restarting that window without configuring it can
therefore make the server unavailable while Chrome retains permission and an old
browser subscription. This is a configuration state, not a delivery success.

Settings separately shows server capability, browser permission, browser
subscription, and registration for the authenticated account. Registration checks
use endpoint hashes, never another account's endpoint or encryption credentials.
Missing configuration is reported explicitly; no keys are generated or replaced
by the status check. Configure the existing backend variables using the existing
private file outside the web root. Do not put private keys in frontend variables.

Use an HTTPS origin, or a browser-trusted local development origin. Install the
backend requirements, including pywebpush. Generate a VAPID P-256 key pair with
your deployment's VAPID tooling and configure these backend variables:

- WEB_PUSH_PUBLIC_KEY is the URL-safe base64 uncompressed public point.
- WEB_PUSH_PRIVATE_KEY_FILE is the path to the corresponding private PEM, stored outside the frontend and web root.
- WEB_PUSH_SUBJECT is the contact URI used by VAPID, such as a deployment mailto URI.

Settings exposes Enable Security Alerts and Disable Security Alerts. Permission
is requested only from Enable. Subscription credentials are stored per account.
On a shared browser, disable alerts before handing it to another person.
Logout revokes the API session independently of this browser-level opt-in.

An assessment attempts a push for newly committed High/Critical non-simulated
hydraulic anomaly findings and High/Critical vulnerability candidate findings.
Nominal readings, historical findings, simulation telemetry, and remediation
events do not trigger delivery. Electricity ML findings currently carry low
confidence, so they are excluded. Water ingress must be followed by an
assessment to create the alertable finding.

The database reserves one delivery attempt per finding ID before contacting
providers. Distinct finding IDs can alert independently. Dispatch runs after the
assessment commits. Failures are best-effort, and HTTP 404/410 removes the
expired subscription. Restarting during dispatch can lose an alert. No
automatic retries are made. Supported endpoints are explicitly limited to
recognized FCM, Mozilla Autopush and Apple Web Push URL shapes, with redirects
disabled. Browser-specific endpoint variations require compatibility testing.

Notifications show generic alert text and severity. The worker opens the
same-origin Assessments page and does not intercept or cache requests.

## Release smoke check

Sign in as an authorized user and open Settings. Check unsupported and denied
permission behavior before testing opt-in on an HTTPS host with valid VAPID
configuration. Enable alerts, ingest a nominal water sample and assess the
asset, then confirm no notification appears. Ingest an anomalous sample for
that same test asset and run assessment. Confirm one OS notification appears,
its click opens Assessments, and rerunning the assessment sends no repeat.
Disable alerts and confirm a distinct eligible finding does not reach the
unsubscribed browser. Verify the private PEM and subscription keys are absent
from frontend output and logs.
