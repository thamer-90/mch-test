import app,pytest
from datetime import datetime
@pytest.mark.parametrize("sent,current,status",[
 ("2026-12-14T10:00:00+03:00",None,"met"),("2026-12-15T10:00:00+03:00",None,"late"),
 (None,"2026-12-11T10:00:00+03:00","pending"),(None,"2026-12-15T10:00:00+03:00","overdue")])
def test_feedback(sent,current,status,monkeypatch):
    t=dict(create="2026-12-10T10:00:00+03:00",respond="2026-12-10T10:00:00+03:00")
    if sent:t["feedback_sent"]=sent
    if current:monkeypatch.setattr(app,"now",lambda:datetime.fromisoformat(current))
    d=app.deadlines({},t)["feedback"]; assert d==dict(due="2026-12-14T10:00:00+03:00",state=status)

def test_closure():
    assert app.CURRENT_ACTIONS["close"][2]==(11,)
    assert app.closure({},{"15":{"satisfied":0}})["closed"]==0
    assert app.closure({"notes":"reviewed"},{"14":{"satisfied":1}})["notes"]=="reviewed"
    with pytest.raises(app.Invalid):app.closure({},{"15":{"satisfied":1}})

def test_harm():
    def injury(**kw):return app.validate(7,{"7":kw},{})
    assert "harm" not in injury(injury=0,harm=2)
    assert "harm" not in injury(injury=1,harm=2)
    assert injury(injury=0)["injury"]==0

def test_older_timeline_without_offset():
    assert app.deadlines({},{"create":"2020-01-01T12:00:00"})["receipt"]["state"]=="overdue"

@pytest.mark.parametrize("delivered,expected",[("2026-12-11T10:00:00+03:00",0),("2026-12-11T10:00:01+03:00",1)])
def test_section11_uses_delivery_log(delivered,expected):
    timeline={"workflow":2,"create":"2026-12-10T10:00:00+03:00","risk_inbox_at":delivered}
    row={"id":"OVR-0001","stage":"review","token":None}
    sections={"1":{"reporting":0,"responding":1},"11":{"received_24h":1-expected,"sent_2d":0}}
    unit=app.view(row,sections,"risk",timeline)["sections"]["11"]
    assert unit["received_24h"]==expected and "sent_2d" not in unit
