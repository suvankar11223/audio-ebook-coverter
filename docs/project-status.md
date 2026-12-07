# Project audit — 8 December 2026

Update: the private cloud preview now has account-free browser workspaces, ownership/RLS, private object manifests, durable job leases, and applied migrations. Real two-workspace isolation and cold-cache ebook recovery checks passed. The website now has 18 px UI text and 22 px default reading text with a reading-size control. See [current cloud status](cloud-setup.md); the earlier audit below records the local baseline and outstanding product-quality work, and its earlier missing-cloud statements are superseded by that update.

## Local access: repaired and verified

The previous chat-owned Uvicorn process held port 8000 while its HTTP health endpoint timed out. Restricted process inspection initially obscured that listener. Host inspection confirmed a listener on 127.0.0.1:8000, process 21312, but no health response within five seconds. Stopping that specific tool-owned process and launching a detached Windows process restored access. The precise internal reason that the previous process stopped serving HTTP was not established; it is not evidence of a missing font, malformed Odia text, or an application page error.

`Start.ps1` now launches Python independently of the chat command session, redirects output/error to `data/logs`, checks HTTP health before reporting success, reuses a responding server, and reports an occupied but unresponsive port instead of silently opening a broken page. `Start Studio.cmd` invokes this launcher from its own directory. This is a manual local launcher, not an installed Windows service or automatic startup at login.

Verified after the launch command exited:

- Re-running the launcher succeeds without a second server.
- `/` returns HTTP 200.
- `/api/health` returns `status: ok` and both FFmpeg and FFprobe available.
- The in-app browser opens the actual Odia library page and the new-recording dialog, including Customize, permission, and privacy controls. A screenshot confirmed the dialog renders without overlap at that desktop viewport.
- The health response reports both transcription and editorial AI **unconfigured**. No real Sarvam requests or Odia model benchmarks were run.

## What is implemented

| Area | Actual behavior | Validation limit |
| --- | --- | --- |
| Local library | SQLite project storage and responsive Odia interface | No accounts or cross-device library |
| Input | MP3, WAV, M4A, MP4, OGG, Opus, WebM uploads; optional title and design defaults | File picker accepts exported voice notes; no WhatsApp account integration |
| Audio preparation | FFprobe validation; separate mono 16 kHz normalized WAV; silence-aware overlapping chunks; checkpoints | Silence detection is not a trained VAD; no representative speech evaluation |
| Transcription | Sarvam adapter, retries, chunk checkpoints, word-time reconstruction | Disabled until credentials are configured; real provider behavior untested |
| Transcript editing | Timestamp playback, manual text entry, corrections, short clips, unfinished-review filter | Filter is review status, not calibrated uncertainty detection |
| Knowledge inventory | Manual entries, source IDs, optional AI suggestions from selected transcript | No automatic extraction over a whole long recording |
| Manuscript | Manual chapters, source-linked paragraphs, saved edits; optional AI paragraph suggestions | Human chooses sources and knowledge entries; no complete automatic book orchestration |
| Undo | Snapshot before transcript/paragraph edits; restore; source transcript replacement | No undo for deletion, chapter creation, or knowledge edits; no full-book version model |
| Privacy | Permission checkbox; private recording blocks cloud routes at server | Local app is unauthenticated; external web fonts remain; no encrypted object store |
| Speaker context | Per-project speaker/occasion/glossary and optional browser memory; hints supplied to editorial model | No shared series profile; glossary not passed as ASR keyterm prompting |
| Verification | Valid source IDs, transcript citation counts, knowledge source coverage | Does not prove meaning preservation, detect hallucinations, or require explicit semantic approval |
| Publishing | EPUB ZIP/XML, DOCX, printable HTML for browser PDF; source timestamps | No EPUBCheck run; EPUB fonts now embedded; no native-reader rendering review; PDF is browser print |
| Engagement | Title preview, saved chapters, downloadable PNG quote card | No streaming chapter generation, automatic social share, or public audio snippet |

## Remaining work, in order

### P0 — finish a reliable single-user audio-to-book workflow

1. **Configure and exercise live providers.** Add the key locally in `.env` using `.env.example`; do not put it into chat, frontend code, or source control. Use a consented Odia sample and record provider/model settings, cost, errors, timestamps, and output. Current adapters have only local integration coverage.
2. **Durable processing jobs.** Replace in-process HTTP background tasks with a persisted job queue and worker, atomic job acquisition, heartbeat, restart recovery, and per-stage artifacts. The current startup recovery marks work failed; it does not automatically resume it. Prevent concurrent prepare/transcribe/manual-edit requests from overwriting state.
3. **End-to-end orchestration.** Add a clear Start book action that runs transcript editing, inventory extraction, semantic topic segmentation, outline planning, chapter writing, continuity, proofing, and review scheduling in bounded stages. Currently the editor must select and request work manually.
4. **Preservation and review gate.** Explicitly map knowledge units to manuscript blocks, require human verification for unresolved items, track omitted items with reasons, detect source-order violations and duplicates, and distinguish citation coverage from semantic completeness. The current `publish_ready` field indicates a limited citation gate and must not be treated as publication-quality approval.
5. **Robust transcript reconstruction.** Benchmark boundary words, overlap duplicates, uncertain names, verses, numbers, pauses, and multi-speaker speech. The no-word-timestamps fallback currently retains full chunk text, so overlapped speech may repeat. Add tests using realistic recorded speech and simulated partial provider responses.
6. **Persist AI proposals and costs.** Knowledge/draft suggestions currently live in the browser until accepted. Save proposals, rejection/revision reasons, model response metadata, source revisions, and costs so a refresh or restart does not lose editorial work.

### P1 — quality evidence and publishing

7. **ASR selection.** Benchmark Sarvam against IndicConformer/IndicWhisper with a licensed corpus covering clear/noisy speech, Odia-English, Sambalpuri/other varieties, quotations, names, and speakers. Measure WER/CER; no accuracy claims are established.
8. **Fidelity evaluation.** Native Odia reviewers must compare recordings and final chapters for explanations, stories, conditions, argument flow, tone, unsupported claims, and missing teachings. The brief's coverage and quality numbers remain targets.
9. **Review that detects problems.** Build and calibrate uncertainty signals for names, verses, empty/misaligned transcript, and disagreement. Add human-reviewed corrections with provenance. Current unfinished-review filtering does not select only genuinely risky passages.
10. **Publishing quality.** Licensed Odia fonts are now bundled; confirm complex-script shaping, integrate EPUBCheck, add navigable DOCX contents, strengthen book covers and chapter layouts, implement reliable server PDF rendering, and inspect outputs on actual target readers and phones.
11. **Series and glossary.** Multiple recordings per book, cross-recording chronology, shared speaker profiles, editorial terminology enforcement, and ASR keyterm support.

### P2 — deployment and convenience

12. **Production operations.** Authentication/authorization, migrations, backup/restore, encrypted storage, retention, upload and processing quotas, cost limits, structured logs, metrics, queue monitoring, worker cancellation, and load/recovery validation. The present localhost binding is deliberate; a phone cannot use this computer's 127.0.0.1.
13. **Mobile intake.** A secured hosted app/PWA and supported share-target flow, followed by a separately authorized WhatsApp integration if required. Exported voice-note upload is the only current WhatsApp-related intake.
14. **Broader editing safeguards.** Recoverable project deletion, chapter/knowledge editing, full-book revisions and restore, and preserving form state while background updates arrive. Existing paragraph/segment history does not cover all actions.
15. **Search and reading.** Reader navigation, concept search, grounded question answering with references, and source-linked audio sharing with access controls.
16. **Accessibility and user trials.** Mobile layouts, font sizes/contrast, screen readers, keyboard flows, low bandwidth, and actual elderly/nontechnical Odia users. Only the desktop library and setup dialog have been visually inspected so far.

## Checks completed in this audit

`python scripts/check_workflow.py` passed using a temporary database and generated WAV. It covers actual FFmpeg preparation, transcript ordering, whitespace validation, invalid citation rejection, coverage gating, permission enforcement, private-mode cloud blocking, edit history/restore, EPUB/DOCX XML parsing, print HTML, and deletion. This is a local software check, not an Odia speech or literary-quality benchmark.

`node --check app/static/app.js` and `node --check app/static/ease.js` passed. Browser inspection confirmed the library and recording setup are reachable. No production-readiness percentage is assigned because the core automatic pipeline and quality acceptance evidence are still missing.
