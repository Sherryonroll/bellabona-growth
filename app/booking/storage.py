"""One local transaction per decision. No dependency on hosted intake or CRM."""
from contextlib import contextmanager
from datetime import datetime
import hashlib
import json
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row

from ..core import Problem
from ..voice.archive import Archive
from ..voice.vault import dpapi, VoiceError
from .calendar import BERLIN
from .outcome import decision
from .corrections import choices, validate


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",",":")).encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def protect(data):
    return dpapi(encode(data), encrypt=True)


def reveal(value):
    return json.loads(dpapi(value))


def archive_for(data):
    if data.get("_archive"):
        scope = data["_archive"]
        archive = Archive(workspace=scope["workspace"], campaign=scope["campaign"], key=scope["request"])
        archive.require_consent()
        return archive


def check_available(db, calendar, slot):
    now = db.execute("select clock_timestamp() as stamp").fetchone()["stamp"]
    calendar.check(slot, now)
    if db.execute("select 1 from appointments where starts=%s", (slot,)).fetchone():
        raise Problem(409,"conflict","Slot taken. Choose a new time and get fresh agreement.")


class Store:
    def __init__(self, calendar, stage=False, *, read_only=False):
        self.read_only = read_only
        self.calendar = calendar
        self.name = "bb_s7_stage" if stage else "bb_s7"

    @contextmanager
    def connect(self, scope):
        try:
            from ..demo_paths import resource
            path = resource(self.name) / "operator.dpapi"
            if path.is_symlink() or path.parent.is_symlink():
                raise OSError()
            with psycopg.connect(host="127.0.0.1", hostaddr="127.0.0.1", port=54322, dbname=self.name,
                    user=self.name+"_operator", password=dpapi(path.read_bytes()).decode("ascii"),
                    connect_timeout=3, row_factory=dict_row,
                    options="-c search_path=pg_catalog,booking -c statement_timeout=4000 -c lock_timeout=2500"
                            + (" -c default_transaction_read_only=on" if self.read_only else "")) as db:
                db.execute("select set_config('app.workspace',%s,true), set_config('app.run',%s,true)",
                           tuple(str(UUID(v)) for v in scope))
                yield db
        except psycopg.errors.UniqueViolation:
            raise Problem(409,"conflict","Another decision was saved. Check the original result.") from None
        except (OSError, VoiceError, psycopg.Error):
            raise Problem(503,"storage","Storage unavailable. Check the original result before retrying.") from None

    def slots(self, scope):
        with self.connect(scope) as db:
            now = db.execute("select clock_timestamp() as stamp").fetchone()["stamp"]
            taken = {r["starts"] for r in db.execute(
                "select starts from appointments where starts between %s and %s + interval '16 days'", (now, now))}
            return [dict(slot=t.isoformat(), date=t.astimezone(BERLIN).date().isoformat(),
                         time=t.astimezone(BERLIN).strftime("%H:%M"), free=valid and t not in taken)
                    for t, valid in self.calendar.cells(now)]

    @staticmethod
    def event(db, scope, uid, title):
        db.execute("insert into activity(workspace,campaign,id,event) values (%s,%s,%s,%s)",
                   (*scope,uid,title))

    def attempts(self, scope):
        with self.connect(scope) as db:
            return {r.pop("source"):r for r in db.execute("""
                select c.source,c.id,c.payload is null as removed,o.status,a.booking is not null as booked
                from cases c left join outcomes o using(id) left join appointments a using(id)
                where c.workspace=%s and c.campaign=%s""",scope)}

    def prepare(self, scope, source, data, *, resume=False):
        with self.connect(scope) as db:
            db.execute("select pg_advisory_xact_lock(hashtextextended(%s,0))",(source,))
            old = db.execute("select id from cases where source=%s",(source,)).fetchone()
            if old:
                _, previous = self.case(db,old["id"],True)
                if (resume and data.get("_archive") and previous.get("_archive")==data["_archive"]
                        and data.get("_version") and data["_version"]==previous.get("_version")
                        and previous["origin"]=="live" and previous["_owner"]!=data["_owner"]):
                    if db.execute("select 1 from receipts where id=%s",(old["id"],)).fetchone():
                        return old["id"]
                    # Never refresh the original booking window or clear its evidence holds.
                    previous["_owner"]=data["_owner"]
                    db.execute("update cases set payload=%s, revision=%s where id=%s",
                               (protect(previous),uuid4(),old["id"]))
                if any(previous.get(k)!=data.get(k) for k in ("_version","turns","persona","_owner")):
                    raise Problem(409,"source","Conversation changed. Check the original evidence.")
                return old["id"]
            archive_for(data)
            if data["proof"]:
                slot = datetime.fromisoformat(data["proof"]["slot"])
                try:
                    check_available(db,self.calendar,slot)
                except Problem as ex:
                    data["blocked"] = ex.message
            uid = uuid4()
            db.execute("""insert into cases(workspace,campaign,id,source,revision,request,expires,payload)
                        values (%s,%s,%s,%s,%s,%s,clock_timestamp()+interval '10 minutes',%s)""",
                       (*scope,uid,source,uuid4(),uuid4(),protect(data)))
            self.event(db,scope,uid,"Conversation reviewed by rules")
            if data["evidence"]["corrections"]:
                self.event(db,scope,uid,"Corrections recorded · Latest statements used")
            if data["proof"]:
                self.event(db,scope,uid,"Readback and agreement identified")
            if data["stopped"]:
                self.event(db,scope,uid,"Refusal recorded · follow-up suppressed")
            return uid

    @staticmethod
    def case(db, uid, lock=False):
        row = db.execute("""select *, expires>clock_timestamp() as valid from cases where id=%s"""
                         + (" for update" if lock else ""), (uid,)).fetchone()
        if not row or not row["payload"]:
            raise Problem(404,"missing","Review unavailable in this campaign.")
        data = reveal(row["payload"])
        archive_for(data)
        return row, data

    def commit(self, scope, cmd, owner):
        decision_body=cmd.model_dump(mode="json")
        for field in ("details","sources"):
            if not decision_body["corrections"].get(field):
                decision_body["corrections"].pop(field,None)
        fp = digest(decision_body)
        with self.connect(scope) as db:
            row, data = self.case(db,cmd.id,True)
            if row["request"] != cmd.key or row["revision"] != cmd.revision:
                raise Problem(409,"stale","Review changed. Open the latest version.")
            old = db.execute("select fingerprint from receipts where request=%s", (cmd.key,)).fetchone()
            if old:
                if old["fingerprint"] != fp:
                    raise Problem(409,"replay","This decision has already been saved with different details.")
                return
            if data["_owner"] != owner:
                raise Problem(403,"owner","Only the original review session can approve.")
            if not cmd.approved:
                raise Problem(409,"approval","Human approval required.")
            changes = cmd.corrections.model_dump(exclude_none=True)
            validate(data,changes)
            if cmd.book:
                proof = data["proof"]
                if (not proof or data.get("blocked") or data["stopped"] or not row["valid"]
                        or proof["slot"] != cmd.slot or proof["kind"] != cmd.kind):
                    raise Problem(409,"evidence","A fresh full readback and explicit agreement are required.")
                slot = datetime.fromisoformat(proof["slot"])
                check_available(db,self.calendar,slot)
                db.execute("""insert into appointments(workspace,campaign,id,booking,starts,kind)
                              values (%s,%s,%s,%s,%s,%s)""",(*scope,cmd.id,uuid4(),slot,cmd.kind))
                self.event(db,scope,cmd.id,"Simulated "+cmd.kind.lower()+" reserved")
            elif cmd.slot or cmd.kind:
                raise Problem(409,"selection","Clear the appointment to save a review only.")
            status, task, summary = decision(data, changes, cmd.book)
            if changes:
                self.event(db,scope,cmd.id,"Human corrections accepted")
            db.execute("""insert into outcomes(workspace,campaign,id,status,summary)
                          values (%s,%s,%s,%s,%s)""",
                       (*scope,cmd.id,status,protect(dict(summary=summary,changes=changes))))
            self.event(db,scope,cmd.id,"Human approval · CRM updated")
            if task:
                db.execute("insert into tasks values (%s,%s,%s,%s)",(*scope,cmd.id,task))
                self.event(db,scope,cmd.id,"Internal task created")
            archive_for(data)
            if cmd.book and not db.execute("select 1 from cases where id=%s and expires>clock_timestamp()",
                                           (cmd.id,)).fetchone():
                raise Problem(409,"expired","Appointment approval expired. Request a new readback.")
            db.execute("insert into receipts values (%s,%s,%s,%s,%s)",(*scope,cmd.id,cmd.key,fp))

    def withdraw(self, scope, uid=None, owner=None, source=None):
        with self.connect(scope) as db:
            if source:
                match = db.execute("select id from cases where source=%s",(source,)).fetchone()
                if not match:
                    return
                uid = match["id"]
            row = db.execute("select payload from cases where id=%s for update",(uid,)).fetchone()
            if not row:
                raise Problem(404,"missing","Unknown conversation.")
            if row["payload"] is None:
                return
            if owner and reveal(row["payload"])["_owner"] != owner:
                raise Problem(403,"owner","Only the original session can withdraw.")
            if self.migrated(db):
                db.execute("delete from amendments where id=%s",(uid,))
            for table in ("appointments","outcomes","tasks"):
                db.execute("delete from "+table+" where id=%s",(uid,))
            db.execute("update cases set payload=null, revision=%s where id=%s",(uuid4(),uid))
            self.event(db,scope,uid,"Consent withdrawn · record removed")

    @staticmethod
    def migrated(db):
        return db.execute("select to_regclass('booking.amendments') is not null as ready").fetchone()["ready"]

    @staticmethod
    def revisions(db,uid):
        return [dict(**reveal(r["payload"]),version=r["version"],reviewed=r["reviewed"],
                     request=r["request"],fingerprint=r["fingerprint"])
                for r in db.execute("select * from amendments where id=%s order by version",(uid,))]

    def get(self, scope, uid, key=None, owner=None):
        with self.connect(scope) as db:
            row, data = self.case(db,uid,not self.read_only)
            if key and row["request"] != key:
                raise Problem(409,"key","Check the original request.")
            saved = db.execute("""select r.request,o.status,o.summary,o.reviewed,t.action,a.booking,a.kind,a.starts
                        from receipts r join outcomes o using(id) left join tasks t using(id)
                        left join appointments a using(id) where r.id=%s""",(uid,)).fetchone()
            original = data.pop("_owner") == owner
            if not original and not saved:
                raise Problem(403,"owner","Open the original review session.")
            data["playable"] = bool(original and data.get("_archive") and data["recording"])
            data.pop("_archive",None)
            data.pop("_version",None)
            data.update(id=uid, key=row["request"], revision=row["revision"], created=row["created"],
                        expires=row["expires"], valid=row["valid"], saved=bool(saved),
                        history=db.execute("select event,created from activity where id=%s order by created",(uid,)).fetchall())
            if saved:
                data.update(reveal(saved.pop("summary")), **saved)
                data["booking_schema"] = "build2.booking.v1"
                data["review_state"] = "reviewed"
                data["amendments_ready"]=self.migrated(db)
                revisions=self.revisions(db,uid) if data["amendments_ready"] else []
                data["amendments"]=[{k:v for k,v in entry.items() if k!="view"} for entry in revisions]
                if revisions:
                    data["original"]={k:data[k] for k in ("status","summary","action","changes","reviewed","facts")}
                    data.update(revisions[-1]["view"],reviewed=revisions[-1]["reviewed"])
            else:
                data["review_state"] = "requires_human_review"
                data["choices"]=choices(data)
            return data

    def authorized_review(self, scope, uid, owner):
        with self.connect(scope) as db:
            _, data = self.case(db,uid)
            if data["_owner"] != owner or not data.get("_archive"):
                raise Problem(403,"owner","Use the original authenticated Voice Studio review.")
            return data["_archive"]["request"], data["_version"]

    def search(self,scope,term,status,page,upcoming=False):
        with self.connect(scope) as db:
            latest = ("""left join lateral (select status,reviewed,payload from amendments
                         where id=c.id order by version desc limit 1) m on true""" if self.migrated(db)
                      else "cross join (select null::text status,null::timestamptz reviewed,null::bytea payload) m")
            records = db.execute(f"""select c.id,c.created,c.payload,coalesce(m.status,o.status) status,
                o.summary,a.starts,a.kind,t.action,m.payload amendment
                from cases c join outcomes o using(id) join receipts r using(id)
                left join appointments a using(id) left join tasks t using(id)
                {latest}
                where c.payload is not null and (%s='' or coalesce(m.status,o.status)=%s)
                  and (not %s or a.starts > statement_timestamp())
                order by case when %s then a.starts end asc, coalesce(m.reviewed,o.reviewed) desc, c.id
                limit 501""",(status,status,upcoming,upcoming)).fetchall()
            items = []
            for row in records[:500]:
                data = reveal(row.pop("payload"))
                try:
                    archive_for(data)
                except (VoiceError,OSError):
                    continue
                if data.get("scenario_market"):row["scenario_market"]=data["scenario_market"]
                row.update(company=data["company"],persona=data["persona"],origin=data["origin"],
                           summary=reveal(row["summary"])["summary"])
                amendment=row.pop("amendment")
                if amendment:
                    view=reveal(amendment)["view"]
                    row.update(summary=view["summary"],action=view["action"])
                if term.strip().casefold() in " ".join(map(str,row.values())).casefold():
                    items.append(row)
                if len(items) > (page+1)*10:
                    break
            return dict(items=items[page*10:page*10+10], more=len(items)>(page+1)*10, limited=len(records)>500)
