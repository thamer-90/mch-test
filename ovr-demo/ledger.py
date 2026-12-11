"""Append-only security journal. Export checkpoints to independent protected storage."""
import hashlib
import json
import os
from datetime import datetime,timezone,timedelta

DDL="""
CREATE TABLE IF NOT EXISTS audit_anchor(id INTEGER PRIMARY KEY CHECK(id=1), through INTEGER NOT NULL, hash TEXT NOT NULL);
INSERT OR IGNORE INTO audit_anchor VALUES(1,0,'0000000000000000000000000000000000000000000000000000000000000000');
CREATE TABLE IF NOT EXISTS security_events(
 id INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL, role TEXT NOT NULL,
 event TEXT NOT NULL, target TEXT NOT NULL, previous TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS events_no_edit BEFORE UPDATE ON security_events
 BEGIN SELECT RAISE(ABORT,'immutable'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON security_events
 BEGIN SELECT RAISE(ABORT,'immutable'); END;
"""


def checksum(values):
    return hashlib.sha256(json.dumps(list(values),ensure_ascii=True,separators=(",",":")).encode()).hexdigest()


def append(db,actor,role,event,target=""):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    last=db.execute("SELECT id,hash FROM security_events ORDER BY id DESC LIMIT 1").fetchone()
    last=last or db.execute("SELECT through,hash FROM audit_anchor").fetchone()
    index,prev=last[0]+1,last[1]
    fields=(index,datetime.now(timezone.utc).isoformat(),actor or "guest",role or "guest",event,target or "",prev)
    db.execute("INSERT INTO security_events VALUES(?,?,?,?,?,?,?,?)",(*fields,checksum(fields)))


def verify(db):
    through,previous=db.execute("SELECT through,hash FROM audit_anchor").fetchone()
    for index,row in enumerate(db.execute("SELECT * FROM security_events ORDER BY id"),through+1):
        if row[0]!=index or row[-2]!=previous or row[-1]!=checksum(row[:-1]):
            raise ValueError("Security journal integrity failure")
        previous=row[-1]
    return previous


def export(db):
    cutoff=datetime.now(timezone.utc)-timedelta(days=int(os.getenv("OVR_AUDIT_RETENTION_DAYS","365")))
    return [dict(r) for r in db.execute("SELECT * FROM security_events WHERE at>=? ORDER BY id",(cutoff.isoformat(),))]


def archive(db,destination):
    """Copy expired rows, verify the separate encrypted archive, then advance the anchor."""
    import storage
    from contextlib import closing
    from pathlib import Path
    path=Path(destination)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    os.close(fd)
    db.execute("BEGIN IMMEDIATE")
    verify(db)
    days=int(os.getenv("OVR_AUDIT_RETENTION_DAYS","365"))
    if days<1: raise ValueError("Retention must be positive")
    cutoff=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
    records=db.execute("SELECT * FROM security_events WHERE at<? ORDER BY id",(cutoff,)).fetchall()
    try:
        with closing(storage.connect(path,"OVR_BACKUP_KEY")) as segment, segment:
            segment.executescript(DDL)
            anchor=db.execute("SELECT through,hash FROM audit_anchor").fetchone()
            segment.execute("UPDATE audit_anchor SET through=?,hash=? WHERE id=1",tuple(anchor))
            segment.executemany("INSERT INTO security_events VALUES(?,?,?,?,?,?,?,?)",map(tuple,records))
            verify(segment)
        if records:
            index,head=records[-1][0],records[-1][-1]
            db.execute("DROP TRIGGER events_no_delete")
            db.execute("DELETE FROM security_events WHERE id<=?",(index,))
            db.execute("CREATE TRIGGER events_no_delete BEFORE DELETE ON security_events BEGIN SELECT RAISE(ABORT,'immutable'); END")
            db.execute("UPDATE audit_anchor SET through=?,hash=? WHERE id=1",(index,head))
            append(db,"operator","security","audit.archived",str(index))
            verify(db)
        db.commit()
    except BaseException:
        db.rollback()
        raise

if __name__=="__main__":
    import app,argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["verify","export","archive"])
    parser.add_argument("--destination")
    args=parser.parse_args()
    with app.connect() as db:
        if args.action=="archive":
            if not args.destination: parser.error("--destination is required")
            archive(db,args.destination)
            raise SystemExit(0)
        head=verify(db)
        print(head if args.action=="verify" else json.dumps(export(db)))
