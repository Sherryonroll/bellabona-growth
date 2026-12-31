"""Sequence decisions bind the exact source, campaign revision, recipient, offer and rendered content."""
import asyncio
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid5

from pydantic import Field

from ..campaign import Strict
from ..core import Problem
from ..research.founder import row_digest
from . import bilingual, portfolio, storage
from .generate import compose, quality, strategy
from .portfolio import HOLD, MISSING, REVIEW

APPROVED = "Approved for simulation"
DECISIONS = {"approve": APPROVED, "reject": "Rejected", "request": "Changes requested",
             "review": "Needs review"}


class Command(Strict):
    key: str = Field(pattern=r"^[a-f0-9]{32}$")
    revision: str = Field(pattern=r"^[a-f0-9]{32}$")
    source: str = Field(pattern=r"^[a-f0-9]{64}$")
    company: str = Field(min_length=1, max_length=128)
    version: int = Field(ge=0)
    action: Literal["generate", "edit", "mode", "translate", "validate", "approve", "reject", "request", "review"]
    step: int | None = Field(default=None, ge=0, le=5)
    subject: str = Field(default="", max_length=180)
    body: str = Field(default="", max_length=1800)
    comment: str = Field(default="", max_length=500)
    offline: bool = True
    language: Literal["de", "en"] = "de"
    language_mode: Literal["de","en","both"] = "both"
    translation_revision: int | None = Field(default=None, ge=1)
    replace_translation: bool = False
    proposal: str = Field(default="",max_length=32)


def need(ok, message="This sequence has changed. Reload the current review."):
    if not ok:
        raise Problem(409, "review", message)


def company_record(p, company):
    row = next((r for r in p["records"] if r["id"] == company), None)
    if not row:
        raise Problem(404, "company", "Company outside this campaign.")
    return row


def active(record, p, persona):
    return record and record["source"] == p["source"] and record["persona"] == persona


def signature(record):
    keys = ("id", "revision", "source", "recipient", "persona", "messages", "rules", "content_version")
    return row_digest({k: record[k] for k in keys})


def view(p, session, history=None):
    campaign = session.campaign
    if history is None:
        with storage.tx(p) as db:
            history = storage.records(db, persona=campaign.persona)
    latest = {h["company"]: h for h in history}
    items = []
    for row in p["records"]:
        record = latest.get(row["id"])
        current = active(record, p, campaign.persona) and row["mode"] != MISSING
        version = record["version"] if record else 0
        data = dict(row, version=version, strategy=strategy(row, campaign.persona), messages=[],
                    status="Needs review" if p.get("engine_revision") else "Superseded" if record else "Not generated", issues=[])
        if current:
            data.update(record, draft_id=record["id"], company=row["company"], id=row["id"])
            issues = quality(row, campaign.persona, record["messages"],
                             [m for h in history if h["company"] != row["id"] and
                              active(h, p, campaign.persona) for m in h["messages"]])
            data["issues"] = issues
            opening, closing = record["messages"][0], record["messages"][2]
            for i, key, message in [(0,"opportunity",opening),(2,"invitation",closing)]:
                if issues[i]:
                    data["strategy"][key] = "Review the edited wording."
                else:
                    paragraphs = message["body_en"].split("\n\n")[1:-1]
                    data["strategy"][key] = next((v for v in paragraphs if "?" in v),
                                                  data["strategy"][key])
            if record["status"] == APPROVED and (
                record["revision"] != campaign.revision or record["saved_version"] != version or any(issues) or
                row["mode"] != REVIEW or record["approval"] != signature(record)
            ):
                data.update(status="Needs review", approval=None)
        items.append(data)
    return dict(p, schema="build2.outreach.v2", campaign=campaign.model_dump(), records=items)


def read(p, session, company=None):
    if company:
        company_record(p, company)
        with storage.tx(p) as db:
            records = storage.records(db, company)
        return [dict(h, historical=True) for h in records if h["source"] == p["source"]]
    return view(p, session)


def prepare(p, session, cmd, digest):
    session.verify(cmd.revision)
    need(p["source"] == cmd.source)
    row = company_record(p, cmd.company)
    need(row["mode"] != MISSING, "Evidence is insufficient.")
    with storage.tx(p) as db:
        records = storage.records(db, persona=session.campaign.persona)
        old = next((h for h in records if h["company"] == cmd.company), None)
        replay = storage.check(db, cmd, digest, old)
    prior = old if active(old, p, session.campaign.persona) else None
    if not replay and (cmd.action != "generate" or cmd.step is not None):
        need(prior, "Generate a complete sequence first.")
    return row, prior, replay


def commit(p, session, cmd, digest, messages, stats):
    session.verify(cmd.revision)
    need(cmd.source == p["source"])
    persona = session.campaign.persona
    row = company_record(p, cmd.company)
    with storage.tx(p) as db:
        db.execute("select pg_advisory_xact_lock(hashtext(%s))", (p["workspace"]+p["run"],))
        history = storage.records(db, persona=persona)
        previous = next((h for h in history if h["company"] == cmd.company), None)
        replay = storage.check(db, cmd, digest, previous)
        if replay:
            return replay
        issues = quality(row, persona, messages, [m for h in history if h["company"] != cmd.company
                         and active(h, p, persona) for m in h["messages"]])
        status = DECISIONS.get(cmd.action, "Needs review" if any(issues) else "Draft")
        if cmd.action == "approve":
            need(row["mode"] == REVIEW and row["recipient"] and not row["research_hold"],
                 "Research hold. A preview cannot be approved.")
            need(not any(issues) and len(messages) == 6, "Resolve all quality issues before approval.")
            need(previous["status"] not in ("Rejected", "Changes requested"), "Revise the copy first.")
        elif row["mode"] == HOLD and cmd.action in ("edit", "generate"):
            status = "Research hold"
        reviewed = cmd.action in DECISIONS
        version = previous["content_version"] if reviewed else cmd.version + 1
        actor = "operator-" + row_digest([session.workspace, session.csrf])[:12]
        event = dict(id=str(uuid5(UUID(p["run"]), cmd.company)), company=cmd.company,
                     revision=cmd.revision, source=p["source"], persona=persona, recipient=row["recipient"],
                     rules=p["rules"], messages=messages, status=status, issues=issues, stats=stats,
                     decision=cmd.action, actor=actor, comment=cmd.comment, content_version=version,
                     reviewed_at=datetime.now(timezone.utc).isoformat() if reviewed else None)
        event["approval"] = signature(event) if status == APPROVED else None
        session.verify(cmd.revision)
        storage.append(db, cmd, digest, event)
        return cmd.version + 1


async def execute(session, cmd, client, loader=portfolio.load):
    session.verify(cmd.revision)
    p = await asyncio.to_thread(loader, session)
    digest = row_digest(cmd.model_dump())
    row, previous, replay = await asyncio.to_thread(prepare, p, session, cmd, digest)
    if replay:
        return replay
    old = previous["messages"] if previous else None
    stats = dict(requests=0)
    if cmd.action == "generate":
        messages, stats = await compose(client, row, session.campaign.persona, cmd.version+1,
                                        cmd.step, old, cmd.offline)
    else:
        messages = old.copy()
        if cmd.action in ("edit", "translate", "validate", "mode"):
            need(cmd.step is not None, "Select a step.")
            record = company_record(p, cmd.company)
            if cmd.action == "mode":
                for i, message in enumerate(old):
                    if message["channel"] == old[cmd.step]["channel"]:
                        messages[i] = bilingual.finish(record, session.campaign.persona, i,
                            dict(message, language_mode=cmd.language_mode, translation_revision=cmd.version+1))
            elif cmd.action=="translate" and cmd.proposal:
                proposal=getattr(session,"translation",None)
                msg=old[cmd.step]
                need(p.get("local_practice") and proposal and cmd.replace_translation and
                     proposal[:-1]==(cmd.proposal,cmd.company,cmd.version,cmd.revision,cmd.step,cmd.language)
                     and msg["translation_revision"]==cmd.translation_revision and msg["stale"]!=cmd.language)
                dst="de" if cmd.language=="en" else "en"
                translation=proposal[-1]
                updated=dict(msg,stale="",translation_revision=cmd.version+1,origin="Local translation · review required",
                             reason="Check translation and facts",model="qwen3:4b",selection=None,decision="")
                updated["body_"+dst]=translation["body"]
                updated["subject_"+dst]=translation["subject"]
                messages[cmd.step]=bilingual.finish(record,session.campaign.persona,cmd.step,updated)
            else:
                messages[cmd.step] = bilingual.revise(record, session.campaign.persona, cmd.step, old[cmd.step], cmd)
    if p.get("local_practice"):
        if cmd.action=="edit" and messages[cmd.step].get("edit_kind")=="Review required":
            from .practice import private_copy
            private_copy(cmd.subject,cmd.body,row,p["records"])
        if old and cmd.action in {"generate","edit","translate"} and all(
            all(a[k]==b[k] for k in ("body_en","body_de","subject_en","subject_de")) for a,b in zip(old,messages)):
            raise Problem(409,"same","No different wording. Saved version unchanged. Try another step or edit manually.")
    fresh = await asyncio.to_thread(loader, session)
    return await asyncio.to_thread(commit, fresh, session, cmd, digest, messages, stats)
