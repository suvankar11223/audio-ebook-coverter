# Backup and recovery runbook

These scripts support the current **local SQLite** application. They are not Supabase backups or online distributed snapshots.

1. Stop the studio and all workers. The backup also refuses any project still marked processing. Keep the original `data/` until restoration is confirmed.
2. Run `python scripts/backup.py --server-stopped --data-dir data --output backups/studio.zip`. Output must be a new file outside the data directory. A consistent SQLite copy and media files are stored with SHA-256 checksums. Archives contain private audio and text; protect them like the original data and do not upload them to CI artifacts.
3. Run `python scripts/restore.py backups/studio.zip --destination restored-data`. The destination must not exist. The script validates manifest membership, duplicate/path traversal entries, checksums, and SQLite integrity. It rebases original, normalized, and chunk paths to the new directory.
4. Inspect restored project references and files. Start a separate local process with `DATA_DIR=./restored-data` and an empty `DATABASE_URL` on a different port. Verify playback, transcript, paragraph history, and EPUB/DOCX downloads before replacing any working directory.
5. Resume interrupted jobs only after checking their stage and cached chunks. Current recovery preserves checkpoints but requires a manual retry; it is not an automatic durable queue.

The automated roundtrip test uses synthetic data and an isolated target. Recovery from account loss, remote database pause, object storage failures, worker crashes during cloud writes, and older schema versions still needs separate implementation and acceptance testing.
