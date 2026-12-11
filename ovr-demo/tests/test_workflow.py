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

