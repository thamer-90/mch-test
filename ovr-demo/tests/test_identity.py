import sqlite3,secrets,identity,pytest,pyotp
def test_email_and_factor():
    db=sqlite3.connect(":memory:");db.executescript(identity.DDL)
    identity.issue_email(db,"one","user@example.invalid")
    code=db.execute("select code from verification_mail").fetchone()[0]
    assert not identity.verify_email(db,"one","x") and identity.verify_email(db,"one",code)
    assert not identity.verify_email(db,"one",code)
    setup=identity.factor(db,"a","manager","")["setup_key"]
    otp=pyotp.TOTP(setup).now()
    recovery=identity.factor(db,"a","manager",otp)["recovery_codes"]
    with pytest.raises(ValueError):identity.factor(db,"a","manager",otp)
    assert identity.factor(db,"a","manager",recovery[0])=={}
    with pytest.raises(ValueError):identity.factor(db,"a","manager",recovery[0])
def test_password():
    assert identity.password_ok("eight ok","staff",None)
    for bad in ["short","12345678","employee","me@test.invalid"]:
        assert not identity.password_ok(bad,"employee","me@test.invalid")

def test_password_preparation_rejects_races():
    import app
    old=secrets.token_hex(6)
    digest=app.stored_password(old)
    change=app.PasswordChange(digest,old,secrets.token_hex(6))
    assert change.confirmed and change.check(digest)
    with pytest.raises(app.Invalid):change.check(app.stored_password(old))
    with pytest.raises(app.Invalid):app.PasswordChange(digest,old,old).check(digest)
