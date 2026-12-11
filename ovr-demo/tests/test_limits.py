import hashlib,sqlite3
from types import SimpleNamespace
import pytest,limits

def test_ip_and_work(monkeypatch):
    h=SimpleNamespace(client_address=("127.0.0.1",0),headers={"X-Forwarded-For":"10.1.2.3"})
    assert limits.client_ip(h)=="127.0.0.1"
    monkeypatch.setenv("OVR_TRUSTED_PROXY","1")
    assert limits.client_ip(h)=="10.1.2.3"
    monkeypatch.setenv("OVR_POW_SECRET","ephemeral-test")
    monkeypatch.setenv("OVR_POW_DIFFICULTY","1")
    db=sqlite3.connect(":memory:");db.execute("create table rate_limits(scope primary key,uses,expires)")
    token=limits.challenge("ip","register")["challenge"]
    n=next(i for i in range(10000) if hashlib.sha256(f"{token}:{i}".encode()).hexdigest().startswith("0"))
    proof=dict(challenge=token,nonce=n)
    with pytest.raises(limits.Throttled):limits.verify_work(db,"other","register",proof)
    limits.verify_work(db,"ip","register",proof)
    with pytest.raises(limits.Throttled):limits.verify_work(db,"ip","register",proof)

def test_account_scope_and_dummy_hash(monkeypatch,tmp_path):
    import app,secrets
    monkeypatch.setattr(app,"DB",tmp_path/"db");app.init()
    with app.connect() as db:
        with pytest.raises(app.Invalid):app.require_login_password(db,"account|first","bad",app.DUMMY_HASH)
        with pytest.raises(app.LoginThrottled):app.require_login_password(db,"account|first","bad",app.DUMMY_HASH)
        pw=secrets.token_hex(8)
        app.require_login_password(db,"account|other",pw,app.stored_password(pw))
