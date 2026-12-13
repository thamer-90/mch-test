import secrets,identity,pytest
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
