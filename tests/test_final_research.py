"""Synthetic commercial regressions. Real material remains in the private replay."""
import datetime as dt
import pytest
from app.research import workplace_pages as pub, commercial_reading as cr

@pytest.mark.parametrize("s,expected",[
    ("3 270¹",3270),("3\u00a0270",3270),("3.270*",3270),("3,270",3270),
    ("3 2701",3270),("2 904 1",2904),("rund 800",800),("ca. 850",850),
    ("knapp 2.000",2000),("mehr als 250",250),("approximately 800",800),("über 100",100),
])
def test_workforce_numbers(s,expected):
    obs=cr.numbers("In Nürnberg arbeiten "+s+" Beschäftigte.")
    assert len(obs)==1 and obs[0]["number"]==expected

def test_bounds():
    assert cr.numbers("zwischen 100 und 150 Beschäftigte")[0]["upper"]==150
    assert cr.numbers("50–100 Beschäftigte")[0]["lower"]==50
    assert cr.numbers("more than 100 colleagues")[0]["upper"] is None
    assert not cr.numbers("Bericht 2025 Mitarbeiter. Hausnummer 15, 90429 Nürnberg. Im Jahr 2024 Mitarbeiter.")

@pytest.mark.parametrize("url",["http://example.com/","https://127.0.0.1/","https://example.com@evil.com/",
    "https://example.com:81/foo","https://example.com/%252e%252e/priv","https://example.com/?token=ab",
    "https://example.com/login","https://example.com.evil.de/","https://www.linkedin.com/in/a"])
def test_public_destination(url):
    assert not pub.approved(url,{"example.com"})

def test_robots_and_pinning(monkeypatch):
    assert pub.approved("https://example.com/team/",{"example.com"})
    monkeypatch.setattr(pub.socket,"getaddrinfo",lambda *a,**kw:[(0,0,0,"",("127.0.0.1",443))])
    with pytest.raises(ValueError):pub.public_ip("example.com")
    assert not pub.robots("User-agent: *\nDisallow: /jobs\n","https://example.com/jobs")
    assert not pub.robots("User-agent: *\nDisallow: /*private*","https://example.com/news/private")

TODAY=dt.date(2026,12,30)

def document(s,**more):
    return dict(text=s,title="Garten GmbH",url="https://example.com/unternehmen/",published=None,retrieved=TODAY.isoformat(),**more)

def test_scope_and_dates():
    assert cr.workforce_scope("in Nürnberg und Potsdam arbeiten 500 Mitarbeiter","Nürnberg").startswith("Regional")
    assert cr.workforce_scope("am Standort Nürnberg 180 FTE","Nürnberg").startswith("Full-time")
    assert cr.workforce_scope("Platz für 200 Mitarbeiter am Standort Nürnberg","Nürnberg")=="Building capacity"
    p=document("Am Standort Nürnberg sind knapp 3 270 1 MitarbeiterInnen beschäftigt. 1 Stand: 31.12.2024, incl. Leiharbeiter")
    v=next(cr.staffing(p,"Nürnberg",TODAY))
    assert v["temporary"] and v["historical"] and v["observation_date"]=="2024-12-31"
    assert cr.combine([v])["status"]=="Unknown"
    w=next(cr.staffing(document("Hier arbeiten am Standort Nürnberg rund 800 Mitarbeiter."),"Nürnberg",TODAY))
    v=dict(w,url="https://example.com/team",lower=850,upper=850)
    assert cr.combine([w,v])["value"]=="≈800–850"
    assert cr.combine([w,dict(v,upper=1500)])["status"]=="Conflicting"

def test_attribution():
    for s in ["Ihr Kontakt CEO","Herr Michael CEO","Geschäftsführer: Paul Maier von Tochter GmbH",
              "Büro Nürnberg • Julia Test, Standortleiterin München", "Julia Test, Head of HR bei Tochter GmbH"]:
        assert not list(cr.professional(document(s),"Nürnberg",TODAY,"Garten GmbH"))
    assert next(cr.professional(document("Julia Test, Head of HR"),"Nürnberg",TODAY,"Garten GmbH"))["kind"]=="Functional professional"

def test_lunch():
    assert cr.meal_kind("Küche","Küche und Zuschuss zum Ticket")==["Kitchen"]
    assert cr.meal_kind("Lunch Lounge","täglich in der Lunch Lounge")==["Shared lunch routine"]
    assert cr.meal_kind("Mittagessen","am ersten Tag Mittagessen")==["Occasional meal"]
    assert {v["value"] for v in cr.meals(document("In Nürnberg haben wir eine bezuschusste Kantine."),"Nürnberg",TODAY)}=={"Confirmed canteen","Subsidy"}
    assert not list(cr.meals(document("In München haben wir eine bezuschusste Kantine."),"Nürnberg",TODAY))

def test_job_and_event_direction():
    job=dict(title="HR Manager (m/w/d)",employer="Garten GmbH",datePosted="2026-12-01")
    q=document("In Nürnberg wird ein HR Manager (m/w/d) gesucht. Jetzt bewerben.",job_metadata=[job])
    assert next(cr.vacancy(q,"Nürnberg",TODAY,"Garten GmbH"))["age_days"]==29
    assert not list(cr.vacancy(q,"Nürnberg",TODAY,"Tochter GmbH"))
    job["validThrough"]="2026-12-20"
    assert not list(cr.vacancy(q,"Nürnberg",TODAY,"Garten GmbH"))
    p=document("2026-08-03 Wir ziehen von Nürnberg nach Bremen.")
    assert next(cr.events(p,"Nürnberg","Brunnenweg 7, Nürnberg",TODAY))["direction"]=="negative"
    assert not any(v["direction"]=="negative" for v in cr.events(p,"Bremen","Am Markt, Bremen",TODAY))

def test_wildcard_exclusions():
    assert pub.robots("User-agent: *\nDisallow: /*private*","https://example.com/benefits")
    assert not pub.robots("User-agent: *\nDisallow: /*private*","https://example.com/ab/private/test")

def test_payroll_split_and_directory():
    q=document("Umwelterklärung Stand: 11.05.2026 • Standort|Teststraße 5| • |Mitarbeitende AA Mitarbeitende BB|190 (Garten GmbH) 50 (Garten Bau GmbH)")
    values=list(cr.site_tables(q,"Nürnberg",TODAY,"Garten GmbH","Teststraße 5, 90429 Nürnberg"))
    assert [v["lower"] for v in values]==[190]
    assert not list(cr.site_tables(q,"Nürnberg",TODAY,"Garten SE","Teststraße 5, 90429 Nürnberg"))
    assert not list(cr.site_tables(q,"Nürnberg",TODAY,"Garten GmbH","Teststraße 51, 90429 Nürnberg"))
    q=document("Garten GmbH 210 Beschäftigte (Standort) Straße Teststr. 5 PLZ / Ort 90429 Nürnberg")
    assert next(cr.site_tables(q,"Nürnberg",TODAY,"Garten GmbH","Teststraße 5, 90429 Nürnberg"))["lower"]==210
    assert not list(cr.site_tables(q,"Nürnberg",TODAY,"Garten GmbH","Teststraße 5, 90428 Nürnberg"))

def test_separate_limit_and_reservations():
    from tools.focused_order import capacity,Gap
    import copy
    info=dict(account=dict(current_plan="Researcher",plan_limit=1000,plan_usage=749,paygo_usage=0,paygo_limit=None),
              key=dict(usage=746,limit=None))
    assert capacity(info,0,0)["safe"]==209
    assert capacity(info,80,80)["safe"]==129
    assert capacity(info,80,80)["available"]==0
    for k,v in [("plan_usage",500),("paygo_usage",1),("auto_topup",True),("plan_usage",751),("paygo_limit",50)]:
        q=copy.deepcopy(info)
        q["account"][k]=v
        with pytest.raises(Gap):capacity(q,0,0)
    for h,s in [(1,0),(81,81),(0,1)]:
        with pytest.raises(Gap):capacity(info,h,s)
    info["key"]["limit"]=853
    assert capacity(info,0,0)["available"]==7

def test_scope_after_number_and_old_address():
    assert cr.workforce_scope("100 Mitarbeiter in Nürnberg und Schwandorf sowie weitere","Nürnberg").startswith("Regional")
    assert cr.workforce_scope("Wir sind an acht Standorten in Nürnberg und weiteren Orten mit 300 Mitarbeitern vertreten","Nürnberg").startswith("Regional")
    p=document("2026-03-01 In Nürnberg wurde unser Büro in Fürth geschlossen.")
    assert not list(cr.events(p,"Nürnberg","Hof 1, Nürnberg",TODAY))
    assert next(cr.events(p,"Fürth","Hof 1, Fürth",TODAY))["direction"]=="negative"

def test_role_wrong_payroll():
    for text in ["Tochter Beteiligungs GmbH • Geschäftsführer: Arthur Becker • Sitz Nürnberg",
                 "Office Assistant Office Manager","Unser Team • Sales Poland Managing Director",
                 "Garten GmbH • Isa Beispiel Personalleiterin A small river named Duden flows by their place."]:
        assert not list(cr.professional(document(text),"Nürnberg",TODAY,"Garten GmbH"))

def test_recovery_holds_and_no_repeat(tmp_path):
    from tools.focused_order import read_ticket,Gap,request_for
    (tmp_path/"Hold-000.json").write_text("{}")
    with pytest.raises(Gap):read_ticket(tmp_path,0)
    with pytest.raises(Gap):request_for("user@company.de","staff","Nürnberg")
    with pytest.raises(Gap):request_for("example.org","unknown","Nürnberg")

def test_single_site_requires_evidence():
    assert cr.workforce_scope("Wir haben 300 Mitarbeiter in Deutschland","Nürnberg")=="Organization"
    assert cr.workforce_scope("An unserem einzigen Standort Nürnberg arbeiten 300 Mitarbeiter","Nürnberg")=="Single-site estimate"
    assert cr.workforce_scope("Am Standort Nürnberg sind 125 Mitarbeiter regelmäßig vor Ort","Nürnberg")=="Regular attendance"

@pytest.mark.parametrize("ip",["::1","64:ff9b::a00:1","192.0.2.3","::ffff:10.0.0.1","224.2.2.2"])
def test_nonpublic_and_transition_addresses(monkeypatch,ip):
    monkeypatch.setattr(pub.socket,"getaddrinfo",lambda *a,**kw:[(0,0,0,"",(ip,443))])
    with pytest.raises(ValueError):pub.public_ip("example.com")

def test_priority_independent_of_presentation():
    from app.research import commercial as cm
    f={k:cr.facts.fact() for k in cm.FIELDS}
    def item(value,**more):
        return dict(value=value,ref="example",url="https://example.com",status="Verified",**more)
    f.update(address=item("Weg 7"),website=item("Site"),industry=item("Software"),buyer=item("Office",kind="Local management"))
    p,trace,_=cm.score(f,[],[],"City",50)
    assert p["workforce"]==0 and p["lunch"]==0 and p["buyer"]==10
    f.update(workforce=item("≈100",lower=100,upper=100),canteen=item("Confirmed canteen"))
    before=cm.score(f,[],[],"City",50)
    assert before==cm.score(dict(reversed(list(f.items()))),[],[],"City",50)
    assert sum(before[0].values())==sum(x["points"] for x in before[1])<=35
    assert before[2]

def test_version_and_reference_binding():
    from app.research import commercial as cm
    s=dict(run="x",observed="2025-02-01",decisions=dict(stale=dict(action="accept",note="")))
    c=dict(s,suggestions=dict(stale=dict(identity="example.com",ref="x",field="buyer",value="Test")))
    for run in ("x","wrong"):
        with pytest.raises(ValueError):cm.validated(s,c,run)
