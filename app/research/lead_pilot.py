"""One sealed continuation grant for the recovery console and its metered worker."""
import os
from uuid import UUID

from . import lead_account as account, store
from .provider import Gap, destination


def selected():
    key=os.environ.get("BB_CONTROLLED_ORDER")
    if key and store.DB=="bb_s82_stage":
        try:
            return UUID(key)
        except ValueError:
            raise Gap("Invalid controlled order identifier.") from None


def workspace():
    return UUID((store.PRIVATE/"operator").read_text().strip())


def binding(db,run):
    if not selected() or selected()!=run or not db.execute(
            "select to_regclass('research.engine_pilot') t").fetchone()["t"]:
        return None
    return db.execute("""select p.*,current_database() dbname,engine_identity() cluster,
        (select measured from totals) total_spent, seen>clock_timestamp()-interval '45 seconds' fresh,
        billing_confirmed<=created and deadline>clock_timestamp() valid,
        (select info from engine_readings where run=p.id order by at desc limit 1) reading
        from engine_pilot p where id=%s""",(run,)).fetchone()


def verify(g,cfg,ready=True):
    from .lead_worker import bundle, focus_pool
    p=g.get("controlled")
    if not (p and store.DB==p["dbname"]=="bb_s82_stage" and store.PORT==54329 and
            p["cluster"]==p["identity"] and p["policy"]==account.POLICY and
            p["workspace"]==g["workspace"]==workspace() and
            p["valid"] and p["deadline"]==g["expires"] and not g["closed"] and g["active"] and
            p["id"]==g["id"]==selected()==UUID(cfg.grant_id) and
            (g["city"],g["persona"])==(cfg.city,cfg.persona) and
            g["provider"]==cfg.provider=="tavily" and p["config"]==cfg.model_dump() and
            g["operations"]==["search","extract","balance","focus="+p["packet"]] and
            g["ceiling"]==cfg.limit==account.CAP and g["reserve_floor"]==account.FLOOR and
            g["max_target"]==cfg.pool_limit==cfg.target==cfg.priority_ceiling==5):
        raise Gap("Check the recovery database, exact order, scope and expiration.")
    if ready and (not p["fresh"] or p["state"]!="ready" or not p["reading"]):
        raise Gap(p["blocker"] or "Worker offline. Restart the authorized worker.")
    pool=focus_pool(cfg,p["workspace"],bundle(cfg,p["workspace"]).read_bytes(),p["packet"])
    if len(pool)!=5 or len({r["id"] for r in pool})!=5:
        raise Gap("Five distinct sealed employers required.")
    return pool


def accepts(g,cfg):
    try:
        verify(g,cfg)
        return True
    except (Gap,ValueError,OSError,KeyError,TypeError):
        return False


def status(db,campaign):
    from .lead_permit import get, Config
    run=selected()
    if not run:
        return
    result=dict(id=str(run),ready=False,blocker="Check the development identity and pilot activation.")
    try:
        g=get(db,run)
        if not g or not g.get("controlled"):
            return result
        p=g["controlled"]
        if p.get("phase"):
            if p['config'].get('regional'):
                from .area_control import status as city_status
            else:
                from .lead_program import status as city_status
            return city_status(db,g,campaign)
        cfg=Config.model_validate(p["config"])
        reading=p["reading"] or {}
        jobs=db.execute("""select count(*) filter(where state not in ('running','queued')) done
            from jobs where run=%s and unit<>'discover'""",(run,)).fetchone()
        result.update(expires=g["expires"],reserved=g["reserved"],ceiling=g["ceiling"],
                      spent=p["total_spent"],available=reading.get("available",0),done=jobs["done"],
                      provider=p["state"],blocker=p["blocker"])
        if (campaign.city,campaign.persona)!=(cfg.city,cfg.persona):
            raise Gap(f"Select {cfg.city} and {cfg.persona} to view the authorized order.")
        from .lead_worker import focus_pool,bundle
        records=focus_pool(cfg,p["workspace"],bundle(cfg,p["workspace"]).read_bytes(),p["packet"])
        result.update(employers=[v["name"] for v in records],preset=cfg.model_dump())
        if g["closed"] or not p["valid"]:
            result.update(blocker=(p["blocker"] if g["closed"] else "Authorization expired. Dispatch is closed."),
                          provider="closed",available=0)
            return result
        verify(g,cfg)
        result.update(ready=True,blocker="")
    except (Gap,ValueError,OSError,KeyError,TypeError) as exc:
        result.update(blocker=str(exc) if isinstance(exc,Gap) else "Restore the sealed order before proceeding.",
                      available=0,provider="blocked")
    return result


def constrain(db,g,job,body=None):
    from .lead_permit import Config
    from .lead_worker import targeted
    cfg=Config.model_validate(job["config"])
    pool=verify(g,cfg)
    expected=next((v for v in pool if v["id"]==job["unit"]),None)
    current=db.execute("""select profile-'reserved' profile from companies
        where workspace=%s and run=%s and identity=%s""",(job["workspace"],job["run"],job["unit"])).fetchone()
    if not expected or not current or expected!=current["profile"]:
        raise Gap("Employer outside the sealed scope.")
    domain=expected["domain"]
    if body is not None:
        if "query" in body:
            if "urls" in body or body["query"] not in {
                    targeted(cfg,expected,k,lang) for k in ("workforce","buyer","canteen","timing") for lang in (0,1)}:
                raise Gap("Only targeted missing-field queries are authorized.")
            body["include_domains"]=[domain]
        elif not all(destination(url)==domain or destination(url).endswith("."+domain) for url in body["urls"]):
            raise Gap("Only authorized employer pages may be extracted.")
    return domain
