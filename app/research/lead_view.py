"""Run-scoped result. Exports and reviewed drafts use exactly this projection."""
from datetime import date
from uuid import UUID

from ..core import Problem
from . import founder, lead_facts, lead_permit, lead_rank, store


def result(db,run):
    cfg=lead_permit.Config.model_validate(run["config"])
    if (store.DB=="bb_s82_stage" and cfg.regional and db.execute(
            "select to_regclass('research.commercial_versions') t").fetchone()["t"]):
        item=db.execute("""select digest,records from commercial_versions
            where run=%s and workspace=nullif(current_setting('app.workspace',true),'')::uuid
            order by edition desc limit 1""",(run["id"],)).fetchone()
        if item:
            from .commercial import VERSION
            rows=item["records"]
            if item["digest"]!=founder.row_digest([VERSION,str(run["id"]),run["config"],rows]):
                raise Problem(409,"stale","Review version changed. Recheck the sealed evidence.")
            return rows,item["digest"],cfg
    entries=db.execute("""select c.profile-'seeds'-'origins'-'prior' profile,s.document-'pages' document,j.state from companies c
       left join jobs j on j.run=c.run and j.unit=c.identity
       left join lateral (select document from snapshots where run=c.run and identity=c.identity
                         order by edition desc limit 1) s on true where c.run=%s order by c.identity""",
       (run["id"],)).fetchall()
    day=date.today()
    rows=[]
    for item in entries:
        profile=item["profile"]
        doc=item["document"] or lead_facts.analyze(dict(profile,seeds=[]),cfg,day)
        row=lead_rank.project(profile,doc,cfg,day)
        row.update(state=item["state"],attempted=doc.get("attempted",[]),errors=doc.get("errors",[]))
        rows.append(row)
    ordered=lead_rank.rank(rows)
    digest=founder.row_digest(["lead-priority-1",str(run["id"]),run["config"],ordered])
    return ordered,digest,cfg


def view(db,data,run):
    rows,digest,cfg=result(db,run)
    jobs=db.execute("select state,message,attempts from jobs where run=%s order by id",(run["id"],)).fetchall()
    g=lead_permit.get(db,run["id"])
    left=max(0,cfg.limit-g["reserved"]) if g and g["active"] and not g["closed"] else 0
    reviewed=bool(db.execute("select 1 from engine_reviews where run=%s and digest=%s",(run["id"],digest)).fetchone())
    data.update(synthetic=cfg.provider=="fixture",jobs=jobs,ranking=dict(revision=digest,weights=cfg.weights),
        engine=dict(rows=rows,remaining=left,used=g["reserved"] if g else 0,weights=lead_rank.WEIGHTS,
            reviewed=reviewed,done=sum(j["state"] not in ("queued","running") for j in jobs),
            expires=g["expires"] if g else None,closed=not g or g["closed"] or not g["active"]))
    if rows and rows[0].get("commercial"):
        from .commercial import metrics, WEIGHTS
        data["engine"].update(portfolio=metrics(rows),weights=WEIGHTS)
        return data
    if cfg.plan:
        from collections import Counter
        screen=db.execute("select screening from runs where id=%s",(run["id"],)).fetchone()["screening"]
        screen=screen if isinstance(screen,dict) else {}
        units=screen.get("discovery_units",0)+sum(r["research"].get("reserved",0) for r in rows)
        recovered=sum(len(r["research"].get("recovered",[])) for r in rows)
        coverage={k:sum(k not in r["missing"] for r in rows) for k in lead_facts.REQUIRED}
        diagnostics=Counter()
        for r in rows:
            diagnostics.update(r["research"].get("by_reason",{}))
        data["engine"]["evidence"]=dict(screen,units=units,allowance=cfg.plan.allowance,
            coverage=coverage,recovered=recovered,diagnostics=dict(diagnostics),reported=0,
            reconciled=0,per_unit=round(recovered/units,3) if units else None)
        if cfg.program:
            table="regional_balances" if cfg.regional else "city_balances"
            reading=db.execute(f"select info from {table} where run=%s order by at desc limit 1",
                               (run["id"],)).fetchone()
            last=reading["info"] if reading else {}
            units=g["reserved"]
            data["engine"]["evidence"].update(units=units,live=True,per_unit=round(recovered/units,3) if units else None,
                                              reported=last.get("stage_spent",0),
                                              reconciled=last.get("settled",0))
    return data


def latest(db,campaign):
    return db.execute("""select id,config,state from runs where config ? 'engine' and config->>'city'=%s and
        config->>'persona'=%s order by created desc,id desc limit 1""",(campaign.city,campaign.persona)).fetchone()


def review(ws,campaign,run,digest):
    with store.tx(ws) as db:
        db.execute("select pg_advisory_xact_lock(hashtext(%s))",(str(ws),))
        current=latest(db,campaign)
        if not current or current["id"]!=run or current["state"] not in ("review","completed","partial"):
            raise Problem(409,"stale","Review the most recent finished run.")
        rows,actual,cfg=result(db,current)
        if actual!=digest or not any(r["local"] for r in rows):
            raise Problem(409,"stale","Refresh the employer evidence before handoff.")
        founder.validate(lead_rank.handoff(rows,cfg))
        db.execute("""insert into engine_reviews(workspace,run,digest) values(%s,%s,%s)
                      on conflict do nothing""",(ws,run,digest))
    return dict(reviewed=True,send_allowed=False)


def studio_source(session):
    from ..outreach import portfolio
    ws=UUID(session.workspace)
    with store.tx(ws) as db:
        if not lead_permit.installed(db):
            return None
        run=latest(db,session.campaign)
        if not run:
            return None
        rows,digest,cfg=result(db,run)
        if not db.execute("select 1 from engine_reviews where run=%s and digest=%s",(run["id"],digest)).fetchone():
            raise Problem(409,"review","New or changed research needs review in Lead Intelligence. Earlier drafts are preserved.")
    data=portfolio.build(lead_rank.handoff(rows,cfg),ws,run["id"],cfg.city,digest)
    return dict(data,synthetic=cfg.provider=="fixture",engine_stage=store.DB=="bb_s82_stage",
                engine_revision=digest,origin=cfg.provider,review_required=True)
