# Account-free private cloud preview — 8 December 2026

Users go straight to the library and upload a recording. The form asks only for a file, optional title and recording permission; category/design/privacy choices are under Customize. Speaker, occasion and common-terms fields are removed. The OS file picker shows all files so MP4 videos are not hidden by MIME filters; supported recording extensions and size are validated after selection and again by the server. There is no registration, login, email, password, or Supabase Auth call. Each browser automatically gets a signed HttpOnly workspace cookie. Knowing a project ID never grants access to another visitor's recordings. “Save access link” downloads a private recovery link for another device or after clearing browser data. The link grants access to that workspace, expires after one year, and must be kept private. Save a fresh link before expiry.

## Setup

1. Install Python dependencies with `python -m pip install -r requirements-dev.txt`. Browser code is plain local JavaScript/CSS. No npm install, frontend compilation, login SDK, or external CDN is required.
2. Local mode uses `DATA_BACKEND=local` and SQLite on this computer. Private cloud mode uses `DATA_BACKEND=supabase`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `DATABASE_URL`, and `WORKSPACE_SIGNING_KEY` in ignored `.env` or host secret settings. Use the `postgresql+psycopg` transaction-pooler connection string. The signing key must be a stable random secret of at least 32 characters, preserved across deployments. Replacing it invalidates existing cookies and recovery links. No browser key or customer account is required.
3. The dedicated free `katharu-pustaka` Supabase project in sangha Org is in Mumbai. Initial migration `20261207195823_persistent_publishing.sql` matches remote migration history. It creates ownership policies, private buckets, manifests and durable jobs. Do not regenerate the initial schema against an existing deployment; use new forward migrations for changes.
4. Start with `Start Studio.cmd`, then open http://127.0.0.1:8000. Cloud workspaces open automatically. Cookies are HttpOnly and SameSite Strict; staging/production cookies additionally require HTTPS. State-changing requests reject a foreign Origin. PostgreSQL transactions use the verified workspace identity under RLS. Anonymous direct Data API calls cannot impersonate that workspace.
5. Run `python -m pytest -m 'not e2e'` and the browser suite. Ordinary CI overwrites local credentials, uses disposable SQLite/media, and never contacts the cloud.
6. `scripts/check_cloud.py` is opt-in: set `ALLOW_CLOUD_SMOKE=dedicated-development-project` and run it while the local cloud server is running. It creates only its own small book fixture, checks separate browser workspaces, real PostgreSQL RLS, private audio, persistent worker processing, ebook recovery and access-link transfer, then deletes that fixture. It creates no Auth accounts, sends no email, and calls no paid AI service. Never point destructive tests at customer data.

## Persistence and limits

Original recordings, prepared chunks, and generated EPUB/DOCX artifacts are stored in private buckets. Deterministic keys and SHA-256 manifests split backend transfers into parts no larger than 40 MiB. A backend retry reuses acknowledged parts. Missing local originals and finished ebooks restore from their manifests; each part and complete recording is checked before replacing the cache file. Downloads and audio use the browser's same-origin private workspace cookie.

Prepare/transcribe jobs persist status, attempts and expiring leases. One job runs at a time. Heartbeats renew a running lease; a restarted worker reclaims expired work. Completed transcript chunks are checkpoints. Recovery stops after five failed acquisitions and exposes a manual retry. A sleeping host executes no work; it can resume only after waking and dependencies become available. Provider calls can repeat across a crash before their checkpoint commits; no exactly-once billing guarantee is made.

A serialized 850 MiB project-wide reservation budget covers source, chunk and ebook assets together. Old ebook revisions count until project deletion. This is an application budget, not a provider billing guarantee. Browser-to-server upload resumption, automatic retention cleanup, public abuse/rate limits, and realistic long-audio load/failure acceptance remain unfinished. There is no paid capacity expansion or automatic paid upgrade.

## CI and deployment order

1. Changes use a pull request to protected main. Required backend, five browser/viewport, container and dependency checks must pass. CI uses pinned Python dependencies and a non-root Linux container. The browser SDK/build steps have been removed because the account-free interface needs neither.
2. Finish hosted staging, browser upload resume, public abuse controls, long-recording interruption/load checks and native Odia acceptance. Production readiness deliberately fails until these release requirements are reviewed. Do not bypass the production gate by exposing development mode publicly.
3. `render.yaml` names the free service and required secret settings. Automatic deployment remains off; no Render/Vercel/Netlify hosting account or live public deployment has been configured. No paid resources were enabled.
4. Deploy an exact Git commit to staging, check the running version, and run remote upload-to-download and restart recovery checks. A deploy-hook response alone is insufficient. Cloud schema updates need compatible forward migrations and tested recovery. Local SQLite backup scripts do not back up Supabase.

[Render free services sleep and have ephemeral disks](https://render.com/docs/free), and [Supabase free projects can pause](https://supabase.com/docs/guides/platform/free-project-pausing). Persistence reduces data loss after restart; it cannot guarantee permanent availability or override provider policies. The app does not generate artificial keep-alive traffic to promise perpetual free uptime.

## Readability and quality

UI/forms use 18 px text, buttons 17 px and reading text 22 px by default, with darker supporting text and generous line spacing. Reading size supports 20/22/24/28 px and is remembered on the device. DOCX/print body text is 15 pt, book titles 32 pt and chapter titles 24 pt. EPUB includes licensed Odia fonts.

Synthetic tests validate software behavior, privacy and downloadable file structure. They do not establish Odia transcription accuracy, meaning preservation, native-reader shaping, professional literary quality or measured throughput. A consented representative recording and a configured speech provider are required for those measurements. Server-generated PDF and full automatic book orchestration remain unfinished; PDF currently uses browser print.
