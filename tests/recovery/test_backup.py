import sqlite3

import pytest

from scripts.backup import create_backup
from scripts.restore import restore_backup


def test_backup_restore_roundtrip_and_no_overwrite(tmp_path):
    data=tmp_path/"data";data.mkdir()
    with sqlite3.connect(str(data/"katharupustaka.db")) as database:
        database.execute("CREATE TABLE projects(id TEXT, status TEXT, original_path TEXT, normalized_path TEXT, chunks TEXT)")
        database.execute("INSERT INTO projects VALUES('book','transcript_review',?,NULL,'[]')",(str(data/"recordings"/"original.wav"),))
    (data/"recordings").mkdir();(data/"recordings"/"original.wav").write_bytes(b"original-audio")
    backup=tmp_path/"backup.zip";create_backup(data,backup)
    destination=tmp_path/"isolated-restore";assert restore_backup(backup,destination)==2
    assert (destination/"recordings"/"original.wav").read_bytes()==b"original-audio"
    with sqlite3.connect(str(destination/"katharupustaka.db")) as database:
        assert database.execute("SELECT original_path FROM projects").fetchone()[0] == str(destination.resolve()/"recordings"/"original.wav")
    with pytest.raises(ValueError):restore_backup(backup,destination)


def test_backup_refuses_processing_projects(tmp_path):
    data=tmp_path/"data";data.mkdir()
    with sqlite3.connect(str(data/"katharupustaka.db")) as database:
        database.execute("CREATE TABLE projects(status TEXT)");database.execute("INSERT INTO projects VALUES('processing')")
    with pytest.raises(ValueError):create_backup(data,tmp_path/"backup.zip")
