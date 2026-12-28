"""Run with python -m tests.outreach_db. Synthetic staging DB only, no research access."""
import asyncio
import os
from copy import deepcopy
from uuid import uuid4

from app.campaign import Change, Session
from app.core import Problem
from app.outreach import storage, studio
from tests.outreach_fixture import fixture


async def run():
    os.environ["BB_STUDIO_STAGE"] = "1"
    if storage.database() != "bb_s5_stage":
        raise RuntimeError("Stage required")
    p = fixture()
    session = Session(workspace=p["workspace"])

    def cmd(i=0, action="generate", **updates):
        row = studio.read(p,session)["records"][i]
        return studio.Command(key=uuid4().hex, revision=session.campaign.revision, source=p["source"],
                              action=action, company=row["id"], version=row["version"], offline=True, **updates)

    async def execute(body):
        return await studio.execute(session,body,None,lambda s:p)

    async def blocked(body):
        try:
            await execute(body)
        except Problem as ex:
            assert ex.status==409
            return
        raise AssertionError("Expected conflict")

    def get():
        return studio.read(p,session)["records"][0]

    original = cmd()
    assert await asyncio.gather(execute(original), execute(original)) == [1,1]
    await blocked(original.model_copy(update={"comment":"modified replay"}))
    assert get()["version"]==1
    print("Atomic replay and altered-key conflict passed")
    for args in (dict(workspace=str(uuid4())),dict(run=str(uuid4()))):
        with storage.tx(dict(p,**args)) as db:
            assert not storage.records(db)
    with storage.tx(p) as db:
        assert db.execute("select not has_table_privilege('events','delete,update') limited").fetchone()["limited"]
    print("Cross-workspace and run RLS, append-only grants passed")
    await execute(cmd(action="approve",comment="Checked"))
    assert get()["approval"] and get()["status"]==studio.APPROVED
    changed = deepcopy(p)
    changed["source"]="f"*64
    assert studio.read(changed,session)["records"][0]["status"]=="Superseded"
    await blocked(cmd(action="approve").model_copy(update={"source":"0"*64}))
    old = get()["messages"]
    edit = cmd(action="edit",step=0,translation_revision=old[0]["translation_revision"],subject=old[0]["subject_de"],body=old[0]["body_de"]+" 1000 meals")
    other = cmd(action="edit",step=0,translation_revision=old[0]["translation_revision"],subject=old[0]["subject_de"],body="unsupported")
    race = await asyncio.gather(execute(edit),execute(other),return_exceptions=True)
    assert sum(isinstance(x,Problem) and x.status==409 for x in race)==1
    assert get()["issues"][0] and not get()["approval"]
    await blocked(cmd(action="approve"))
    await execute(cmd(step=0))
    assert get()["messages"][1:]==old[1:] and not any(get()["issues"])
    await execute(cmd(action="request",comment="New copy"))
    await blocked(cmd(action="approve"))
    await execute(cmd())
    await execute(cmd(action="reject"))
    await blocked(cmd(action="approve"))
    await execute(cmd())
    await execute(cmd(action="approve"))
    print("Approval binding, conflicting edits, evidence, comments, rejection and regeneration passed")
    before = get()
    try:
        with storage.tx(p) as db:
            storage.append(db,cmd(),"rollback",{})
            raise RuntimeError("Injected interruption")
    except RuntimeError as err:
        assert str(err) == "Injected interruption"
        pass
    assert get()==before
    stale = cmd()
    session.update(Change(city="Nuremberg",persona="Finance / CFO",revision=stale.revision))
    await blocked(stale)
    assert get()["status"]=="Superseded"
    await execute(cmd())
    assert get()["messages"]!=before["messages"]
    session.update(Change(city="Nuremberg",persona="Office Manager",revision=session.campaign.revision))
    assert not get()["approval"] and get()["messages"]==before["messages"]
    await execute(cmd(2))
    await blocked(cmd(2,"approve"))
    assert studio.read(p,session)["records"][2]["status"]=="Research hold"
    print("Rollback, persona switch, stale client, held approval denied")
    # Simulate closing a batch after two commits, then a new process reading its checkpoints.
    session = Session(workspace=p["workspace"])
    for i,r in enumerate(studio.read(p,session)["records"]):
        if not r["messages"]:
            await execute(cmd(i))
    rows = studio.read(p,session)["records"]
    assert sum(len(r["messages"]) for r in rows)==60 and rows[0]["version"]==before["version"]+1
    assert len(studio.read(p,session,rows[0]["id"]))==before["version"]+1
    print("Interrupted batch resume, 60 messages and version history passed")
    await execute(cmd(action="approve"))
    await execute(cmd(action="mode",step=0,language_mode="en"))
    assert not get()["approval"] and all(m["body"]==m["body_en"] for m in get()["messages"][:3])
    await execute(cmd(action="approve"))
    m = get()["messages"][0]
    await execute(cmd(action="edit",step=0,language="en",translation_revision=m["translation_revision"],
                      subject=m["subject_en"],body=m["body_en"].replace("Hello,", "Good morning,")))
    assert not get()["approval"] and get()["messages"][0]["stale"] == "de"
    await blocked(cmd(action="approve"))
    await blocked(cmd(action="validate",step=0,translation_revision=m["translation_revision"]))
    m = get()["messages"][0]
    await execute(cmd(action="validate",step=0,translation_revision=m["translation_revision"]))
    await execute(cmd(action="approve"))
    m = get()["messages"][0]
    await execute(cmd(action="edit",step=0,language="de",translation_revision=m["translation_revision"],
                      subject=m["subject_de"],body=m["body_de"].replace("Guten Tag,", "Guten Morgen,")))
    assert not get()["approval"]
    m = get()["messages"][0]
    await blocked(cmd(action="translate",step=0,translation_revision=m["translation_revision"]))
    await execute(cmd(action="translate",step=0,translation_revision=m["translation_revision"],replace_translation=True))
    assert get()["messages"][0]["body_de"] == m["body_de"] and not any(get()["issues"])
    await execute(cmd(action="mode",step=3,language_mode="en"))
    await blocked(cmd(action="mode",step=3,language_mode="both"))
    await execute(cmd(action="approve"))
    m = get()["messages"][0]
    await execute(cmd(action="edit",step=0,language="en",translation_revision=m["translation_revision"],
                      subject=m["subject_en"],body=m["body_en"]+" You have 500 employees."))
    await blocked(cmd(action="approve"))
    await blocked(cmd(action="translate",step=0,language="en",translation_revision=get()["version"],replace_translation=True))
    print("Bilingual edit, revision conflicts, source retention, modes, validation and English claim denial passed")


if __name__=="__main__":
    asyncio.run(run())
