import sqlite3
import hashlib
import re
import pytest
import tracking as t


def test_keys():
    key=t.create_tracking_key()
    assert re.fullmatch(r"[A-Z2-9]{4}(?:-[A-Z2-9]{4}){3}",key)
    a,b=t.encode(key),t.encode(key)
    assert a!=b and t.matches_tracking_key(a,key.lower()) and not t.matches_tracking_key(a,"000000")
    old=hashlib.sha256(b"012345").hexdigest()
    for digest in [old,t.wrap_digest(old)]:
        assert t.matches_tracking_key(digest,"012345")


def test_attempts_are_scoped_and_uniform():
    db=sqlite3.connect(":memory:")
    db.execute("create table tracking_attempts(report_id text primary key, failures int,retry_after text)")
    key=t.create_tracking_key()
    row={"token":t.encode(key)}
    for target in (row,None):
        with pytest.raises(LookupError):t.check_attempt(db,"ovr","other","wrong",target,1)
    t.check_attempt(db,"ovr","owner",key,row,1)

def test_valid_long_key_from_shared_ip():
    db=sqlite3.connect(":memory:");db.execute("create table tracking_attempts(report_id primary key,failures,retry_after)")
    key=t.create_tracking_key();row={"token":t.encode(key)}
    with pytest.raises(LookupError):t.check_attempt(db,"r","shared","bad",row,1,False)
    t.check_attempt(db,"r","shared",key,row,1,True)
    legacy="opaque_history_key"
    old=hashlib.sha256(legacy.encode()).hexdigest()
    assert t.matches_tracking_key(t.wrap_digest(old),legacy)

def test_short_key_lock_is_strict_and_local():
    db=sqlite3.connect(":memory:");db.execute("create table tracking_attempts(report_id primary key,failures,retry_after)")
    row={"token":hashlib.sha256(b"012345").hexdigest()}
    for stamp in (1,4,10):
        with pytest.raises(LookupError):t.check_attempt(db,"r","ip","999999",row,stamp)
    assert t.throttled_short(db,"r","ip","012345",3000)
    t.check_attempt(db,"r","other","012345",row,3000)
