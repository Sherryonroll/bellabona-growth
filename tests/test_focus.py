import pytest
from app.research import focus
from app.research.provider import Gap
from tests.test_commercial import config


def gate():
    return dict(targets=[dict(employer=f"Testlicht {i}") for i in range(6)],
                stage=1,closed=False,requests=[],direct=[],decision=None)


def test_imprint_street_variants():
    from app.research.evidence import extract
    for street in ("Fiktivstr. 9","Heller Str. 7-11"):
        profile=dict(name="Testlicht GmbH",id="testlicht.de",seeds=[])
        text="Impressum • Testlicht GmbH"+("" if street.startswith("Fiktiv") else " • ")+street+" • 90411 Nürnberg"
        row=dict(url="https://testlicht.de/impressum",title="Impressum",source="extract",
                 text=text,published=None,retrieved="2026-12-28T00:00:00+00:00")
        claims=extract(profile,row,config())
        assert [x["street"] for x in claims if x["field"]=="address"]==[street]


def test_office_and_group_headings_are_not_people():
    from app.research import worker
    r=dict(url="https://testlicht.de/ueber-uns",title="Management",source="extract",
           text="Management • Alex Beispiel • Managing Director Testlicht Group • Managing Director Office Paris",
           published=None,retrieved="2026-12-28T00:00:00+00:00")
    doc=worker.classify(dict(name="Testlicht GmbH",id="testlicht.de",seeds=[]),[r],config(),None,[])
    assert not [c for c in doc["claims"] if c.get("person") in ("Testlicht Group","Office Paris")]


def test_membership_is_not_workplace_evidence():
    from app.research import inventory
    q="Testlicht GmbH • Leipzig"
    docs={"1":dict(text=q,ref="1",url="https://liste.de/",title="Mitglieder",retrieved="2026-12-28")}
    c=dict(document="1",employer="Testlicht GmbH",excerpt=q,category="B",role="member",
           industry="IT",reason="City mention",source_type="Membership")
    assert inventory.review(docs,config("Leipzig"),set(),[c])[0]["category"]=="C"


def test_separate_enrichment_limits():
    f=gate()
    for slot in (0,4,7,True):
        with pytest.raises(Gap):
            focus.check(f,slot)
    for direct,limit in ((False,3),(True,6)):
        for slot in (1,2,3):
            for _ in range(limit):
                focus.check(f,slot,direct)
                f["direct" if direct else "requests"].append(dict(slot=slot))
            with pytest.raises(Gap):
                focus.check(f,slot,direct)
    f["stage"]=2
    with pytest.raises(Gap):
        focus.check(f,4)
    f.update(decision={"accepted":True})
    focus.check(f,4)
    f["closed"]=True
    with pytest.raises(Gap):
        focus.check(f,4)


def test_only_bound_queries_and_sources():
    f=gate()
    cfg=config("Leipzig")
    assert 'Leipzig' in focus.order(f,2,cfg,"identity",[])["query"]
    docs=[dict(url="https://testlicht.de/standort")]
    action=focus.order(f,2,cfg,[0],docs)
    f["requests"].append(dict(action,slot=2))
    for value in ([-1],[0],[1],[],[True],"arbitrary"):
        with pytest.raises(Gap):
            focus.order(f,2,cfg,value,docs)


def test_directory_total_cannot_unlock_second_stage():
    rows=[[dict(source="extract",url=f"https://test{i}.de/",text="Test GmbH Leipzig 04103 75 employees")]
          for i in range(3)]
    checks=[dict(identity_checked=True,reason="Reviewed",legal="Test GmbH",workplace="Leipzig 04103",
                 postal="04103",source=0,imprint=0,staff_source=0) for i in range(3)]
    for value in ("","75 employees"):
        checks[0]["local"]=value
        with pytest.raises(Gap):
            focus.validate_checkpoint(checks,rows)
    rows[0][0]["text"]+=" at this site"
    checks[0]["local"]="75 employees at this site"
    focus.validate_checkpoint(checks,rows)
    checks[1]["workplace"]=checks[2]["workplace"]=""
    with pytest.raises(Gap):
        focus.validate_checkpoint(checks,rows)


def test_official_origin_policy_duplicates_and_redirects():
    from app.research import public_pages as pages
    f=gate()
    base="https://testlicht.de/"
    docs=[dict(url=base+"kontakt",text="Hauptsitz Testlicht 04103 Leipzig",source="extract")]
    with pytest.raises(Gap):
        pages.plan(f,1,[dict(docs[0],url="https://list.de/")],0,-2)
    assert pages.plan(f,1,docs,0,-2)[0]==base+"robots.txt"
    f["direct"]=[dict(slot=1,url=base+"robots.txt",origin=0,policy="User-agent: *\nDisallow: /office",state="ok",
                      links=[base+"office",base+"kontakt",base+"about","https://other.de/"])]
    for i in (0,1,3):
        with pytest.raises(Gap):
            pages.plan(f,1,docs,0,i)
    assert pages.plan(f,1,docs,0,2)[0]==base+"about"
    for path in ("login","office?token=x","%2f","../test","about.pdf","/host"):
        assert not pages.allowed_url(base+path,"testlicht.de")
    f["direct"][0]["state"]="stopped"
    with pytest.raises(Gap):
        pages.plan(f,1,docs,0,2)


def test_public_network_limits(monkeypatch):
    import time
    import httpx
    from app.research import public_pages as pages
    monkeypatch.setattr(pages.socket,"getaddrinfo",lambda *a,**kw:[(0,0,0,0,("127.0.0.1",443))])
    with pytest.raises(Gap):
        pages.address("testlicht.de")
    for code,body,age in [(302,b"x",0),(401,b"x",0),(200,b"x"*(pages.MAX+1),0),(200,b"x",20)]:
        r=httpx.Response(code,headers={"content-type":"text/html"},stream=httpx.ByteStream(body))
        with pytest.raises(Gap):
            pages.read_response(r,False,time.monotonic()-age)
    p=pages.Text("https://testlicht.de/")
    p.feed('<script>secret</script><p>Text</p><a href="/about">About</a><a href="//other.de/about">Link</a>')
    assert "secret" not in p.words and p.links==["https://testlicht.de/about"]


def test_review_csv_no_campaign_substitution():
    import csv
    import io
    from app.research.exports import export
    from tests.test_commercial import fixture, view
    row=fixture()
    row["document"]["claims"]=[]
    row["document"]["briefing"]=dict(conclusion="=not a formula",next="verify",findings=[])
    data=dict(view([row]),focus=True)
    record=next(csv.DictReader(io.StringIO(export(data,"all").decode("utf-8-sig"))))
    assert not record["city"]
    assert record["website"]==row["domain_basis"]
    assert record["assessment_notes"].startswith("'=")
