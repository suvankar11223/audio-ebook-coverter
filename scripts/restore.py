"""Validate backup into a new isolated directory; never overwrite existing data."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import sqlite3
from contextlib import closing
from zipfile import ZipFile


def restore_backup(archive_path:Path,destination:Path):
    if destination.exists():raise ValueError("Restore target must not exist; use an isolated new directory")
    with ZipFile(archive_path) as archive:
        names=archive.namelist()
        if len(set(names))!=len(names):raise ValueError("Duplicate archive paths")
        manifest=json.loads(archive.read("manifest.json"))
        if manifest.get("format")!=1 or set(names)!=(set(manifest["files"])|{"manifest.json"}):raise ValueError("Invalid archive manifest")
        # Validate every path and hash before writing any output.
        for name,digest in manifest["files"].items():
            path=PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or "\\" in name or ":" in name:raise ValueError("Unsafe archive path")
            if hashlib.sha256(archive.read(name)).hexdigest()!=digest:raise ValueError("Backup checksum failed")
        destination.mkdir(parents=True)
        for name in manifest["files"]:
            output=destination/name;output.parent.mkdir(parents=True,exist_ok=True);output.write_bytes(archive.read(name))
    with closing(sqlite3.connect(str(destination/"katharupustaka.db"))) as database:
        if database.execute("PRAGMA integrity_check").fetchone()[0]!="ok":raise ValueError("Restored SQLite integrity check failed")
        columns={row[1] for row in database.execute("PRAGMA table_info(projects)")}
        if {"id","original_path","normalized_path","chunks"}.issubset(columns):
            def rebase(value):
                if not value:return value
                old=Path(value)
                if not old.is_absolute():old=Path(manifest["source_cwd"])/old
                relative=old.resolve().relative_to(Path(manifest["source_root"]).resolve())
                return str(destination.resolve()/relative)
            for project_id,original,normalized,chunks in database.execute("SELECT id,original_path,normalized_path,chunks FROM projects").fetchall():
                parsed=json.loads(chunks or "[]")
                for chunk in parsed:
                    if chunk.get("path"):chunk["path"]=rebase(chunk["path"])
                database.execute("UPDATE projects SET original_path=?,normalized_path=?,chunks=? WHERE id=?",(rebase(original),rebase(normalized),json.dumps(parsed),project_id))
            database.commit()
    return len(manifest["files"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("archive",type=Path);parser.add_argument("--destination",type=Path,required=True)
    args=parser.parse_args();print(f"Validated and restored {restore_backup(args.archive,args.destination)} files. Do not launch until stored media paths have been reviewed.")
