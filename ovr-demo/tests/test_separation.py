import app,pytest
from types import SimpleNamespace

def test_admin_scope(tmp_path,monkeypatch):
    monkeypatch.setattr(app,"DB",tmp_path/"db");app.init()
    with app.connect() as db:
        for path in ("report","action","reporter-details","owner-flags","create"):
            handler=SimpleNamespace(path="/api/"+path,command="POST")
            with pytest.raises(PermissionError):app.Handler.handle_api(handler,db,{},app.ADMIN_ACCOUNT)
    assert app.access({}, {},app.ADMIN_ACCOUNT,None,"admin",None) is None
    assert app.actions_for({},{},"admin",{})==[]
    with pytest.raises(PermissionError):app.view({},{},"admin",{})
