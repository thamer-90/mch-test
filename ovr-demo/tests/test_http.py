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

def test_database_errors_are_generic(portal,monkeypatch):
    def broken():raise app.sqlite3.OperationalError("internal test sentinel")
    monkeypatch.setattr(app,"connect",broken)
    with pytest.raises(urllib.error.HTTPError) as exc:urllib.request.urlopen(portal+"/api/schema")
    assert exc.value.code==503 and json.load(exc.value)=={"error":"unavailable"}
    def unexpected():raise RuntimeError("internal test sentinel")
    monkeypatch.setattr(app,"connect",unexpected)
    with pytest.raises(urllib.error.HTTPError) as exc:urllib.request.urlopen(portal+"/api/schema")
    assert exc.value.code==500 and json.load(exc.value)=={"error":"internal"}

def test_old_key_and_guest_quota(portal):
    import hashlib
    with app.connect() as db:
        db.execute("INSERT INTO reports VALUES(?,NULL,?,?,?,?)",("OVR-0001",hashlib.sha256(b"012345").hexdigest(),
            json.dumps({"1":{"reporting":0,"responding":1},"5":{"anonymous":True}}),"intake",json.dumps({"workflow":2,"create":app.now().isoformat()})))
    def post(path,data):
        req=urllib.request.Request(portal+"/api/"+path,data=json.dumps(data).encode(),headers={"Content-Type":"application/json"})
        try:r=urllib.request.urlopen(req)
        except urllib.error.HTTPError as err:r=err
        with r:return r.status,json.load(r)
    assert post("report",dict(id="OVR-0001",token="012345"))[0]==200
    for i in range(3):
        assert post("report",dict(id="OVR-0002",token="999999"))==post("report",dict(id="OVR-0001",token="999999"))==(404,{"error":"missing"})
    for endpoint,limit,data in (("register",12,{}),("create",20,{"5":{"anonymous":True}})):
        for i in range(limit): assert post(endpoint,data)[0]==400
        assert post(endpoint,data)[0]==429

def test_idle_and_absolute_expiry(portal):
    import secrets,time
    def state(age,hours):
        token=secrets.token_hex(32)
        with app.connect() as db:
            db.execute("INSERT INTO sessions VALUES(?,?,?,?)",(app.digest(token),app.ADMIN_ACCOUNT,(app.now()+app.timedelta(hours=hours)).isoformat(),time.time()-age))
        with urllib.request.urlopen(urllib.request.Request(portal+"/api/state",headers={"Cookie":"ovr3="+token})) as r:return json.load(r)["account"]
    assert state(0,1)==app.ADMIN_ACCOUNT
    assert state(1860,1) is None and state(0,-1) is None

def test_public_about_contact(portal,monkeypatch):
    for value,expected in [("",None),("wrong",None),("quality@moh.gov.sa","quality@moh.gov.sa")]:
        monkeypatch.setenv("OVR_QUALITY_CONTACT_EMAIL",value)
        with urllib.request.urlopen(portal+"/api/schema") as response:
            assert json.load(response)["contact_email"]==expected
