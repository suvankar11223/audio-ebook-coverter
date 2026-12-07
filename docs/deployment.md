# Deployment and release controls

## Current supported topology

The application serves static assets and APIs from one FastAPI process. The pinned Supabase browser SDK is bundled with `npm run build`; Docker builds and copies it automatically. Cloud mode now implements email sign-in, RLS ownership, private storage, persistent job leases, and versioned migrations. See [current cloud setup and validation](cloud-setup.md).

The container supports development and isolated CI. `APP_ENV=production` still fails readiness pending hosted staging, browser upload resume, realistic long-recording recovery/load checks, and native Odia acceptance. These release requirements are recorded in `app/operations.py`; adding credentials does not establish publication quality.

## Fresh clone

```powershell
git clone https://github.com/suvankar11223/audio-ebook-coverter.git
cd audio-ebook-coverter
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
npm ci --ignore-scripts
npm run build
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

The production workflow is manual, serialized, and fails the explicit release gate. It has no deployment hook or hosting credential consumption yet. GitHub main-branch protection has been applied, requiring a pull request, backend, container, five browser configurations, and dependency security checks, including for administrators. A public production deployment must not use development mode to evade the gate.

## Render and Cloudflare

`render.yaml` is a production configuration preview with automatic deployment disabled and `/health/ready` as the health path. It will not become healthy with the current application. Do not deploy it expecting persistent user files: Render free services have an ephemeral filesystem and sleep after inactivity. Private object storage and durable job state must be integrated first. No paid disk or service is configured. [Render limitations](https://render.com/docs/free).

If a separate Cloudflare frontend is later introduced, implement explicit API-base configuration and authentication first. Every current frontend request uses same-origin `/api`; copying the files to Pages alone would break it. Keeping this app on one origin is the presently implemented topology.

A dedicated free Supabase project now exists in sangha Org, with the initial migration applied and private Auth/RLS/storage recovery smoke checks passing. Unrelated projects were not modified. Object manifests split backend uploads into parts of at most 40 MiB. Browser-to-server upload resumption and realistic long-audio acceptance remain unfinished. [Storage upload limits](https://supabase.com/docs/guides/storage/uploads/file-limits).

## Release order

1. Complete storage, auth, ownership, migrations, jobs, and public browser flows; validate them in an isolated environment.
2. Run backend, browser, container, dependency, recovery, real Odia quality, and human acceptance gates.
3. Build a release for one immutable Git commit and record schema compatibility and provider/model settings.
4. Deploy that exact commit to staging; verify `/api/v1/version`, healthy readiness, and upload-to-download on the remote URL.
5. Complete a concrete production review, deploy, poll hosting completion, then check running commit and smoke tests. An HTTP response from a deploy hook alone is not release success.
6. Record a known-good release and the tested rollback procedure before enabling automated rollout.

The live-provider suite, multi-user release flow, hosted staging, public service, and automated compatible rollback are not implemented by adding these configuration files. No paid infrastructure has been enabled.
