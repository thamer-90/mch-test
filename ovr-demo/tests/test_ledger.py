import sqlite3,ledger,pytest

def test_immutable():
    db=sqlite3.connect(":memory:");db.executescript(ledger.DDL)
    ledger.append(db,"actor","risk","read","ovr");ledger.append(db,"actor","risk","export")
    assert len(ledger.verify(db))==64
    with pytest.raises(sqlite3.IntegrityError):db.execute("delete from security_events")
    db.execute("drop trigger events_no_edit");db.execute("update security_events set role='other'")
    with pytest.raises(ValueError):ledger.verify(db)

def test_archive(tmp_path,monkeypatch):
    import app,storage
    from datetime import datetime,timezone
    from contextlib import closing
    monkeypatch.setattr(app,"DB",tmp_path/"db");app.init()
    class Earlier(datetime):
        @classmethod
        def now(cls,tz):return datetime(2000,1,1,tzinfo=timezone.utc)
    with app.connect() as db:
        with monkeypatch.context() as m:
            m.setattr(ledger,"datetime",Earlier);ledger.append(db,"a","risk","read");db.commit()
        ledger.archive(db,tmp_path/"archive")
        assert db.execute("SELECT event FROM security_events").fetchone()[0]=="audit.archived"
        ledger.verify(db)
        with closing(storage.connect(tmp_path/"archive","OVR_BACKUP_KEY")) as exported:
            assert exported.execute("select count(*) from security_events").fetchone()[0]==1
            ledger.verify(exported)
