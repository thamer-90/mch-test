"""Append-only security journal. Export checkpoints to independent protected storage."""
import hashlib
import json
import os
from datetime import datetime,timezone,timedelta

DDL="""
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
    index,prev=(last[0]+1,last[1]) if last else (1,"0"*64)
    fields=(index,datetime.now(timezone.utc).isoformat(),actor or "guest",role or "guest",event,target or "",prev)
    db.execute("INSERT INTO security_events VALUES(?,?,?,?,?,?,?,?)",(*fields,checksum(fields)))


def verify(db):
    previous="0"*64
    for index,row in enumerate(db.execute("SELECT * FROM security_events ORDER BY id"),1):
        if row[0]!=index or row[-2]!=previous or row[-1]!=checksum(row[:-1]):
            raise ValueError("Security journal integrity failure")
        previous=row[-1]
    return previous


def export(db):
    cutoff=datetime.now(timezone.utc)-timedelta(days=int(os.getenv("OVR_AUDIT_RETENTION_DAYS","365")))
    return [dict(r) for r in db.execute("SELECT * FROM security_events WHERE at>=? ORDER BY id",(cutoff.isoformat(),))]


if __name__=="__main__":
    import app,argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["verify","export"])
    args=parser.parse_args()
    with app.connect() as db:
        head=verify(db)
        print(head if args.action=="verify" else json.dumps(export(db)))
