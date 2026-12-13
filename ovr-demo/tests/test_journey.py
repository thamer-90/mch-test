import json,secrets,urllib.request as u,urllib.error,http.cookiejar
import app,ledger
from test_http import portal

def test_hospital_workflow(portal,monkeypatch):
    def client():return u.build_opener(u.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def api(c,path,data=None,status=200):
        req=u.Request(portal+"/api/"+path,data=json.dumps(data).encode() if data is not None else None,headers={"Content-Type":"application/json"})
        try:response=c.open(req)
        except urllib.error.HTTPError as exc:response=exc
        with response:
            result=json.load(response)
            assert response.status==status,(path,response.status,result)
            return result
    password=secrets.token_hex(12)
    monkeypatch.setenv("OVR_ADMIN_HASH",app.stored_password(password))
    def login(c,username,pw):
        assert set(api(c,"login",dict(username=username,password=pw)))=={"account"}
    admin=client();login(admin,app.ADMIN_USERNAME,password)
    new=secrets.token_hex(4)
    api(admin,"admin/password",dict(current=password,password=new))
    api(admin,"login",dict(username=app.ADMIN_USERNAME,password=new))
    deps=api(admin,"schema")["departments"]
    actors={}
    for name,role,dept in (("head","manager",deps[0]),("other","manager",deps[1]),("risk","risk",None)):
        api(admin,"admin/accounts",dict(operation="create",username=name,role=role,status="active",department=dept,name=name,domain="moh.gov.sa",password=password))
        c=actors[name]=client();login(c,name,password)
    emp=actors["emp"]=client();auth=dict(username="employee",password=password)
    signup=dict(**auth,name="Employee",department=deps[0],domain="hhc.med.sa")
    assert api(emp,"register",signup)==api(emp,"register",signup)
    with app.connect() as db:
        for table in ("factors","email_checks","verification_mail"):
            db.execute("CREATE TABLE "+table+"(account TEXT)")
            db.execute("INSERT INTO "+table+" VALUES (?)", ("employee",))
    app.init()
    app.init()
    with app.connect() as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name IN ('factors','email_checks','verification_mail')").fetchall()
    login(admin,app.ADMIN_USERNAME,new)
    for reviewer in (admin, actors["head"]):
        assert [a["username"] for a in api(reviewer,"state")["pending_accounts"]]==["employee"]
    for viewer in (actors["other"],actors["risk"]):
        assert api(viewer,"state")["pending_accounts"]==[]
    assert api(emp,"login",auth,400)["error"]=="account_pending"
    api(actors["other"],"department/approve",dict(username="employee"),403)
    api(actors["head"],"department/approve",dict(username="employee"));api(emp,"login",auth)
    assert api(admin,"state")["pending_accounts"]==[]
    dt=app.now().strftime("%Y-%m-%dT%H:%M")
    body={"1":dict(date=dt,discovery=dt,location="A",reporting=deps[0],responding=deps[1]),"3":{"type":2},"4":{"description":"private narrative"},"5":dict(anonymous=False,name="Test",mobile="0532146780",email="test@hhc.med.sa")}
    rid=api(emp,"create",body)["id"]
    for path in ("report","action","reporter-details"):api(admin,path,dict(id=rid),403)
    assert set(api(admin,"state")["reports"][0])=={"id","stage","created","closed_at"}
    assert "private narrative" not in json.dumps(api(actors["risk"],"state"))
    for name,action in (("risk","route"),("head","assess"),("risk","review"),("other","respond"),("emp","reporter-feedback"),("head","manager-feedback"),("risk","close")):
        c=actors[name];report=api(c,"report",dict(id=rid))
        assert action in report["actions"]
        data=dict(action=action,id=rid)
        for n in app.CURRENT_ACTIONS[action][2]:
            data[str(n)]={f["key"]:{"select":0,"multi":[0],"date":dt[:10],"digits":"123"}.get(f["kind"],"feedback") for f in app.SECTIONS[n]["fields"] if f["required"]}
        if action=="review":data["11"]["reply"]="For the reporter"
        if action=="assess":data["7"]["harm"]=1
        if action=="reporter-feedback":data["14"]["satisfied"]=1
        if action=="close":
            api(c,"action",data,400);data["11"]["notes"]="review complete"
        api(c,"action",data)
    assert api(actors["risk"],"report",dict(id=rid))["sections"]["11"]["notes"]=="review complete"
    assert api(emp,"report",dict(id=rid))["sections"]["11"]["reply"]=="For the reporter"
    body["5"]["anonymous"]=True
    guest=client();ref=api(guest,"create",body)
    assert api(guest,"report",ref)["sections"]=={}
    for target in (ref["id"],"OVR-missing"):
        assert api(guest,"report",dict(id=target,token="wrong"),404)=={"error":"missing"}
    with app.connect() as db:
        assert len(ledger.verify(db))==64
