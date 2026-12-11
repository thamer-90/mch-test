import app,service,io,pytest
from types import SimpleNamespace

def test_sqlite(tmp_path,monkeypatch):
    monkeypatch.setattr(app,"DB",tmp_path/"db");app.init()
    with app.connect() as db:
        assert db.execute("pragma journal_mode").fetchone()[0]=="wal"
        assert db.execute("pragma busy_timeout").fetchone()[0]==5000

def test_body():
    handler=SimpleNamespace(connection=SimpleNamespace(settimeout=lambda t:None),rfile=io.BytesIO(b"ok"))
    assert service.read_body(handler,2)==b"ok"
    with pytest.raises(ValueError):service.read_body(handler,1)
