"""Operational research triage. No customer score, coverage promise or lead status."""
import re
from .discovery import geography, norm, cities, DENY
from .sources import root, STAFF, MEALS
from .events import clues
from .workforce import SPELLED, SMALL

WEIGHTS={"workforce":40,"signals":30,"regional":20,"geographic":10}
COMMERCIAL={
    "workforce":['"Standort" "Anzahl der Mitarbeiter" Umwelterklärung',
                 '"am Standort" "Beschäftigte" Firmenzentrale Mitarbeiter',
                 'Nachhaltigkeitsbericht "Mitarbeitende am Standort"',
                 'Arbeitgeber "Mitarbeiter am Standort" Unternehmen'],
    "regional":['größte Arbeitgeber Beschäftigte Unternehmen Standorte IHK Arbeitgeberranking',
                'Wirtschaftsförderung Arbeitgeber Firmenverzeichnis Beschäftigte'],
    "signals":['"neues Büro" Mitarbeiter Büroeröffnung Standort Erweiterung',
               'Mitarbeiterbenefits Mittagessen Essenszuschuss Betriebsrestaurant Gemeinschaftsverpflegung',
               'Karriere Stellenangebote Office Manager Personalreferent'],
    "geographic":['Büropark Mieter Firmenzentrale Beschäftigte Gewerbegebiet']}
TEMPLATES={
 "workforce":(
 ('"am Standort" "Mitarbeiter" Arbeitgeber','"employees" "at the site" employers'),
 ('"beschäftigt" "Mitarbeitende"','"employs" "local staff"'),
 ('"über 100 Mitarbeiter"','"more than 100 employees"'),
 ('"rund 200 Beschäftigte"','"around 200 employees"'),
 ('"Unternehmenszentrale" "Mitarbeiter"','"headquarters" "employees"'),
 ('"neuer Standort" "Arbeitsplätze"','"new site" "jobs"'),
 ('"Niederlassung" "Beschäftigte"','"branch" "employees"')),
 "signals":(
 ('"zieht um" OR "bezieht neue Büroräume" OR "verlegt seinen Sitz"','"relocates" OR "moves into new offices"'),
 ('"eröffnet einen Standort" OR "erweitert den Standort" OR "mietet Bürofläche"','"new office" OR "office expansion"'),
 ('"sucht Verstärkung" OR "zum nächstmöglichen Zeitpunkt" Personalreferent Office Manager','hiring HR business partner workplace manager vacancy'),
 ('"schafft neue Arbeitsplätze" Investition','workplace investment new jobs'),
 ('"neue Benefits" OR "Rückkehr ins Büro"','new employee benefits return to office')),
 "regional":(
 ('Gewerbeverzeichnis Arbeitgeber Standort Wirtschaftsförderung','regional employer directory economic development'),
 ('IHK Branchenverband regionale Unternehmen Beschäftigte','regional business association employer list')),
 "geographic":(('Büropark Gewerbegebiet Unternehmensstandorte','business park office district tenants'),)
}


def plan(cfg,rounds=1):
    """Largest remainder quotas, interleaved by progress to avoid channel starvation."""
    names=list(WEIGHTS)
    exact={n:cfg.channel_weights[n]*cfg.discovery_requests/100 for n in names}
    quotas={n:int(x) for n,x in exact.items()}
    for n in sorted(names,key=lambda n:-(exact[n]-quotas[n]))[:cfg.discovery_requests-sum(quotas.values())]:
        quotas[n]+=1
    used=dict.fromkeys(names,0)
    for _ in range(rounds*cfg.discovery_requests):
        channel=min((n for n in names if quotas[n]),key=lambda n:(used[n]+1)/quotas[n])
        pos=used[channel]
        used[channel]+=1
        lang=int(cfg.locale=="en" or (cfg.locale=="de+en" and pos%2==1))
        city=cfg.city if lang else next(iter(cities(cfg.city)[1:]),cfg.city)
        if cfg.scope=="municipalities" and cfg.municipalities and channel=="geographic":
            city=cfg.municipalities[pos%len(cfg.municipalities)]
        phrases=TEMPLATES[channel]
        template=phrases[pos%len(phrases)][lang]
        if cfg.commercial and not lang and pos<len(COMMERCIAL[channel]):
            template=COMMERCIAL[channel][pos]
        radius=f" {cfg.radius} km" if channel=="geographic" else ""
        yield channel,f'"{city}" {template}{radius}'


def prequalify(profile,rows,cfg):
    domain=profile["id"]
    own=[r for r in rows if root(r["url"])==domain]
    seed=own or profile.get("seeds",[])
    text=" ".join(r["title"]+" "+r["text"] for r in seed)
    legal=profile.get("legal")
    publisher=bool(set(domain.split("."))&DENY or re.search(
        r"(?i)email & phone|stellenangebote in|jobs at|jobs für|geschäftsregister|inhaltliche konzeption und redaktion|bewerberportal|archives -|stellenportal|Jobbörse",text))
    geo=geography(text,cfg)
    local=geo in ("city","approved") or cfg.scope=="radius" and geo=="nearby"
    locations=(*cities(cfg.city),*(cfg.municipalities if cfg.scope=="municipalities" else ()))
    place=any(re.search(r"(?i)(?:standort|niederlassung|büro|branch|office|hauptsitz|firmensitz|location|geschäftsstelle|[0-9]{5})[^\n•]{0,30}\b"+re.escape(c)+r"\b|\b"+re.escape(c)+r"\b.{0,20}(?:office|branch|contract|büro)",text) for c in locations)
    url_place=any(re.search(r"/(niederlassungen|standorte|branches|locations)/",r["url"]) and
                  any(norm(c) in norm(r["url"]) for c in cities(cfg.city)) for r in seed)
    site=local and (place or url_place)
    from .evidence import INDUSTRIES
    sector=next((k for k,v in INDUSTRIES.items() if re.search(v,text,re.I)),None)
    events=[e for r in rows for e in clues(r,cfg) if e["location"]=="city" and
            ((e["employer"] and legal and norm(e["employer"])==norm(legal))
             or (root(r["url"])==domain and not e["employer"] and not publisher))]
    workforce=any(re.search(STAFF,r["text"],re.I) and geography(r["text"],cfg)=="city"
        and not re.search(r"(?i)weltweit|ganz deutschland|nationwide|worldwide|capacity|platz für|kunden|projekte|globally|company size|mehreren standorten|4\. employees|4\. mitarbeitende",r["text"]) for r in seed)
    small=any(SMALL[m[1].casefold()]<cfg.minimum for r in seed for m in SPELLED.finditer(r["text"])
              if norm(domain.split(".")[0]) in norm(r["text"]) and "team" not in r["text"].lower())
    sale=bool(re.search("(?i)für (?:firmen|unternehmen|kunden) in|for (?:businesses|companies|customers) in|im raum |aus der region",text))
    competing=bool(re.search(r"(?i)geschäftsadresse:|business address:|partner[- ]?autohäuser|im außendienst",text))
    if cfg.commercial and re.search(r"(?i)Tochtergesellschaft|subsidiary|parent company|Muttergesellschaft",text):
        competing=True
    if cfg.commercial and re.search(r"\b(?:STANDORTE|INHALT|MITARBEITENDE|GESAMT|UMSATZ)\b",profile["name"]):
        competing=True
    evidence=dict(identity=bool(legal),industry_hint=sector,location=geo,office_clue=site,
                  staffed_location_clue=site and workforce,workforce_clue=workforce,
                  business_activity=bool(sector or events),onsite=bool(re.search(r"(?i)vor ort|on.site|anwesenheit",text)),
                  events=len(events),investment=any(e["kind"] in ("move","investment") for e in events),
                  meal_clue=bool(re.search(MEALS,text,re.I)),available=len(rows),distance_verified=False)
    denied=bool(re.search(r"(?i)\b(?:no |kein\w* |ohne )(?:eigen\w* )?(?:office|büro|niederlassung|standort)\b",text))
    evidence["entity_review"]=competing
    # Publishing or recruiting is a trade, not evidence against the firm's own staffed office.
    if legal and site and workforce and re.search(re.escape(legal)+r"\s+(?:beschäftigt|employs)\b",text,re.I):
        publisher=False
    if denied:
        decision="Excluded","No local office stated in the source",0
    elif publisher or geo=="outside":
        decision="Excluded","Publisher or organizer, not a resolved employer" if publisher else "Outside target geography. Distance not verified",0
    elif profile.get("ambiguous") or not local or competing or small or (sale and not site):
        reason=("Small organization clue, verify scale before further spend" if small else
                "Check operating entity and address" if competing else
                "Service area only" if sale else "Resolve the employer and local site")
        decision="Deferred",reason,0
    elif (site and (workforce or events)) or (legal and any(e["kind"]=="move" for e in events)):
        decision="Priority","Local workplace with staff or event evidence to verify",cfg.priority_ceiling
    elif legal or site or (url_place and workforce):
        decision="Standard","Check the local site or staff before wider research",cfg.standard_ceiling
    else:
        decision="Deferred","No identifiable local employer yet",0
    return dict(priority=decision[0],priority_reason=decision[1],ceiling=decision[2],indicators=evidence)
