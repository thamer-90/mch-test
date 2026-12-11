"""Operator utilities are exercised only against temporary, encrypted fixtures."""
import hashlib,runpy,sys,time,secrets
from contextlib import closing
import app,identity,storage,pytest

def test_tracking_migration_and_guarded_wipe(tmp_path,monkeypatch):
    monkeypatch.setattr(app,"DB",tmp_path/"db");app.init()
    with app.connect() as db:
        db.execute("INSERT INTO reports VALUES('example',NULL,?,'{}','closed','{}')",(hashlib.sha256(b"012345").hexdigest(),))
    runpy.run_module("migrate_tracking",run_name="__main__")
    runpy.run_module("migrate_tracking",run_name="__main__")
    monkeypatch.setattr(sys,"argv",["clear_trial"])
    with pytest.raises(SystemExit):runpy.run_module("clear_trial",run_name="__main__")
    with app.connect() as db:
        token=db.execute("SELECT token FROM reports").fetchone()[0]
        assert token.startswith("v2:") and app.matches_tracking_key(token,"012345")
    monkeypatch.setattr(sys,"argv",["clear_trial","--confirm-wipe"])
    runpy.run_module("clear_trial",run_name="__main__")
    with app.connect() as db:assert db.execute("SELECT count(*) FROM reports").fetchone()[0]==0

def test_rotation(tmp_path,monkeypatch):
    monkeypatch.setattr(app,"DB",tmp_path/"v1");app.init()
    import os
    monkeypatch.setenv("OVR_OLD_DB_KEY",os.environ["OVR_DB_KEY"])
    monkeypatch.setenv("OVR_DB_KEY",secrets.token_hex(32))
    storage.snapshot("rotate",app.DB,tmp_path/"v2")
    with closing(storage.connect(tmp_path/"v2")) as db:
        assert db.execute("select count(*) from departments").fetchone()[0]>0
    with pytest.raises(storage.sqlite3.DatabaseError):storage.connect(app.DB)

def test_mail_retry_and_code_delivery(tmp_path,monkeypatch):
    monkeypatch.setattr(app,"DB",tmp_path/"db");app.init()
    with app.connect() as db:identity.issue_email(db,"a","a@example.invalid")
    def unreachable(*args):raise OSError("temporary test failure")
    monkeypatch.setattr(app,"deliver_mail",unreachable)
    with pytest.raises(OSError):app.process_mail()
    received=[]
    monkeypatch.setattr(app,"deliver_mail",lambda recipient,code:received.append((recipient,code)))
    with app.connect() as db:db.execute("UPDATE verification_mail SET due=0")
    assert app.process_mail()
    with app.connect() as db:
        assert received[0][0]=="a@example.invalid" and identity.verify_email(db,"a",received[0][1])
        assert not db.execute("select * from verification_mail").fetchall()

def test_no_plaintext_key_fallback(tmp_path,monkeypatch):
    monkeypatch.delenv("OVR_DB_KEY")
    with pytest.raises(RuntimeError):storage.connect(tmp_path/"db")
