# Deployment and release controls

## Current supported topology

The application serves static assets and APIs from one FastAPI process. There is no Vite build, React Router, user registration, or Supabase integration. Docker packages the real app structure. Creating empty frontend/backend folders or supplying Cloudflare variables would not implement those services.

The local container supports development and isolated CI. It is not yet a public multi-user service. `APP_ENV=production` fails readiness and returns 503 for application and private-data routes until real ownership/authentication, durable cloud storage, a persistent job queue, migrations, and Odia acceptance evidence are implemented. Those missing components are recorded in `app/operations.py`, not controlled by flags claiming success.

## Fresh clone

```powershell
git clone https://github.com/suvankar11223/audio-ebook-coverter.git
cd audio-ebook-coverter
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Install FFmpeg and FFprobe on PATH for native operation. Start with `Start Studio.cmd`. Or run `docker compose up --build -d` and open http://127.0.0.1:10000. Compose publishes only to localhost and keeps data in the named `studio-data` volume. Never run `docker compose down -v` on data you need to keep. Docker requires a working Linux engine; the Docker CLI alone is insufficient.

## Environment configuration

Use `APP_ENV=development` locally and `test` only for disposable test servers. `DATA_DIR` selects local files; omitting `DATABASE_URL` derives the SQLite path from that directory. `OPERATOR_TOKEN` protects `/health/dependencies`; keep it in local/host secret settings. `RELEASE_COMMIT` identifies the build. `ALLOWED_ORIGINS` is a comma-separated exact origin allowlist, unused for this same-origin interface. `MAX_RECORDING_DURATION_SECONDS` defaults to three hours. `SARVAM_API_KEY` enables optional cloud adapters and must never be committed. Tests overwrite credentials with empty/test values and create their own data directory.

Endpoints:

| Endpoint | Purpose |
| --- | --- |
| `/health/live` | Process liveness; no dependency diagnostics |
| `/health/ready` | Database query, storage write/read, FFmpeg/FFprobe, production gate; 503 on failure |
| `/health/dependencies` | Detailed checks with operator Bearer token only |
| `/api/v1/version` | Service identity, environment, exact configured commit |
| `/api/v1/service-status` | Public capability status without private records or keys |

Readiness checks do not call paid AI providers. No API key is interpreted as proof of AI correctness.

## GitHub Actions

CI runs lint/syntax checks, isolated backend/recovery tests, five browser/viewport configurations, and a Linux image build plus HTTP/commit verification. Security runs dependency advisories weekly and on code changes. Test traces and screenshots are short-lived artifacts containing only synthetic test data. These files are workflows to execute, not evidence that remote Actions has already passed.

The production workflow is manual, serialized, and fails the explicit release gate. It deliberately has no deployment hook or hosting credential consumption yet. Configure branch protection to require CI and dependency security after the repository and workflows are available. That setting has not been applied automatically. A public deployment must not use development mode to evade the gate.

## Render and Cloudflare

`render.yaml` is a production configuration preview with automatic deployment disabled and `/health/ready` as the health path. It will not become healthy with the current application. Do not deploy it expecting persistent user files: Render free services have an ephemeral filesystem and sleep after inactivity. Private object storage and durable job state must be integrated first. No paid disk or service is configured. [Render limitations](https://render.com/docs/free).

If a separate Cloudflare frontend is later introduced, implement explicit API-base configuration and authentication first. Every current frontend request uses same-origin `/api`; copying the files to Pages alone would break it. Keeping this app on one origin is the presently implemented topology.

Supabase cloud projects visible through the connected account were inactive and unrelated to this app. None were modified. A dedicated project, reviewed migrations, Auth, RLS, private bucket policies, and logical storage-part manifests remain required before the brief's free-cloud architecture can be accepted. Free projects cap uploaded objects at 50 MB; do not assume a 500 MB recording is a single allowed storage object. [Storage upload limits](https://supabase.com/docs/guides/storage/uploads/file-limits).

## Release order

1. Complete storage, auth, ownership, migrations, jobs, and public browser flows; validate them in an isolated environment.
2. Run backend, browser, container, dependency, recovery, real Odia quality, and human acceptance gates.
3. Build a release for one immutable Git commit and record schema compatibility and provider/model settings.
4. Deploy that exact commit to staging; verify `/api/v1/version`, healthy readiness, and upload-to-download on the remote URL.
5. Complete a concrete production review, deploy, poll hosting completion, then check running commit and smoke tests. An HTTP response from a deploy hook alone is not release success.
6. Record a known-good release and the tested rollback procedure before enabling automated rollout.

The live-provider suite, multi-user release flow, hosted staging, public service, and automated compatible rollback are not implemented by adding these configuration files. No paid infrastructure has been enabled.
