# କଥାରୁ ପୁସ୍ତକ · KathaRuPustaka

A local-first Odia audio publishing studio. It prepares long recordings, can transcribe Odia through an explicitly configured provider, and gives editors a traceable manuscript workflow that keeps source timestamps attached to published paragraphs.

Deployment work is tracked in [deployment.md](docs/deployment.md), automated checks in [testing.md](docs/testing.md), and offline backup/restore in [recovery-runbook.md](docs/recovery-runbook.md). Run `docker compose up --build -d` for the local Linux container. Runtime package versions are pinned in `requirements.lock`; direct dependency names are in `requirements.in`. The container base and operating-system security packages are updated at build time and are not a byte-for-byte image lock.

**Public deployment is intentionally blocked:** the private Supabase preview now implements account-free private workspaces, ownership/RLS, private storage, persistent jobs, and migrations. `APP_ENV=production` still returns HTTP 503 pending hosted staging, long-recording recovery/load acceptance, and native Odia acceptance. See [cloud setup and verified limits](docs/cloud-setup.md).

This repository is a working pilot foundation. It does not claim that AI editorial generation, literary quality, or knowledge-completeness has been validated. Chapters and literary paragraphs are written or reviewed by the editor; the application stores their source links and checks those links before export.

## Run locally

On this configured Windows machine, double-click **Start Studio.cmd**, or run `powershell -File .\Start.ps1`. The launcher starts a detached background server, checks its HTTP health endpoint, and opens the page only after it responds. Logs are kept in `data/logs/`. Running it again reuses a responding server. `127.0.0.1` works on this computer only; a phone requires a separately secured deployment.

Requirements: Python 3.11 or newer and FFmpeg/FFprobe available on `PATH`.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The API reference is at `/docs`.

Run the disposable local workflow check with `python scripts/check_workflow.py`. It exercises actual FFmpeg preparation, transcript ordering, source validation, paragraph edits, EPUB/DOCX XML parsing, print layout, and deletion in a temporary database. It makes no cloud calls and does not measure Odia recognition or literary accuracy. JavaScript syntax can be checked with `node --check app/static/app.js`.

The first launch creates `data/`, the SQLite database, and local recording/work directories. Original uploads are kept separately from normalized audio and chunks. Set `DATA_DIR` and `DATABASE_URL` together to move the local data store.

## Workflow

1. Add an MP3, WAV, M4A, or MP4 recording (up to `MAX_UPLOAD_MB`).
2. The app probes the audio, makes a mono 16 kHz WAV working copy with FFmpeg, and places overlapping chunks near detected silence where possible. The original stays unchanged. Chunk boundaries and statuses are persisted.
3. Optionally configure `SARVAM_API_KEY` in `.env`, restart the app, and explicitly choose **ଟ୍ରାନ୍ସକ୍ରାଇବ୍ କରନ୍ତୁ**. The current adapter uses Saaras v4, Odia (`od-IN`), and word timestamps. Chunks are checkpointed for retry. Sarvam REST is limited to 30 seconds per request; the chunker targets 24 seconds plus overlap. Provider calls may incur usage charges, and audio is sent to Sarvam only after that explicit action.
4. Listen to the original and edit transcript text. You can also add manually checked timestamped segments.
5. Optionally select transcript passages for Sarvam chat to suggest knowledge units; inspect and accept each one into the ledger. Select ledger entries for an Odia chapter draft. AI paragraphs appear as editable suggestions, and the editor must choose **ଯାଞ୍ଚ କରି ଅଧ୍ୟାୟରେ ଯୋଡ଼ନ୍ତୁ** before saving. Draft calls send the selected transcript/knowledge text to the configured provider and may incur charges. `SARVAM_LLM_MODEL` defaults to `sarvam-105b` and can be changed.
6. Review source-link coverage. The deterministic check detects uncited transcript segments and invalid citations; it does not establish semantic completeness or detect hallucinations.
7. Export EPUB 3 or DOCX. Open the print layout and use the browser's **Save as PDF** command for selectable text. Source timestamps are carried into exports as editorial references; the audio itself is not embedded.

## Configuration

See `.env.example` for limits and chunk settings. Leave `SARVAM_API_KEY` empty to keep transcription disabled; manual transcript entry remains available. The provider key is read from the server environment and is never returned by the API or sent to the browser.

## Architecture

`app/main.py` exposes project, recording, transcript, chapter, source verification, and export routes. `app/services/audio_processing.py` handles FFmpeg probing, normalization, silence detection, and chunk creation. `app/services/transcription.py` is the Sarvam adapter. `app/services/publishing.py` writes EPUB and DOCX. SQLAlchemy stores project metadata, transcript segments, chapters, content blocks, source IDs, chunk checkpoints, and stage status.

Local mode uses HTTP background tasks and SQLite. Supabase mode uses private workspace ownership, RLS, versioned SQL migrations, private part manifests, an 850 MiB storage reservation budget, and persistent leased jobs. See [cloud setup](docs/cloud-setup.md) for configuration, tested behavior, and remaining public-release requirements. Bind local operation to `127.0.0.1`.

## Odia quality and feasibility work still required

Before promising publication-quality AI output, benchmark representative Odia audio and have native Odia reviewers score transcription, terminology, dialect handling, verse handling, coverage, sequence, readability, and unsupported claims. Keep a held-out evaluation set covering clear/noisy audio, Sambalpuri and other regional speech, multi-speaker audio, Odia-English mixing, names, numbers, and spiritual or quoted passages. Record WER/CER, source-unit coverage, unsupported-claim count, sequence errors, EPUBCheck results, and reviewer ratings. The thresholds in the project brief are proposed targets, not measured results.

The Sarvam integration is an adapter choice to evaluate, not an endorsement that it is the best model for this corpus. The AI service checks that returned source IDs belong to the supplied passage set, but those checks do not prove that a claim is faithful or complete. Compare it against IndicConformer/IndicWhisper on a licensed, consented sample before selecting a production default. Native-script Odia EPUB, DOCX, and browser print output also need review on target readers and operating systems because font fallback and complex-script shaping vary.

## Data and rights

Local mode has no sign-in and stores files in the operating-system account. Cloud mode also requires no sign-in, but separates private workspaces with HttpOnly browser cookies and RLS. Save the private access link to recover a workspace after clearing browser data or changing devices. Treat the local data directory as private to the operating-system account. Back it up securely or delete it intentionally. Before uploading, confirm permission to process and publish the recording, especially private conversations and copyrighted lectures. Cloud transcription sends audio to the configured provider under its current terms.

Large recordings now use checksummed, resumable browser uploads and persistent finalization jobs. After audio preparation, the complete-book action performs checkpointed Sarvam transcription and source-linked chapter drafting, then saves EPUB/DOCX downloads. Set the provider key only in local/host secret settings. Generated books are reviewable drafts; see [large-recording workflow and limits](docs/cloud-setup.md).
