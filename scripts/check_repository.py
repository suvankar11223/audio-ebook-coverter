"""Prevent accidental publication of runtime data and recognizable credentials."""
from pathlib import Path
import re
import subprocess


def main():
    tracked=subprocess.check_output(["git","ls-files","-z"]).decode().split("\0")
    problems=[]
    patterns=[re.compile(r"gh[opusr]_[A-Za-z0-9]{20,}"),re.compile(r"sk-(?:proj-)?[A-Za-z0-9_-]{24,}"),re.compile(r"sb_secret_[A-Za-z0-9_-]{20,}"),re.compile(r"postgres(?:ql)?(?:\+psycopg)?://[^\s:]+:[^\s@]+@"),re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")]
    for name in filter(None,tracked):
        path=Path(name)
        if path.parts[0] in {"data","backups","test-results",".venv"} or (path.name.startswith(".env") and path.name!=".env.example") or path.suffix in {".db",".sqlite",".sqlite3"}:
            problems.append(f"Private/runtime file is tracked: {name}")
        content=path.read_text(encoding="utf-8",errors="replace")
        if any(pattern.search(content) for pattern in patterns):problems.append(f"Possible credential in {name}; inspect locally")
    if problems:raise SystemExit("\n".join(problems))
    print("Tracked-file and recognizable-credential checks passed (not a complete secret audit).")


if __name__=="__main__":main()
