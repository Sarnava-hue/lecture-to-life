"""Back up a quiescent local stack or restore into a new database and uploads directory."""
import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path


def command(*args: str) -> str:
    return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE).stdout.strip()


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root: Path) -> dict[str, str]:
    entries = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("Use a directory without symbolic links.")
        if path.is_file() and path != root / "manifest.json":
            entries[str(path.relative_to(root).as_posix())] = digest(path)
    return entries


def counts(database: str) -> str:
    return command("psql", "-XAt", "-v", "ON_ERROR_STOP=1", "-d", database, "-c",
                   "SELECT (SELECT count(*) FROM documents), (SELECT count(*) FROM study_notes), "
                   "(SELECT count(*) FROM flashcards), (SELECT count(*) FROM quiz_attempts)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("database", help="Simple database name. Use PGHOST, PGPORT, PGUSER and pgpass.")
    parser.add_argument("uploads", type=Path)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    if not args.database.isidentifier():
        parser.error("Specify a simple database name.")
    snapshot, uploads = args.snapshot.resolve(), args.uploads.resolve()
    if snapshot.is_relative_to(uploads) or uploads.is_relative_to(snapshot):
        parser.error("Use disjoint directories.")
    archive = snapshot / "database.dump"
    manifest = snapshot / "manifest.json"
    if args.action == "backup":
        if not uploads.is_dir():
            parser.error("Originals directory does not exist.")
        snapshot.mkdir(mode=0o700, parents=True, exist_ok=False)
        command("pg_dump", "--format=custom", "--file", str(archive), args.database)
        shutil.copytree(uploads, snapshot / "uploads", symlinks=True)
        manifest.write_text(json.dumps({"files": inventory(snapshot), "counts": counts(args.database)}))
    else:
        expected = json.loads(manifest.read_text())
        if uploads.exists() or inventory(snapshot) != expected["files"]:
            parser.error("Target uploads already exist or snapshot checksums failed.")
        command("createdb", args.database)
        command("pg_restore", "--single-transaction", "--no-owner", "--no-acl",
                "--dbname", args.database, str(archive))
        shutil.copytree(snapshot / "uploads", uploads)
        if counts(args.database) != expected["counts"] or inventory(uploads) != inventory(snapshot / "uploads"):
            raise RuntimeError("Restored inventory differs from snapshot.")
    print(args.action, "completed. Documents | notes | cards | attempts", counts(args.database))


if __name__ == "__main__":
    main()
