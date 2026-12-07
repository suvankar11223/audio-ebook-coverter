"""Offline local SQLite + media backup with per-file checksums. Never prints content."""
import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
from contextlib import closing
from zipfile import ZipFile, ZIP_DEFLATED


def create_backup(data_dir: Path, destination: Path):
    data_dir=data_dir.resolve();destination=destination.resolve()
    if destination.exists() or data_dir in destination.parents:
        raise ValueError("Backup must be a new file outside the data directory")
    database=data_dir/"katharupustaka.db"
    if not database.is_file():raise ValueError("Expected local SQLite database was not found")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        snapshot=Path(directory)/"database.db"
        with closing(sqlite3.connect(str(database))) as source,closing(sqlite3.connect(str(snapshot))) as target:
            if source.execute("SELECT COUNT(*) FROM projects WHERE status='processing'").fetchone()[0]:
                raise ValueError("Processing is active; stop the server and workers first")
            source.backup(target)
        hashes={}
        try:
            with ZipFile(destination,"x",ZIP_DEFLATED) as archive:
                paths=[(snapshot,"katharupustaka.db")]+[(path,path.relative_to(data_dir).as_posix()) for path in data_dir.rglob("*") if path.is_file() and path!=database and path.suffix not in {".db",".log"} and not path.name.endswith(("-wal","-shm")) and "logs" not in path.relative_to(data_dir).parts]
                for path,name in paths:
                    if path.is_symlink():raise ValueError("Backup refuses symlinks")
                    content=path.read_bytes();hashes[name]=hashlib.sha256(content).hexdigest();archive.writestr(name,content)
                archive.writestr("manifest.json",json.dumps({"format":1,"files":hashes,"source_root":str(data_dir),"source_cwd":str(Path.cwd())}))
        except Exception:
            destination.unlink(missing_ok=True);raise
    return hashes


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir",type=Path,default=Path("data"));parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--server-stopped",action="store_true",required=True,help="Confirm the local server and all workers have been stopped")
    args=parser.parse_args();print(f"Backed up {len(create_backup(args.data_dir,args.output))} files. Keep the archive private.")
