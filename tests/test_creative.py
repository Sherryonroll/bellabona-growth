"""Synthetic fixtures only. No databases, providers or real briefs."""
from uuid import uuid4

import pytest
import asyncio
import httpx

from app.campaign import Session
from app.core import Problem
from app.creative import catalog
from app.creative.catalog import Batch, Brief, prepare
from app.creative.worker import verify
from app.main import create_app


@pytest.fixture(autouse=True)
def synthetic_assets(monkeypatch, tmp_path):
    # Unit tests work in a clean checkout without the private concept kit.
    fixture = tmp_path / "fixture.bin"
    fixture.write_bytes(b"synthetic stand-in")
    monkeypatch.setattr(catalog, "PINNED", {fixture.name: catalog.digest(fixture.read_bytes())})
    monkeypatch.setattr(catalog, "ASSETS", [fixture])


def test_changed_pinned_artwork():
    catalog.ASSETS[0].write_bytes(b"replaced")
    with pytest.raises(Problem, match="Missing or changed"):
        catalog.sources()


def sample(**edits):
    return Brief(**(dict(id="TST-41-S",city="Nürnberg",persona="Finance Manager",
                 angle="The budget lever",hook="Wie planen wir den Dienstag?",format="Static",
                 placement="LinkedIn feed",cta="Lunchbudget berechnen")|edits))


def batch(*items):
    return Batch(key=uuid4(),items=items)


def test_pilot_version_and_utm():
    base = sample()
    snapshots = [prepare([base],batch(b))[0] for b in
                 (base,sample(persona="Office Manager"),sample(city="Hamburg"),sample(hook="Was kostet der Dienstag?"))]
    assert len({i["revision"] for i in snapshots}) == 4
    assert snapshots[1]["mapped_persona"]=="Office Manager"
    assert snapshots[1]["original_persona"]=="Finance Manager"
    assert "NUE" not in snapshots[2]["destination"] and "HAM-" in snapshots[2]["destination"]
    assert prepare([base],batch(base))[0]==snapshots[0]


@pytest.mark.parametrize("edits",[
    dict(hook="Schon in Nürnberg?",city="Hamburg"),dict(hook="Schon in Nuernberg?",city="Berlin"),
    dict(hook="Liefern wir heute?"),dict(hook="Garantiert die günstigste Lösung?"),
    dict(hook="Ein perfektes Angebot?"),dict(hook="=cmd"), dict(hook="Gratis!"),
    dict(hook="Wer mag <html>?"),dict(hook="Wie viele "+("W"*47)+"?"),
    dict(id="TST-43-S"),dict(placement="file:///C:/Windows"),dict(cta="https://invalid.test"),
    dict(format="Video"),dict(persona="Person"),dict(city="../bad"),
])
def test_hold(edits):
    with pytest.raises(Problem):
        prepare([sample()],batch(sample(**edits)))


@pytest.mark.parametrize("hook",["So are you hungeryy","Lunch just left the group chat.",
    "Who invited the spreadsheet to lunch?", "Warum essen wir am Schreibtisch?",
    "Snack attack", "A colleague’s spare chair", "Noch eine große Pause fürs Büro!"])
def test_freeform(hook):
    original=sample(angle="Accidental lunch coordinator",format="Carousel",id="TST-41-C")
    result=prepare([original],batch(original.model_copy(update={"hook":hook})))[0]
    assert result["hook"]==hook and result["story"]!="resignation"


def test_duplicates():
    with pytest.raises(Problem):
        prepare([sample()],batch(sample(),sample()))


def test_assets_missing(monkeypatch,tmp_path):
    monkeypatch.setattr(catalog,"ASSETS",[tmp_path/"missing"])
    with pytest.raises(Problem):
        prepare([sample()],batch(sample()))


def test_incomplete_or_duplicate(tmp_path):
    data = b"\x89PNG\r\n\x1a\n"+bytes(8)+(1080).to_bytes(4)*2+bytes(6000)
    for name in ("proof.jpg","1.png","2.png","3.png"):
        (tmp_path/name).write_bytes(data+name.encode())
    with pytest.raises(ValueError):
        verify(tmp_path,"Carousel")
    (tmp_path/"4.png").write_bytes((tmp_path/"1.png").read_bytes())
    with pytest.raises(ValueError):
        verify(tmp_path,"Carousel")


def test_locked_and_cross_workspace():
    class Fake:
        workspace=uuid4()
        briefs=[]
        def recent(self):
            return []
    app=create_app(creative=Fake())
    async def exercise():
        transport=httpx.ASGITransport(app=app,client=("127.0.0.1",1234))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as client:
            url="/api/v1/creative"
            assert (await client.get(url)).status_code==401
            app.state.access.sessions["fixture"]=Session()
            client.cookies.set("growth_session","fixture")
            for path in ("","/"+str(uuid4())+"/review.zip","/"+str(uuid4())+"/0/1.png"):
                assert (await client.get(url+path)).status_code==403
            app.state.access.sessions["fixture"].workspace=Fake.workspace.hex
            assert (await client.get(url)).status_code==200
            assert (await client.post(url,json={})).status_code==403
            assert (await client.get("/static/creative/1.png")).status_code==404
    asyncio.run(exercise())


@pytest.mark.parametrize("line",[
    "We give this five stars", "Fünf Sterne für Bella&Bona", "Rated five out of five",
    "“Lunch changed everything.” — Someone", "Wir lieben Bella&Bona", "Bei uns die Nummer eins!",
    "Unsere Firma spart garantiert", "Free delivery in Hamburg", "We use Bella&Bona", "Lieferung jeden Tag",
    "Our team loves this", "Wir bestellen jeden Tag", "They doubled our sales",
    "Unlimited free lunches", "Hundert zufriedene Gäste", "ACME recommends this", "www.example.com",
    "Bella&Bona ist Marktführer", "Ja! — ACME GmbH", "<img src=x>", "Always available",
    "Visit example.org", "office@example.org", "Try +49 1234 567", "A\u202ed", "Sofort überall erhältlich!"
])
def test_claims_and_unsafe_copy_held(line):
    with pytest.raises(Problem):
        prepare([sample()],batch(sample(hook=line)))


def test_same_source_three_formats_and_replay():
    refs=[sample(id="TST-41-"+fmt[0],format=fmt,placement=channel,hook_en="Any plans?")
          for fmt,channel in catalog.PLACEMENTS.items()]
    payload=batch(*(refs[0].model_copy(update=dict(format=r.format,placement=r.placement,
        language="en-GB",hook="So, are you hungry?",variation=1)) for r in refs))
    result=prepare(refs,payload)
    assert prepare(refs,payload)==result
    assert {r["creative_id"] for r in result}=={"NUE-41-S","NUE-41-C","NUE-41-V"}
    assert {r["story"] for r in result}=={"table"}
    assert all(r["id"]==refs[0].id and r["cta"]=="Calculate lunch budget" for r in result)
    assert len({r["revision"] for r in result})==3
    with pytest.raises(Problem):
        prepare(refs,batch(payload.items[0],refs[1]))


def test_full_campaign_and_subset():
    refs=[sample(id=f"TST-{i:02}-{fmt[0]}",angle=angle,format=fmt,placement=channel,
                 hook_en="Lunch in Nuremberg?",seconds=16 if fmt=="Video" else 0)
          for i,angle in enumerate(catalog.STORIES) for fmt,channel in catalog.PLACEMENTS.items()]
    data=prepare(refs,Batch(key=uuid4(),campaign=True,language="en-GB",city="Hamburg",food_only=True))
    assert len(data)==30 and len({r["story"] for r in data})==10
    assert all(r["hook"]=="Lunch in Hamburg?" and r["food_only"] for r in data)
    assert all("diners" not in r["disclosure"] for r in data)
    for ids in (["TST-00-C"]*2,["missing"]):
        with pytest.raises(Problem):
            prepare(refs,Batch(key=uuid4(),selection=ids))
    assert len(prepare(refs,Batch(key=uuid4(),selection=["TST-00-C","TST-01-V"])))==2
    with pytest.raises(Problem):
        prepare(refs,Batch(key=uuid4(),campaign=True,items=refs[:1]))


def test_hold_numerical_contradiction():
    base=sample(hook="Wie werden aus 3 € plötzlich 576 €?")
    with pytest.raises(Problem):
        prepare([base],batch(base.model_copy(update={"people":145})))


def test_revised_presets_preserve_source_and_allow_custom_hook():
    ref=sample(id="NUE-03-S",angle="Accidental lunch coordinator",hook="Wer hat mich zur Speisekarte gemacht?",
               hook_en="Who put me in charge of the menu?")
    default=prepare([ref],Batch(key=uuid4(),campaign=True))[0]
    assert default["hook"]=="Wer hat mich zum Bestellservice gemacht?"
    assert default["source_brief"]["hook"]==ref.hook and default["story"]=="orders"
    assert prepare([ref],batch(ref))[0]["hook"]==ref.hook
    custom=ref.model_copy(update={"hook":"Die Liste macht Pause!"})
    assert prepare([ref],batch(custom))[0]["hook"]==custom.hook


def test_planner_hook_changes_with_inputs_and_rejects_stale_values():
    ref=sample(id="NUE-06-S",hook="Was kostet ein gemeinsamer Dienstag?")
    assert prepare([ref],Batch(key=uuid4(),campaign=True))[0]["hook"]=="48 Essen. Wie viel gebt ihr dazu?"
    for language,hook in [("de-DE","33 Essen. Wie viel gebt ihr dazu?"),
                          ("en-GB","33 meals. How much will you contribute?")]:
        updated=ref.model_copy(update=dict(people=65,rate=50,cents=250,hook=hook,language=language))
        item=prepare([ref],batch(updated))[0]
        assert item["hook"]==hook and item["story"]=="budget"
        assert item["example"]==dict(meals=33,day=8250,four=33000,high=39000,delta=6000)
        with pytest.raises(Problem):
            prepare([ref],batch(updated.model_copy(update={"people":120})))
        with pytest.raises(Problem):
            prepare([ref],batch(updated.model_copy(update={"story":"table"})))
    manual=ref.model_copy(update={"hook":"Wie groß ist unser Budget?","people":90})
    assert prepare([ref],batch(manual))[0]["hook"]==manual.hook
