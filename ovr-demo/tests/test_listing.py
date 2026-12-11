import app,listing

def test_pages(monkeypatch,tmp_path):
    monkeypatch.setattr(app,"DB",tmp_path/"file");app.init()
    with app.connect() as db:
        for n in range(3):db.execute("insert into reports values(?,?,null,'{}','intake','{}')",(str(n),"a"))
        rows,c=listing.page(db,"reporter","a",1,{"limit":["1"]})
        assert [r["id"] for r in rows]==["2"] and c
        assert listing.page(db,"reporter","b",1,{})==([],None)
        assert len(listing.page(db,"risk","x",None,{"before":[str(c)]})[0])==2
