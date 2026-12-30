"""No credentials, provider operations or real-world subjects."""
import csv
import hashlib
import json
from datetime import date,timedelta
from uuid import uuid4

import pytest

from app.research import lead_facts,lead_permit,lead_rank,lead_worker
from tools.lead_demo import records
from app.research.provider import Gap


def config(**extra):
    return lead_permit.Config(**dict(dict(city="Bremen",persona="Office Manager",commercial=True,provider="fixture",
        grant_id=str(uuid4()),target=4,pool_limit=10),**extra))


def subject(i=0):
    r=records("Bremen")[i]
    return dict(id=r["url"].split("/")[2],domain=r["url"].split("/")[2],name=r["title"].split(" Standort")[0],
                seeds=[r],ceiling=5,legal=r["title"].split(" Standort")[0])


def test_conflicting_estimate_retained():
    p=subject()
    page=p["seeds"][0]
    page["text"]=page["text"].replace("135","knapp 135")
    p["prior"]=dict(workforce=lead_facts.fact("135–155","Conflicting",page,"prior range",lower=135,upper=155))
    d=lead_facts.analyze(p,config())
    assert d["fields"]["workforce"]["status"]=="Conflicting"
    assert d["observations"]["workforce"][-1]["status"]=="Supported estimate"
    assert not lead_rank.project(p,d,config())["eligible"]


@pytest.mark.parametrize("balance,unresolved,floor,passes",[
    (100,0,100,False),(101,0,100,True),(101,1,100,False),(749,0,749,False),
    (749,3,100,True),(120,0,99,False),(None,0,100,False)])
def test_reserve(balance,unresolved,floor,passes):
    assert lead_permit.can_spend_one(balance,unresolved,floor)==passes


def test_restricted_config_and_tight_discovery():
    for kwargs in (dict(limit=1),dict(provider="tavily",limit=650),dict(provider="tavily"),
                   dict(target=11),dict(minimum=49),dict(minimum=110,maximum=80)):
        with pytest.raises(ValueError):
            config(**kwargs)
    cfg=config(limit=36,provider="tavily",target=5,pool_limit=5,city="München")
    queries=list(lead_worker.terms(cfg))
    assert len(queries)==9 and len(set(queries))==len(queries)
    assert 'München' in queries[0] and 'Munich' in queries[1]
    assert len(list(lead_worker.terms(config(limit=1,provider="tavily"))))==1


def test_csv_parity_and_injection():
    rows=[]
    for i,unsafe in enumerate(("\u200e ＝2+1"," @X","\t+3","=A1")):
        p=subject(i)
        row=lead_rank.project(p,lead_facts.analyze(p,config()),config())
        row["company"]=unsafe
        rows.append(row)
    assert [r["id"] for r in lead_rank.rank(rows.copy())]==[r["id"] for r in lead_rank.rank(rows[::-1])]
    exported=list(csv.DictReader(lead_rank.export(rows).decode("utf-8-sig").splitlines()))
    assert all(r["company"].startswith("'") for r in exported)
    assert len(lead_rank.select(rows,"complete"))==2
    assert len(lead_rank.select(rows,"inventory",facet="signal"))==2
    assert len(lead_rank.select(rows,"ranked","X",facet="missing"))==1
    assert sum(map(int,[r["current_signals"] for r in exported]))==2
    assert all(json.loads(r["score_references"]) for r in exported)


def test_handoff_matches_exact_address_alias():
    from app.outreach import portfolio
    p=subject()
    cfg=config(city="Nürnberg")
    p["seeds"]=[records("Nuremberg")[0]]
    d=lead_facts.analyze(p,cfg)
    d["fields"]["address"]["city"]="Nürnberg"
    row=lead_rank.project(p,d,cfg)
    data=lead_rank.handoff(lead_rank.rank([row]),cfg)[0]
    assert data["city"]=="Nuremberg"
    assert not portfolio.brief(data,cfg.city)["blockers"]
    assert portfolio.brief(data,"Bremen")["blockers"]


def test_size_exclusions_follow_in_range_employers():
    cfg=config()
    rows=[lead_rank.project(p,lead_facts.analyze(p,cfg),cfg) for p in (subject(0),subject(3))]
    rows[0]["score"]=10
    assert lead_rank.rank(rows)[-1]["stage"]=="Outside size"


def test_avoid_draining_allowance_on_discovery_urls():
    p=subject()
    page=p["seeds"][0]
    p["seeds"]=[dict(page,source="search",url=page["url"]+str(n)) for n in range(24)]
    provider=lead_worker.Recorded([])
    lead_worker.enrich(p,config(),{},provider)
    assert provider.calls.count("extract")==1 and "search" in provider.calls
    assert len(provider.calls)<=p["ceiling"]


def test_regional_site_estimate_requires_full_attribution():
    p=subject()
    item=p["seeds"][0]
    extra=dict(item,url="https://region-probe.de/employers",title="Regional employer profile",
               text="Wolkenprobe GmbH beschäftigt am Standort Bremen 135 Mitarbeitende.",published=date.today().isoformat())
    p["seeds"]=[extra]
    def field():
        return lead_facts.analyze(p,config())["fields"]["workforce"]
    assert field()["status"]=="Supported estimate" and field()["lower"]==135
    extra["text"]=extra["text"].replace("Wolkenprobe GmbH","Fremdlicht AG")
    assert field()["status"]=="Unknown"
    extra["text"]="Wolkenprobe GmbH beschäftigt am Standort Bremen weltweit 135 Mitarbeitende."
    assert field()["status"]=="Unknown"


def test_approved_focus_and_enrichment_ceiling():
    cfg=config(limit=25,provider="tavily")
    p=subject(1)
    p.update(hold=True,legacy_rank=1,ceiling=5)
    workspace=uuid4()
    raw=lead_worker.focus_bytes(cfg,workspace,[p])
    digest=hashlib.sha256(raw).hexdigest()
    assert lead_worker.focus_pool(cfg,workspace,raw,digest)==[p]
    for ws,body,c in [(uuid4(),raw,cfg),(workspace,raw+b" ",cfg),(workspace,raw,cfg.model_copy(update={"city":"Hamburg"}))]:
        with pytest.raises(Gap):
            lead_worker.focus_pool(c,ws,body,digest)
    # Reuse the captured extract. Two language searches may try to find the one missing field.
    recorded=lead_worker.Recorded(p["seeds"])
    report=lead_worker.enrich(p,config(),{},recorded)
    assert recorded.calls==["search","search"]
    assert report["attempted"]==["canteen · DE","canteen · EN"]
    assert not report["errors"]
    p.update(ceiling=1)
    limited=lead_worker.Recorded([])
    lead_worker.enrich(p,config(),{},limited)
    assert not limited.calls


def test_no_repeat_batch_or_unbound_approval():
    cfg=config()
    p=subject()
    provider=lead_worker.Recorded(p["seeds"])
    p.update(legal=None,seeds=[dict(p["seeds"][0],source="search")]*4)
    d=lead_worker.enrich(p,cfg,{},provider)
    assert provider.calls==["extract"]
    candidate=lead_rank.project(p,d,cfg)
    assert candidate["complete"] and not candidate["eligible"]
    assert not lead_rank.project(p,d,cfg,date.today()+timedelta(days=370))["current"]
