def page(db,role,account,department,query):
    def arg(name,default=""):
        return query.get(name,[default])[0]
    limit=max(1,min(100,int(arg("limit","50"))))
    cursor=max(0,min(2**63-1,int(arg("before",str(2**63-1)))))
    stage=arg("stage")
    rows=db.execute("""
        SELECT rowid AS cursor,id,stage,owner,NULL AS token,timeline,
          json_extract(sections,'$."17".reason') AS rejection_reason,
          json_extract(sections,'$."1".reporting') AS reporting,
          json_extract(sections,'$."1".responding') AS responding,
          json_extract(sections,'$."10".category') AS categories,
          json_extract(sections,'$."12".impact') AS impact,
          json_extract(sections,'$."12".likelihood') AS likelihood,
          json_type(sections,'$."13"') AS has_plan,
          json_type(sections,'$."14"') AS has_reporter_feedback,
          json_extract(sections,'$."14".shared') AS reporter_shared,
          json_type(sections,'$."15"') AS has_manager_feedback,
          json_extract(sections,'$."15".shared') AS manager_shared,
          EXISTS(SELECT 1 FROM report_flags WHERE report=reports.id) AS flagged
        FROM reports WHERE rowid<? AND (?='' OR stage=?)
        AND instr(lower(id),lower(?))>0
        AND (?='' OR substr(json_extract(timeline,'$.create'),1,10)>=?)
        AND (?='' OR substr(json_extract(timeline,'$.create'),1,10)<=?)
        AND (? IN ('admin','risk') OR owner=? OR (?='manager' AND
        ((stage NOT IN ('intake','returned','rejected') AND json_extract(sections,'$."1".reporting')=?) OR
         (stage IN ('response','release','feedback','closed') AND json_extract(sections,'$."1".responding')=?))))
        ORDER BY rowid DESC LIMIT ?
    """,(cursor,stage,stage,arg("q"),arg("from"),arg("from"),arg("to"),arg("to"),role,account,role,department,department,limit+1)).fetchall()
    return rows[:limit],rows[limit-1]["cursor"] if len(rows)>limit else None
