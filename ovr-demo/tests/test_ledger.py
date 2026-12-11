import sqlite3,ledger,pytest

def test_immutable():
    db=sqlite3.connect(":memory:");db.executescript(ledger.DDL)
    ledger.append(db,"actor","risk","read","ovr");ledger.append(db,"actor","risk","export")
    assert len(ledger.verify(db))==64
    with pytest.raises(sqlite3.IntegrityError):db.execute("delete from security_events")
    db.execute("drop trigger events_no_edit");db.execute("update security_events set role='other'")
    with pytest.raises(ValueError):ledger.verify(db)
