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

def test_directory_upgrade_preserves_ids_and_admin_edits(tmp_path,monkeypatch):
    monkeypatch.setattr(app,"DB",tmp_path/"directory")
    app.init()
    with app.connect() as db:
        quality=db.execute("SELECT id FROM departments WHERE active AND ar='إدارة الجودة'").fetchone()[0]
        support=db.execute("SELECT id FROM departments WHERE active AND ar='الدعم الفني والشبكات'").fetchone()[0]
        db.execute("DELETE FROM directory_migrations WHERE version='mch-quality-and-networking-v1'")
        db.execute("UPDATE departments SET ar='إدارة الجودة (مدير النظام)',en='Quality Managemnet (System Admin)' WHERE id=?",(quality,))
        db.execute("UPDATE departments SET active=0,en='IT' WHERE id=?",(support,))
    app.init()
    with app.connect() as db:
        assert tuple(db.execute("SELECT ar,en FROM departments WHERE id=?",(quality,)).fetchone())==("إدارة الجودة","Quality Management")
        assert [r[0] for r in db.execute("SELECT id FROM departments WHERE active AND en='Technical Support and Networking'")]==[support]
        db.execute("UPDATE departments SET active=0 WHERE id=?",(support,))
    app.init()
    with app.connect() as db:
        assert support not in app.active_departments(db)
