# Deployment foundation validation — 8 December 2026

Account-free preview update: the full local suite passed 28 tests, including mobile file-picker upload and real FFmpeg audio preparation for WAV and uppercase-extension MP4/MPEG/MPG, including PCM WAV browser playback of MPEG inputs, followed by EPUB/DOCX downloads. Real private cloud smoke passed separate browser workspaces, PostgreSQL RLS, private audio, persistent worker processing, FFmpeg, cold-cache original/EPUB/DOCX recovery, and access-link transfer/tamper rejection. Its book fixture was deleted; no Auth accounts, email or AI calls were used. The simplified Python-only deployment image built successfully. Earlier Auth/SDK experiments and the 19-test foundation evidence below describe preceding implementations; see [current account-free setup](cloud-setup.md).

## Executed locally

| Check | Observed result |
| --- | --- |
| Fresh isolated Python environment | Declared runtime/dev dependencies installed successfully |
| Full pytest suite after final font changes | 19 passed; one upstream Starlette legacy-httpx deprecation warning |
| Browser upload → manual transcript → chapter → knowledge → refresh → EPUB/DOCX downloads | Chromium desktop passed against a disposable local server |
| Phone-sized browser journey | Chromium narrow viewport passed; not a physical Android/iPhone test |
| Runtime dependency advisories | `pip-audit -r requirements.lock`: no known vulnerabilities found at check time |
| Runtime dependency consistency | `pip check`: no broken requirements |
| Python lint and JavaScript syntax | Passed |
| YAML configuration parsing | CI, security, monitoring, production preflight, Compose, Render parsed |
| Linux image | Built with Python 3.12, FFmpeg/FFprobe and locally bundled fonts |
| Container HTTP | Liveness/readiness/version identity check passed with configured `local-validation` commit |
| Container privileges | User ID 10001 |
| Odia font presence | `fc-match 'Noto Serif Oriya'` resolves to bundled NotoSerifOriya.ttf |
| EPUB fonts | Binary font and OFL license presence asserted; font checksums verified against pinned-source manifest |
| Local backup/restore | Synthetic SQLite/media roundtrip, path rebasing, no-overwrite guard, processing refusal passed |
| Production controls | Production-mode private routes/readiness fail closed; diagnostics require operator token |

The tests create synthetic audio and manually authored Odia text. They do not measure speech recognition or literary quality, and they do not establish user-account isolation. Test mocks stay inside the isolated test suite.

## Not executed or not implemented

- Real consented long Odia recordings, live provider evaluations, quota budgets, and native-reader acceptance.
- EPUBCheck and reader/device shaping validation; DOCX font embedding; server-generated PDF.
- Physical Android/iPhone trials and native-reader rendering acceptance remain required; browser engine/viewport CI is not a substitute.
- Public staging/production, independent-network access, registration/login, Supabase/RLS integration, logical storage-part recovery, and durable queue recovery.
- Compatible cloud rollback, remote database restore, load/fault injection at deployment scale, and real beta-user tasks.

No production-readiness percentage is assigned. The production release preflight intentionally fails while the implementation blockers remain. Dependency advisories and successful local tests are evidence for this foundation, not a guarantee of security or AI fidelity.

## Executed on GitHub Actions

Code commit `b4e5b25562e765142d2b18a00008812784a62275` passed [CI run 47901061811](https://github.com/suvankar11223/audio-ebook-coverter/actions/runs/47901061811): backend, Linux container, desktop Chromium/Firefox/WebKit, narrow Chromium, and narrow WebKit. The exact running container commit was checked in CI. [Dependency security run 47901064647](https://github.com/suvankar11223/audio-ebook-coverter/actions/runs/47901064647) also passed. Traces and screenshots are attached to the workflow artifacts with seven-day retention.

The initial unrelated Dependabot bootstrap run reported a startup failure with no jobs. It is not counted as a successful update scan, and it did not prevent the explicitly started CI/security runs from completing successfully. Review future dependency update PRs through the same required checks.
