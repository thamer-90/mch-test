import app

def test_legacy_directory(tmp_path,monkeypatch):
    monkeypatch.setattr(app,"DB",tmp_path/"db")
    app.init()
    with app.connect() as db:
        db.execute("alter table staff_accounts rename to demo_accounts")
        db.execute("insert into demo_accounts(username,account,display_name,department) values('legacy','staff-legacy','L',0)")
    app.init();app.init()
    with app.connect() as db:
        assert db.execute("select username from staff_accounts").fetchone()[0]=="legacy"
        db.execute("insert into mail_queue(report,stage,account,attempts,due) values('r','s','a',8,0)")
    assert not app.process_mail()
    with app.connect() as db:assert db.execute("select failed from mail_queue").fetchone()[0]==1
