# Testing and evidence

Run from the repository root:

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -m "not e2e" -v
.venv\Scripts\python -m playwright install chromium
.venv\Scripts\python -m pytest -m e2e -v
.venv\Scripts\python -m ruff check app scripts tests
node --check app/static/app.js
node --check app/static/ease.js
```

The browser test always starts its own server on a temporary loopback port with a temporary database and files, an empty AI key, and `APP_ENV=test`. It never reads a user-provided public test URL. It uploads generated silent audio, uses real FFmpeg, adds a manually authored Odia transcript and manuscript, refreshes back to the library, and downloads EPUB/DOCX through the UI. ZIP integrity is checked on the actual downloaded bytes. This demonstrates the manual local workflow, not speech accuracy, automatic book creation, registration, or a full production journey.

Set `E2E_BROWSER` to chromium/firefox/webkit after installing the corresponding Playwright browser. `E2E_MOBILE=1` uses a phone-sized viewport; it is viewport coverage, not a physical device certification. The CI matrix runs all three engines plus narrow Chromium and WebKit. The browser harness records traces and screenshots under ignored `test-results/` and treats JavaScript page errors as failures.

## Provider mock contracts

Tests use generated files and patched HTTP responses, never customer recordings or live credentials. Scenarios include HTTP 429 followed by success, permanent HTTP 403 without retries, invalid chat JSON, and citations to a source not in the request. These are test-only scenarios implemented through monkeypatch; there is no public mock route and no production mock toggle. Each test controls its response sequence and asserts the observable output or failure.

## Coverage limits and release acceptance

The following remain unvalidated and must not be counted as passed: login/registration and account deletion (not implemented), cross-user ownership/RLS (not integrated), long real recordings, upload resumption/storage parts, durable worker recovery, native Odia semantic coverage, low-confidence detection, PDF file download (browser print only), EPUBCheck, physical Android/iPhone trials, production cold starts, live-provider quota exhaustion, hosted backup/restore, and deployment rollback.

Use `docs/feasibility-scorecard.md` for corpus design. Before live evaluations, establish recording consent, human reference transcripts and inventories, a hard provider budget, model versions, and a native Odia reviewer. Tests must fail when required fixtures or acceptance evidence are absent; they must not replace missing content with plausible generated material.
