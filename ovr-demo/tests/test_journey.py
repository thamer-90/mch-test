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
        api(admin,"admin/accounts",dict(operation="create",username=name,role=role,status="active",department=dept,name=name,badge="23456",domain="moh.gov.sa",password=password))
        c=actors[name]=client();login(c,name,password)
    api(admin,"admin/accounts",dict(operation="create",username="riskteam",role="risk",status="active",department=None,name="Risk Team",domain="moh.gov.sa",password=password))
    monkeypatch.setenv("OVR_RISK_LEAD_USERNAMES","risk")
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
    for key,value in {"OVR_SMTP_HOST":"smtp.invalid","OVR_MAIL_FROM":"system@example.invalid","OVR_PORTAL_URL":"https://portal.example.invalid"}.items():
        monkeypatch.setenv(key,value)
    captured=[]
    monkeypatch.setattr(app,"deliver_mail",lambda address,report,body:captured.append((address,report,body)))
    rid=api(emp,"create",body)["id"]
    for path in ("action","reporter-details"):api(admin,path,dict(id=rid),403)
    assert api(admin,"report",dict(id=rid))["sections"]["4"]["description"]=="private narrative"
    assert api(admin,"report",dict(id=rid))["actions"]==[]
    assert api(admin,"state")["reports"][0]["reporting"]==deps[0]
    assert api(admin,"state")["stats"] and api(actors["risk"],"state")["stats"] is None
    assert api(admin,"export-event",{})["ok"]
    assert "private narrative" not in json.dumps(api(actors["risk"],"state"))
    for name,action in (("risk","route"),("head","assess"),("risk","review"),("other","respond"),("emp","reporter-feedback"),("head","manager-feedback"),("risk","close")):
        c=actors[name];report=api(c,"report",dict(id=rid))
        assert action in report["actions"]
        data=dict(action=action,id=rid)
        for n in app.CURRENT_ACTIONS[action][2]:
            data[str(n)]={f["key"]:{"select":0,"multi":[0],"date":dt[:10],"digits":"123"}.get(f["kind"],"feedback") for f in app.SECTIONS[n]["fields"] if f["required"]}
        if action=="review":
            data["11"].update(reply="For the reporter",received_24h=1,received_10d=0,sent_2d=1,closed=0,notes="early closure")

        if action=="assess":data["7"]["harm"]=1
        if action=="reporter-feedback":data["14"]["satisfied"]=1
        if action=="close":
            api(c,"action",data,400);data["11"]["notes"]="review complete"
        api(c,"action",data)
        if action=="review":
            unit=api(c,"report",dict(id=rid))["sections"]["11"]
            assert unit["received_24h"]==0 and unit["closed"]==1
            assert all(key not in unit for key in ("received_10d","sent_2d","notes"))
    signed=api(actors["risk"],"report",dict(id=rid))["sections"]["8"]
    assert signed["name"]==signed["signature"]=="head" and signed["badge"]=="23456" and signed["date"]==dt[:10]
    # Deliver only after closure to exercise delayed workers and distinct event snapshots.
    expected={"receipt":{"employee"}, "intake":{"risk","riskteam"}, "assessment":{"head"}, "review":{"risk"},
              "response":{"other"}, "feedback":{"employee","head"}, "ready":{"risk"}, "closed":{"employee","head","other","risk"}}
    with app.connect() as db:
        queued=db.execute("SELECT m.stage,d.username,m.event_time FROM mail_queue m JOIN staff_accounts d USING(account) ORDER BY m.rowid").fetchall()
        assert {(r["stage"],r["username"]) for r in queued}=={(event,user) for event,users in expected.items() for user in users}
        department=tuple(db.execute("SELECT ar,en FROM departments WHERE id=?",(deps[0],)).fetchone())
    while app.process_mail(): pass
    assert len(captured)==len(queued)==13
    for (email,report,message),job in zip(captured,queued):
        assert email.split("@")[0]==job["username"] and report==rid and rid in message
        stage={"receipt":"intake","ready":"feedback"}.get(job["stage"],job["stage"])
        assert all(label in message for label in app.notifications.STAGES[stage])
        assert all(label in message for label in department)
        assert {"closed":"Closed","receipt":"Open"}.get(job["stage"],"In Progress") in message
        assert app.timeline_date(job["event_time"]).strftime("%d-%m-%Y %I:%M %p") in message
        assert "private narrative" not in message and "0532146780" not in message
    assert api(actors["risk"],"report",dict(id=rid))["sections"]["11"]["notes"]=="review complete"
    assert api(emp,"report",dict(id=rid))["sections"]["11"]["reply"]=="For the reporter"
    quality=api(admin,"schema")["quality_department"]
    assert quality in deps
    for user,spelling,expected in (("riska","","Thamer Alfraidy"),("riskb","Thamer Al-Furaidi","Thamer Al-Furaidi")):
        applicant=client()
        form=dict(signup,username=user,name="ثامر الفريدي",english_name=spelling,role="risk",department=next(d for d in deps if d!=quality))
        assert api(applicant,"register",form)["pending"]
        request=next(a for a in api(admin,"state")["pending_accounts"] if a["username"]==user)
        assert request["department"]==quality and request["names"]==["ثامر الفريدي",expected]
        api(actors["head"],"department/approve",dict(username=user),403)
        api(admin,"department/approve",dict(username=user))
        login(applicant,user,password)
        profile=api(applicant,"state")["profile"]
        assert profile["department"]==quality and profile["names"]==request["names"]
    body["5"]["anonymous"]=True
    guest=client();ref=api(guest,"create",body)
    with app.connect() as db:
        assert [r[0] for r in db.execute("SELECT stage FROM mail_queue WHERE report=?",(ref["id"],))]==["intake"]*4
    assert api(admin,"report",{"id":ref["id"]})["sections"]["5"]=={"anonymous":True}
    api(admin,"reporter-details",{"id":ref["id"]},403)
    assert api(guest,"report",ref)["sections"]=={}
    for target in (ref["id"],"OVR-missing"):
        assert api(guest,"report",dict(id=target,token="wrong"),404)=={"error":"missing"}
    risk=actors["risk"]
    anon=api(emp,"create",body)["id"]
    assert anon in [r["id"] for r in api(emp,"state")["reports"]]
    api(risk,"action",{"id":anon,"action":"return","16":{"reason":"  "}},400)
    api(risk,"action",{"id":anon,"action":"return","16":{"reason":"Correct the location"}})
    returned=api(emp,"report",dict(id=anon))
    assert returned["sections"]["16"]["reason"]=="Correct the location" and returned["actions"]==["resubmit"]
    api(emp,"action",{"id":anon,"action":"resubmit","1":dict(body["1"],location="Updated ward")})
    assert api(risk,"report",dict(id=anon))["sections"]["1"]["location"]=="Updated ward"
    api(risk,"action",dict(id=anon,action="route"))
    assert "5" not in api(actors["head"],"report",dict(id=anon))["sections"]
    api(actors["head"],"reporter-details",dict(id=anon),403)
    assert api(risk,"reporter-details",dict(id=anon))["email"]==body["5"]["email"]
    api(risk,"action",dict(id=ref["id"],action="return",**{"16":{"reason":"Add a detail"}}))
    api(guest,"action",dict(**ref,action="resubmit",**{"4":{"description":"Corrected narrative"}}))
    api(risk,"action",dict(id=ref["id"],action="reject-report"),403)
    corrected=api(risk,"report",dict(id=ref["id"]))
    assert corrected["stage"]=="intake" and corrected["actions"]==["route","return"]
    # Upgrade a report rejected in the prior release and verify the tracking key still works.
    with app.connect() as db:
        db.execute("""UPDATE reports SET stage='rejected',sections=json_set(sections,'$."17".reason','Update location') WHERE id=?""",(ref["id"],))
    app.init()
    app.init()
    restored=api(guest,"report",ref)
    assert restored["actions"]==["resubmit"] and restored["sections"]["16"]["reason"]=="Update location"
    api(guest,"action",dict(**ref,action="resubmit",**{"4":{"description":"Updated location details"}}))
    api(guest,"register",dict(signup,username="applicant"))
    api(actors["head"],"department/reject",dict(username="applicant"),400)
    api(actors["head"],"department/reject",dict(username="applicant",reason="Wrong unit"))
    assert api(admin,"rejected-registrations")[0]["reason"]=="Wrong unit"
    assert api(actors["other"],"rejected-registrations")==[]
    api(emp,"profile",{"name":"changed"},400)
    api(admin,"admin/accounts",dict(username="employee",new_username="new.employee",mobile="0532146780",email="updated@moh.gov.sa",title="Nurse",badge="321"))
    login(emp,"new.employee",password)
    profile=api(emp,"state")["profile"]
    assert (profile["email"],profile["badge"],profile["title"])==("updated@moh.gov.sa","321","Nurse")
    assert anon in [r["id"] for r in api(emp,"state")["reports"]]
    with app.connect() as db:
        assert len(ledger.verify(db))==64
