def page(db,role,account,department,query):
    def arg(name,default=""):
        return query.get(name,[default])[0]
    limit=max(1,min(100,int(arg("limit","50"))))
    cursor=int(arg("before",str(2**63-1)))
    stage=arg("stage")
    rows=db.execute("""
        SELECT rowid AS cursor,* FROM reports WHERE rowid<? AND (?='' OR stage=?)
        AND instr(lower(id),lower(?))>0
        AND (?='' OR substr(json_extract(timeline,'$.create'),1,10)>=?)
        AND (?='' OR substr(json_extract(timeline,'$.create'),1,10)<=?)
        AND (? IN ('admin','risk') OR owner=? OR (?='manager' AND
        ((stage!='intake' AND json_extract(sections,'$."1".reporting')=?) OR
         (stage IN ('response','release','feedback','closed') AND json_extract(sections,'$."1".responding')=?))))
        ORDER BY rowid DESC LIMIT ?
    """,(cursor,stage,stage,arg("q"),arg("from"),arg("from"),arg("to"),arg("to"),role,account,role,department,department,limit+1)).fetchall()
    return rows[:limit],rows[limit-1]["cursor"] if len(rows)>limit else None
