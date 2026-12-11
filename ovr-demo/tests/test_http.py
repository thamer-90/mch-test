import base64,json,threading,urllib.request,urllib.error
import app,pytest,service

@pytest.fixture
def portal(tmp_path,monkeypatch):
    monkeypatch.setattr(app,"DB",tmp_path/"db");app.init()
    with service.Server(("127.0.0.1",0),app.Handler) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:yield "http://127.0.0.1:"+str(server.server_port)
        finally:server.shutdown();thread.join()

def test_cache(portal):
    with urllib.request.urlopen(portal+"/ui.js") as r: etag=r.headers["ETag"]
    with pytest.raises(urllib.error.HTTPError) as err:urllib.request.urlopen(urllib.request.Request(portal+"/ui.js",headers={"If-None-Match":etag}))
    assert err.value.code==304
    for name in ("ovr.sqlite3","backup.sqlite3"):
        with pytest.raises(urllib.error.HTTPError):urllib.request.urlopen(portal+"/"+name)

def test_headers(portal):
    with urllib.request.urlopen(portal+"/healthz") as r:
        assert r.headers["Cross-Origin-Opener-Policy"]=="same-origin" and json.load(r)=={"status":"ok"}
    with urllib.request.urlopen(portal+"/favicon.ico") as r:assert r.status==204
