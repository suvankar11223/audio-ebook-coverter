# Private cloud preview — 8 December 2026

The dedicated `katharu-pustaka` Supabase project in sangha Org uses the free plan in Mumbai. The initial migration is `20261207195823_persistent_publishing.sql`; the local filename matches the remote migration history. It creates ownership policies, private recording/chunk/ebook/cover/manuscript buckets, durable job leases, and object manifests. Do not run the schema generator against an existing deployment: future changes require new migrations.

## Configure and build

1. Install Python dependencies with `python -m pip install -r requirements-dev.txt`. Install Node 22, then run `npm ci --ignore-scripts` and `npm run build`. The build bundles the pinned browser SDK locally; the browser does not download executable code from a CDN.
2. Keep `DATA_BACKEND=local` and SQLite for an offline single-user workspace. For the private cloud preview, set `DATA_BACKEND=supabase`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, and `DATABASE_URL` in ignored `.env` or host secret settings. The database URL uses the `postgresql+psycopg` driver and transaction pooler. No backend secret belongs in browser variables, GitHub source, screenshots, or chat.
3. Configure Supabase Auth URL settings with the actual site origin and permitted confirmation redirects (`http://127.0.0.1:8000` for this local preview, HTTPS origin for staging). Start locally with `Start Studio.cmd`. Cloud mode requires an email account; confirm registration by email before signing in. Confirmation email delivery/redirects, password recovery UX, and signup abuse controls still need hosted acceptance; the smoke uses synthetic pre-confirmed accounts and does not validate email delivery.
4. Run `python -m pytest -m 'not e2e'` and the browser suite. The ordinary CI suite overrides `.env` to use disposable local data and never receives cloud credentials.
5. Run `scripts/check_cloud.py` only against a dedicated development project, with `ALLOW_CLOUD_SMOKE=dedicated-development-project`. It creates two confirmed synthetic accounts without sending mail, verifies isolation and cold-cache recovery, then removes its own objects, rows, and accounts. Never target customer data. Cloud smoke checks are deliberately excluded from ordinary PR CI.

## What persists

Verified Auth identities determine ownership. API requests run database transactions as `authenticated` with that verified identity, and PostgreSQL RLS also protects direct Data API access. Backend object writes use a secret client. Browser clients have read-only object access restricted to their own folder; buckets remain private.

Recordings and prepared chunks use deterministic object keys and SHA-256 manifests. Parts are at most 40 MiB. A failed backend transfer checkpoints acknowledged parts; retrying the same source resumes those parts. Restoring a missing local recording validates each part and the complete file before atomically installing it. Finished EPUB/DOCX files are revision-keyed private artifacts and restore on a later download when the local cache is absent. Downloads require the owner's authenticated request. Playback uses separate, purpose-bound two-minute links.

Prepare/transcribe jobs persist their status, attempts, and expiring worker lease. One worker runs at a time. Leases renew during work and become claimable after a crash. Source chunks and completed transcription checkpoints persist independently. Recovery stops after five failed acquisitions and exposes a retryable failure. A sleeping host does not execute jobs; work resumes only after a host wakes and dependencies are available.

The storage reservation budget is 850 MiB across the project, covering source, chunk, and ebook assets together. It reserves bytes before upload under a PostgreSQL lock. It is an application budget, not a provider billing guarantee. Old ebook revisions count until project deletion. There is no paid capacity expansion, automatic paid upgrade, or infinite retention promise. Browser-to-server uploads still restart from the beginning if interrupted; resumable browser intake remains unfinished.

## Deployment and CI order

1. Use the protected `main` branch and a pull request. Required backend, five browser/viewport, container, and dependency checks must pass. CI builds the browser bundle and Linux image from lockfiles. Backend credentials must not be exposed to untrusted PR workflows.
2. Complete hosted staging, realistic long-audio interruption/load checks, browser upload resume, and native Odia acceptance. `APP_ENV=production` deliberately remains blocked until those release requirements are implemented and reviewed. Do not change to development mode to bypass that gate on a public production host.
3. Configure the free Render service from `render.yaml` only when the release gate permits it. Its required Supabase environment names are included; secret values are supplied in host settings. Automatic deployment stays off. No Render/Vercel/Netlify account or live deployment has been configured by these files.
4. Verify the exact running Git commit, remote upload-to-download journey, authentication isolation, and restart recovery before enabling rollout. A deploy-hook response alone does not establish success. Cloud schema changes need compatible forward migrations and a tested rollback/recovery procedure; local SQLite backup scripts do not back up Supabase.

Free infrastructure cannot guarantee permanent activity: [Render free services sleep and have ephemeral disks](https://render.com/docs/free), and [Supabase free projects can pause](https://supabase.com/docs/guides/platform/free-project-pausing). Persistent storage and leases reduce restart data loss; they cannot override provider availability, quotas, or account policies. The project does not use artificial traffic to claim guaranteed uptime.

## Checks observed

The live development smoke passed real Auth, two-user API/Data API/object isolation, original-audio restoration after deleting its local cache, playback-link tamper rejection, FFmpeg preparation, durable job creation, EPUB/DOCX downloads after cache removal, and fixture cleanup. No AI provider calls were made. The Supabase security advisor reported only the intentional deny-all `schema_revisions` table with RLS and no client policy; that internal revision table has no anonymous/authenticated grant.

The website uses 18 px general/form text, 17 px buttons, and 22 px reading text with generous line spacing. The reading-size menu supports 20/22/24/28 px, remembers the device setting, and syncs it to a signed-in account. Typography was checked in desktop and phone-sized browser journeys. Human Odia shaping/readability acceptance and physical-device testing remain separate requirements.
