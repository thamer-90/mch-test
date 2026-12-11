"""Offline migration, key rotation and encrypted backup/restore via SQLCipher."""
import argparse
import os
import re
from pathlib import Path
from contextlib import closing
import sqlcipher3 as sqlite3


def key(name):
    value=os.environ.get(name,"")
    if not re.fullmatch("[0-9a-fA-F]{64}",value):
        raise RuntimeError("A 256-bit key is required in "+name)
    return "x'"+value+"'"


def connect(path,variable="OVR_DB_KEY"):
    db=sqlite3.connect(path,timeout=5)
    try:
        db.execute('PRAGMA key = "'+key(variable)+'"')
        db.execute("SELECT count(*) FROM sqlite_master").fetchone()
        return db
    except Exception:
        db.close()
        raise


def snapshot(action,source,destination):
    source,destination=Path(source),Path(destination)
    if not source.is_file():
        raise FileNotFoundError(source)
    fd=os.open(destination,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    source_key={"restore":"OVR_BACKUP_KEY","rotate":"OVR_OLD_DB_KEY"}.get(action,"OVR_DB_KEY")
    target_key="OVR_BACKUP_KEY" if action=="backup" else "OVR_DB_KEY"
    try:
        with closing(sqlite3.connect(source) if action=="migrate" else connect(source,source_key)) as db:
            db.execute("ATTACH DATABASE ? AS destination KEY ?",(str(destination),key(target_key)))
            db.execute("SELECT sqlcipher_export('destination')").fetchone()
            db.execute("DETACH DATABASE destination")
        with closing(connect(destination,target_key)) as db:
            if db.execute("PRAGMA cipher_integrity_check").fetchall() or db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
                raise RuntimeError("Snapshot integrity check failed")
    except BaseException:
        destination.unlink(missing_ok=True)
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["migrate","backup","restore","rotate"])
    parser.add_argument("source");parser.add_argument("destination")
    args=parser.parse_args()
    snapshot(args.action,args.source,args.destination)
