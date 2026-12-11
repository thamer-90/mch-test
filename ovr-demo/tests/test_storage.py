import sqlite3,secrets,storage,pytest
from contextlib import closing

def test_migrate_backup_restore_rotate(tmp_path,monkeypatch):
    plain,live,backup,restored=[tmp_path/x for x in ("plain","live","backup","restored")]
    with sqlite3.connect(plain) as db:
        db.execute("create table reports(id primary key, token)");db.execute("insert into reports values('old','digest')")
    storage.snapshot("migrate",plain,live);storage.snapshot("backup",live,backup);storage.snapshot("restore",backup,restored)
    with closing(storage.connect(restored)) as db:assert db.execute("select token from reports").fetchone()[0]=="digest"
    with pytest.raises(FileExistsError):storage.snapshot("restore",backup,restored)
    monkeypatch.setenv("OVR_DB_KEY",secrets.token_hex(32))
    with pytest.raises(storage.sqlite3.DatabaseError):storage.connect(restored)
    assert not live.read_bytes().startswith(b"SQLite")
