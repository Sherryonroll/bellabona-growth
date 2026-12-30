"""Regional campaign. The worker discovers, verifies and enriches. No direct site requests."""
import json
import re
from collections import Counter,defaultdict
from hashlib import sha256
from pathlib import Path
from uuid import UUID
from urllib.parse import urlsplit

from . import area_market as geo, area_reading as read, lead_rank, lead_facts as facts, store
from .discovery import DENY,norm
from .subjects import key
from .sources import root
from .provider import destination,Gap,clean
from .evidence import HOSTILE

LEGAL=re.compile(r"(?<![\w-])((?:[A-Za-zÄÖÜäöüß0-9][\w&+./-]*\s+|&\s+){1,7}"+read.LEGAL+r")\b")
DENIED=DENY|set("wer-zu-wem jobsuche linkedin facebook xing meinestadt connecticum gelbeseiten google berufsstart jobboerse-regional jobmesse-franken mein-check-in glasdoor youtube ebay firmendatenbank stepstone kununu gehalt joblift arbeitgeber-ranking ausbildungspark jobmessen jobs-in schweinfurt mapcarta kompass bip companies azubiyo stellenmarkt jobware instagram ausbildung arbeitnow messe jobvector handelsregister karriere sueddeutsche inzenjobs onlinebewerbungsportal whatchado jobvector firmendaten top100 hiral jobboerse jameda firmen-in-bayern bayern-international aktion t-online nn merkur inFranken firmenwissen stadtbranchenbuch".casefold().split())
REJECT=re.compile(r"(?i)(?:arbeitgeber in|arbeitgeber der|unternehm(en|er) in|verzeichnis|mitgliederliste|stellenangebote in|branchenbuch|jobbörse|ausstellerverzeichnis|arbeitgeberliste|firmenliste|ausstellerliste|stellenportal|jobmesse|zeitarbeit|personalvermittlung|personalmanagement|personalberatung|personalservice|personaldienstleist|jobportal|recruitment agency|ihk report|unternehmensregister)")
NOISE=re.compile(r"(?i)^(?:standort|firma|impressum|sitz|deutschland|die|der|das|mit|bei|von|und|unser|aus|an|in|zur|zum|über|hier|den|über uns|auf|anschrift|kontakt|unternehmen|arbeitgeber|als|geschäftsführer|namens|ist|im|durch|für|gmbh|ausbildung|tochtergesellschaft|hamburg|www|jobs?|copyright|we|the|of|team|karriere|tel|e-mail|betrieben|qr|logo|partner|homepage|aussteller|stelle|webseite|anschauen|besuchen|mehr|firmenprofil|im|alle|unserer|mehr|sowie|bewerben|kund(e|en))\s+")
BAD_NAME=re.compile(r"(?i)(?:^www|^https?|^stellenausschreibung|\b(?:wir|liebe|auch|jede|dieser|diese|keine|ein|eine|nur|ständig|wurde|gesucht|dir|aufgaben|ausbildung|bietet|eingetragen|beschäftigte|wichtig|mitarbeiter|viele|haben|beschäftigt|jetzt|gesellschafter|unternehmen in|verantwortlich|kempten|datenschutz|dein|digitaler unternehmens|website|home|einen|job|profil|haftung|kontakt|sind)\b|@|[<>=\\:;]|\d{5}|\.com\b|\.de\b)")
RELEVANT=re.compile(r"(?i)\b(?:gmbh|AG|KG|SE|büro|anschrift|adresse|niederlassung|standort|werk|beschäftigte|mitarbeiter|behörde|branchen|unsere unternehmen|betrieb|betriebsrestaurant|jobs?|personal|hr|leiter|leitung|verantwortlich|office|benefits|geschäftsführer|team|filiale|unternehmen|arbeitgeber|arbeitsplatz|abweichende|headquarters|team|firmensitz|straße|firmen|mitglieder|aussteller|sitz|anfahrt|workplace|contact|kontakt|contact us)\b|\d{5} |kantine|zuschuss|eröffnet|umgezogen")
BLOCKED=r"(?i)geschäftsführer sucht|personaldienstleistung|arbeitsvermittlung|zeitarbeit|personalvermittlung|recruitment solutions|kundenreferenz|presseportal|stellenanzeigen bei"


def passage(v,cfg,limit=11500):
    """Select non-overlapping original rows and their neighbours, preserve order."""
    text=v["text"]
    if len(text)<=limit:return v
    chunks=[text[i:i+380] for i in range(0,len(text),380)]
    rank=[]
    for j,c in enumerate(chunks):
        n=(9*bool(re.search(r"\d{5}\s",c))+7*bool(geo.place(c,cfg))+5*bool(read.STAFF.search(c))+
           6*bool(re.search(read.MEAL,c,re.I))+6*bool(re.search(read.ROLES,c))+
           3*bool(RELEVANT.search(c))+2*bool(read.ENTITY.search(c))+int(j==0))
        rank.append((n,j))
    chosen=set()
    for n,j in sorted(rank,key=lambda pair:(-pair[0],pair[1])):
        for k in (j,j-1,j+1):
            if 0<=k<len(chunks) and len(chosen)<limit//380:chosen.add(k)
    return dict(v,text="".join(("" if i-1 in chosen or i==0 else " • […] • ")+chunks[i] for i in sorted(chosen)),
                selection="Ranked contiguous evidence windows")


def valid_host(host):
    return bool(host and not set(host.split("."))&DENIED and destination("https://"+host+"/")==host)


def comparable(name):
    return [norm(t) for t in re.findall(r"[\w-]+",read.name_part(name)) if len(norm(t))>=3 and norm(t) not in
            ("und","co","fuer","group","deutschland","systems","technik","service","services","software","management","nuernberg","leipzig","region","consulting","digital","solutions","gesellschaft","holding","international","mittelfranken")]


def agrees(name,host):
    stem=norm(host.split('.')[0])
    body=key(name)
    if len(stem)<2:return False
    if stem==body or len(body)>=4 and stem.startswith(body):return True
    tags=comparable(name)
    return bool(tags and (tags[0]==stem or len(tags[0])>=4 and (stem.startswith(tags[0]) or tags[0]==stem) or
                len(stem)>=5 and any(len(x)>4 and (stem==x or stem.endswith(x)) for x in tags)))


def normalized(raw,cfg):
    value=raw.strip()
    # Discard prose before an explicit organization, not the table row beside it.
    value=re.split(r"\s+(?:für|bei|der|die|von|mit|an|als|zum|durch|zur|ist|und die|Unternehmen|über|ins|dem|des|unsere|ein|eine|auch|seit|oder|wurde|heute|unser|Firma|Sitz)\s+",value)[-1]
    while NOISE.match(value):value=NOISE.sub("",value)
    value=re.sub(r"^(?:\d+[.)]?\s+|[A-Z]\.\s+|[a-z]{2,}\.\s+)","",value)
    value=re.sub(r"^("+("|".join(map(re.escape,geo.places(cfg))))+r")\s+(?=[A-Z]\w+ )","",value)
    value=value.strip(" -&.")
    if not value or BAD_NAME.search(value) or len(value)>97 or not re.fullmatch(r".+\s+"+read.LEGAL,value):return ""
    label=read.name_part(value)
    if len(key(value))<2 or re.search(r"\b(?:GmbH|AG|SE|KG)\b",label):return ""
    if not (re.search(r"[A-ZÄÖÜ]",label) or len(label.split())==1):return ""
    if any(t[0].islower() and t not in ("und","&","an","am","der","für","von","zur","in","für","im","auf","bei","de","the","of","a.d.") for t in label.split()[1:]):return ""
    return value


def mentions(v,cfg,family):
    host=root(v["url"])
    text=v["title"]+" • "+re.sub(r"\b(KG|GmbH|AG)(?=[A-ZÄÖÜ][a-zäöü])",r"\1 • ",v["text"])
    if not host or HOSTILE.search(text):return []
    is_publisher=not valid_host(host) or bool(REJECT.search(v["title"]+" "+v["url"]))
    city=geo.place(text,cfg)
    if not city:return []
    out={}
    for m in LEGAL.finditer(text):
        value=normalized(m[1],cfg)
        if not value or REJECT.search(value) or re.search(r"(?i)personal &|recruiting|recruitment|zeitarbeit|jobbörse|stellenmarkt|personallösungen",value):continue
        matched=agrees(value,host) and not is_publisher
        clip=read.quote_line(text,m,122)
        local=geo.place(clip,cfg)
        if not (local or geo.place(v["title"],cfg) or matched or is_publisher):continue
        if not matched and re.search(r"(?i)datenschutz|cookie|google|youtube|bewerbungsdaten|einwilligung|haftung|drittanbieter|webanalyse|plugin|anbieter dieser|adobe",clip):continue
        if re.search(BLOCKED,clip):continue
        site=bool(re.search(r"\d{5} (?:[A-ZÄÖÜ][a-zäöü]+)",clip)) and bool(local)
        suggested=next((x for x in re.findall(r"(?:https?://|www\.)([\w.-]+\.[a-z]{2,})",clip,re.I)
                        if valid_host(x) and agrees(value,x)),None)
        strength=7*matched+6*site+4*bool(local)+3*bool(read.STAFF.search(clip))+2*bool(re.search(read.SITE,clip,re.I))+int(v["source"]=="extract")
        item=dict(name=value,domain=host if matched else "",candidate_domain=suggested or "",city=local or city,
            method=family,source=v["url"],excerpt=clean(clip,320),retrieved=v["retrieved"],published=v.get("published"),
            industry_hint=next((k for k,t in read.ACTIVITY if re.search(t,clip,re.I)),UNKNOWN),
            score=strength,confidence="Direct clue" if matched else "Directory clue",
            verification="Confirm employer, domain and operating workplace",publisher=host)
        if key(value) not in out or strength>out[key(value)]["score"]:out[key(value)]=item
    return list(out.values())[:150]


UNKNOWN=facts.UNKNOWN


def company(name,domain,seeds,origin,clue=None):
    ident=domain or "unresolved-"+sha256(key(name).encode()).hexdigest()[:18]
    clue=clue or {}
    return dict(name=name,id=ident,domain=domain,seeds=seeds,origin=origin,aliases=[],legal=name if read.ENTITY.search(name) else None,
        ambiguous=False,ceiling=0,clue=clue,discovery=dict(source=clue.get("source",""),score=clue.get("score",0),
        reason=clue.get("method",origin),relevance="Verify workplace scale and recurring demand",confirmed=[],fields=[]))


def merge(items):
    pool=[]
    roots={}
    identities={}
    for item in items:
        h=item.get("domain")
        ident=key(item["name"])
        if not ident:continue
        old=roots.get(h) or identities.get(ident)
        if old is not None:
            if old is item:continue
            if old["domain"]==h:
                old["seeds"].extend(item["seeds"])
            if item["name"]!=old["name"]:
                old.setdefault("aliases",[]).append(item["name"])
            if h:roots[h]=old
            identities[ident]=old
            continue
        pool.append(item)
        if h:roots[h]=item
        identities[ident]=item
    return pool


def filter_seeds(seeds,host,cfg,limit=20):
    kept={}
    for v in seeds:
        if not facts.related(destination(v["url"]),host) or HOSTILE.search(v["text"]):continue
        if v["source"]!="extract":continue
        q=passage(v,cfg)
        k=q["url"]
        if k not in kept or len(q["text"])>len(kept[k]["text"]):kept[k]=q
    def weight(q):
        text=q["title"]+" "+q["text"]
        return (int(bool(re.search(r"\d{5}\s",text)) and bool(geo.place(text,cfg))),int(bool(read.STAFF.search(text))),
          int(bool(re.search(read.MEAL,text,re.I))),int(bool(re.search(read.ROLES,text))),int(bool(geo.place(text,cfg))))
    return sorted(kept.values(),key=weight,reverse=True)[:limit]


def resolve(pages,cfg):
    candidates={}
    directs=defaultdict(list)
    by_host=defaultdict(list)
    counts=Counter()
    for v,category in pages:
        host=root(v["url"])
        if not host:continue
        by_host[host].append(v)
        for clue in mentions(v,cfg,category):
            counts[category]+=1
            if clue["domain"]:directs[host].append(clue)
            k=key(clue["name"])
            if k not in candidates or clue["score"]>candidates[k]["score"]:candidates[k]=clue
    records=[]
    for host,anchors in directs.items():
        anchor=max(anchors,key=lambda a:(key(a["name"])==norm(host.split(".")[0]),a["score"],-len(a["name"])))
        p=company(anchor["name"],host,filter_seeds(by_host[host],host,cfg),"First-party discovery",anchor)
        records.append(p)
    for c in sorted(candidates.values(),key=lambda m:-m["score"]):
        if not c["domain"]:records.append(company(c["name"],"",[],"Listed employer",c))
    final=merge(records)
    for p in final:
        clue=p.get("clue") or {}
        if p["domain"] or not clue.get("publisher"):continue
        p["secondary"]=[dict(v,text=clue["excerpt"]) for v in by_host[clue["publisher"]] if
            v["url"]==clue["source"] and v["source"]=="extract" and v.get("published")
            and re.search(r"(?i)arbeitgeberprofil|standortbericht|unternehmensprofil|beschäftigte|Industrie- und Handelskammer|größte arbeitgeber",v["title"])
            and clue["excerpt"] in v["text"]][:1]
    return final,counts


CHANNELS=[
("employer rankings", "größte Arbeitgeber Liste Unternehmen Mitarbeiter Standort GmbH AG"),
("business park","Gewerbepark Mieter Firmenverzeichnis Unternehmen Firmenpark GmbH"),
("career fairs","Ausstellerverzeichnis Jobmesse Unternehmen Firmen Aussteller GmbH AG"),
("company register","Firmenverzeichnis Unternehmen Anschrift Mitarbeiter Unternehmen GmbH Industrie"),
("technology cluster","Mitglieder Firmen Mitgliederverzeichnis Technologie Cluster IT Software GmbH"),
("economic development","Wirtschaftsförderung größte Unternehmen Beschäftigte Stadt Standort Betriebe Liste"),
("industrial employers","größte Industrieunternehmen Mitarbeiter Standort Anzahl Mitarbeiter Industrie IHK"),
("university partners","Firmenkontaktmesse Ausstellerkatalog Unternehmen Standorte Mitarbeiter Firmenverzeichnis"),
("business park","Industriepark ansässige Firmen Unternehmen Adressen Büropark Mieter"),
("local profiles","Arbeitgeberprofile Mitarbeiter am Standort Unternehmensprofil Branche Arbeitgeber"),
("official branches","Standort Niederlassung GmbH Anschrift Kontakt Anfahrt Mitarbeiter"),
("hiring","Office Manager Personalabteilung HR Office Stellenangebote Standort Arbeitgeber"),
("meal benefits","Betriebsrestaurant Kantine Essenszuschuss Mitarbeiter Arbeitgeber Benefits Standort"),
("workplace changes","neues Büro eröffnet Standort Umzug Firmenzentrale Mitarbeiter GmbH"),
("local profiles","Firmensitz Unternehmen Firmenportraits Mitarbeiter Hauptsitz Standorte Firmendatenbank"),
("employer rankings","Top 100 Unternehmen Firmen Arbeitgeber Stadt Firmensitz Mitarbeiter"),
("associations","Mitgliederliste Firmen Mitgliederverzeichnis Verband Industrie Unternehmen"),
("local workforce","\"Mitarbeiter am Standort\" GmbH Büro Mitarbeitende Standort Arbeitgeber"),
("reports","Standort Beschäftigte Mitarbeiter Umwelterklärung Kantine Mitarbeiterzahl"),
("first party","\"Unser Standort\" GmbH Software Standort Anschrift Anfahrt Kontakt Team"),
("first party","\"Unsere Standorte\" Maschinenbau Firmenhauptsitz GmbH Produktion Anschrift"),
("first party","\"Niederlassung\" Logistik Spedition GmbH Kontakt Öffnungszeiten"),
("first party","\"Büro\" Wirtschaftsprüfung Beratung Steuerberatung GmbH Standort"),
("first party","Standort Mitarbeiter unternehmen medizintechnik ingenieurbüro Hauptsitz Kontakt"),
("first party","Unternehmen Standort Anfahrt Büro GmbH Versicherung Finanzdienstleistung Bank"),
("first party","IT Beratung IT-Dienstleister Systemhaus Unternehmensberatung Büro Anfahrt GmbH"),
("first party","Standorte Anschrift Filiale Kontakt GmbH Industrieservice Elektrotechnik"),
("first party","Betriebsrestaurant Mitarbeiterrestaurant Unternehmen Jobs Betrieb Hauptsitz GmbH"),
("first party","GmbH Fertigung Werk \"Anfahrt\" Standort Produktion Geschäftszeiten"),
("first party","head office technology employees Germany company location contact GmbH"),
("first party","Softwareentwicklung Firmenstandort Unternehmen Anschrift GmbH IT Agentur"),
("first party","Jobs Arbeitgeber benefits \"Kantine\" Mitarbeitende Standort Unternehmen"),
("first party","Zentrale GmbH Mitarbeiter Standort Gesundheitswesen Verwaltung Büro"),
("first party","Personalabteilung Standort Kontakt Ansprechpartner GmbH Medien Verlag Druckerei"),
("first party","GmbH Mitarbeiter \"neuer Standort\" Presse Büro eröffnet Umzug"),
("first party","Standort Firmenzentrale Hauptsitz Industrie Automation Fertigung Metall GmbH"),
("first party","Engineering Ingenieurbüro Team Standort Kontakt Anfahrt GmbH"),
("first party","Arbeitsplatz neue Geschäftsstelle Niederlassung Standort Anfahrt Kontakt GmbH")]
TOPICS={
 "site":["Standort Büro Niederlassung Öffnungszeiten Adresse Kontakt Anfahrt Hauptsitz","our office location address employees directions site"],
 "employer":["Über uns Unternehmen Produkte Dienstleistungen Branche Hauptsitz","Unternehmensprofil Beschäftigte Büro Kontakt"],
 "staff":["Mitarbeiter am Standort Beschäftigte Belegschaft Unternehmenszahlen","Standort Mitarbeitende Team Anzahl Umwelterklärung Geschäftsbericht Beschäftigten","employees based in headcount office staff location"],
 "meals":["Kantine Betriebskantine Betriebsrestaurant Mitarbeiterrestaurant Essenszuschuss Benefits","Verpflegungszuschuss Essensmarken Mittagessen Mitarbeiterverpflegung Cafeteria Catering","staff restaurant lunch benefits meal allowance canteen"],
 "buyer":["Team Personalleitung Leiter Personal HR Manager Office Management Geschäftsführung Ansprechpartner","Impressum Geschäftsführer Geschäftsleitung Standortleiter Team Management","Head of HR People and Culture Workplace Manager Operations Facility Manager Finance Manager"],
 "timing":["neues Büro eröffnet Standort Umzug Erweiterung Pressemitteilung neue Arbeitsplätze","HR Manager Office Manager Stellenangebote Karriere Personal jetzt bewerben","workforce growth benefits office expansion new location opened employees"]}


def queries(cfg):
    name=geo.core(cfg.city)
    for family,q in CHANNELS:
        yield family,f'"{name}" {q}'
    for city in cfg.municipalities:
        yield "surrounding",f'"{city}" Standort Unternehmen Arbeitgeber Mitarbeiter GmbH Hauptsitz Anfahrt Kontakt'
        if city in cfg.municipalities[:3]:
            yield "regional lists",f'"{city}" größte Arbeitgeber Unternehmen Mitarbeiter Firmen Liste Betriebe'
            yield "surrounding",f'"{city}" "Standort" GmbH Büro Unternehmen IT Produktion Kontakt Karriere'


def match_query(name,local):
    safe=re.sub(r"[^\w .&+-]"," ",name).strip()
    if not safe or len(safe)>98 or BAD_NAME.search(safe) or HOSTILE.search(safe) or not read.ENTITY.search(safe):
        raise Gap("No permitted public business query.")
    return " ".join(f'"{safe}" "{local}" Standort Kontakt Adresse Anfahrt Niederlassung'.split())


def target_query(domain,city,topic,i):
    if not valid_host(domain):raise Gap("Invalid employer domain.")
    return f'site:{domain} "{city}" '+TOPICS[topic][i]


def check_request(job,cfg,endpoint,body):
    """Only allow catalogued city queries or a deterministic, scoped follow-up via the provider."""
    if endpoint!="search" or not body.get("include_usage"):
        raise Gap("Only metered, approved search and attached page text are allowed.")
    query=body.get("query","")
    if len(query)>360 or HOSTILE.search(query) or body.get("auto_parameters") is not False:
        raise Gap("Unsafe query.")
    if job["unit"]=="discover":
        if body.get("search_depth")!="basic":raise Gap("Unexpected discovery cost.")
        if cfg.program in ("A","E") and query in {q for _,q in queries(cfg)}:return None
        name,local=job.get("subject",("",""))
        if cfg.program not in ("A","B","E") or local not in geo.places(cfg).values() or query!=match_query(name,local):
            raise Gap("Outside discovery scope.")
        return None
    host=job["unit"]
    if not valid_host(host):raise Gap("Unresolved employer")
    if query not in {target_query(host,town,t,i) for town in set(geo.places(cfg).values())
              for t in TOPICS for i in range(len(TOPICS[t]))}:
        raise Gap("Outside follow-up scope.")
    if body.get("search_depth")=="advanced" and cfg.program not in ("C","D"):
        raise Gap("Unexpected depth.")
    body["include_domains"]=[host]
    return host


def provenance(ws):
    """Only the account's verified archive can supply historical identities and pages."""
    from .lead_account import archive
    from .lead_pilot import workspace
    from tools.replay_leads import archive as profiles
    if ws!=workspace():raise Gap("Wrong regional archive owner.")
    path=archive()
    cfg,old,_=profiles(path)
    cdir=path/"S82-Live-Discovery"
    path_r="Evidence/Stage-A/Receipt-records.json"
    lines=(cdir/"SHA256SUMS.txt").read_text().splitlines()
    payload=(cdir/path_r).read_bytes()
    if sha256(payload).hexdigest()+"  "+path_r not in lines:raise Gap("Earlier raw evidence changed.")
    batch=json.loads(payload)
    additions=[v for t in batch["charges"] for v in t["response"]]
    historical=json.loads((path/"s4-final/pages.json").read_bytes())
    all_hosts={root(q["url"]) for q in historical+additions}
    all_names={key(p["name"]) for p in old}
    return old,additions,all_hosts,all_names


def replay(old,additions,cfg):
    items=[]
    for record in old:
        domain=record.get("domain")
        if not record.get("legacy_rank") or not valid_host(domain):continue
        p=company(record["name"],domain,filter_seeds(record["seeds"],domain,cfg,14),"Reviewed history")
        p.update(prior=record["prior"],legacy_rank=record["legacy_rank"],hold=True,known_before=True)
        items.append(p)
    direct,_=resolve([(r,"Previous live pages") for r in additions],cfg)
    for p in direct:
        if p["domain"]:
            p.update(known_before=True,origin="Re-evaluated history")
            items.append(p)
    return items


def previous(ws,cfg):
    with store.tx(ws,worker=True) as db:
        past=db.execute("""select c.profile,s.document->'pages' additions,s.document->'research' research
                from companies c join lateral (select document from snapshots where run=c.run and identity=c.identity
                   order by edition desc limit 1) s on true
                where c.run=%s and c.workspace=%s order by c.identity""",(UUID(cfg.plan.source),ws)).fetchall()
    if not past:raise Gap("No matching regional parent profiles.")
    for item in past:
        p=item["profile"]
        p.pop("reserved",None)
        p.update(seeds=p["seeds"]+(item["additions"] or []),used_topics=(item["research"] or {}).get("topics",{}),
                 reused_from=cfg.plan.source)
        yield p


def prior_targets(ws):
    with store.tx(ws,worker=True) as db:
        return db.execute("""select c.profile->>'name' as name,c.profile->>'domain' as domain from companies c
          join regional_orders o on o.id=c.run where o.workspace=%s and o.phase<>'E'""",(ws,)).fetchall()


def query(job,provider,q):
    hits=provider.request(job,"search",{"query":q})
    return [v for v in hits if destination(v["url"]) and not HOSTILE.search(v["title"]+" "+v["text"])]


def collect(job,cfg,provider,hosts,aliases):
    from .lead_pages import fingerprint
    pages={}
    stats=[]
    seen=set()
    page_keys=set()
    dry=0
    interim={}
    extra=cfg.program=="E"
    sequence=list(queries(cfg))
    if not extra:
        # Keep all regional searches in the first pass, before rewarding high-volume categories.
        sequence=sequence[:19]+sequence[38:]+sequence[19:38]
    else:sequence=sequence[:8]+sequence[19:26]
    for family,q in sequence:
        if len(stats)>=30 and interim.get("domains",0)<25 and family=="regional lists":continue
        if len(stats)>=30 and family in interim.get("exhausted",[]):continue
        if len(stats)>=40 and len(seen)>200 and len({root(v["url"]) for v,_ in pages.values()})>240:break
        hits=query(job,provider,q)
        fresh=set()
        for v in hits:
            identity=(v['url'],v['source'],fingerprint(v))
            if identity in pages:continue
            pages[identity]=(v,family)
            page_keys.add(v["url"])
            for c in mentions(v,cfg,family):
                k=key(c["name"])
                if k not in aliases and c.get("domain") not in hosts and k not in seen:fresh.add(k)
        stats.append(dict(topic=family,query=q,hits=len(hits),depth="basic",added=len(fresh)))
        seen.update(fresh)
        dry=0 if fresh else dry+1
        if len(stats)==30:
            records,categories=resolve(list(pages.values()),cfg)
            interim=dict(through=30,mentions=sum(categories.values()),candidates=len(records),
                         domains=sum(bool(p["domain"]) for p in records),categories=dict(categories),
                         exhausted=[category for category in {s["topic"] for s in stats}
                             if sum(s["topic"]==category for s in stats)>=2 and not any(
                                 s["topic"]==category and s["added"] for s in stats)],
                         action="Switch to operating-site sources and resolve identities")
            if job.get("workspace"):
                with store.tx(job["workspace"],worker=True) as db:
                    store.guard(db,job,True)
                    db.execute("update runs set screening=%s where id=%s",(store.Jsonb(dict(interim=interim,
                        examined=len(pages),candidates=len(records),queries=list(stats),discovery_units=30)),job["run"]))
        if len(stats)>=(12 if extra else 39) and (dry>=5 or len(stats)>=(15 if extra else 49)):break
    records,types=resolve(list(pages.values()),cfg)
    job["screening"]=dict(queries=stats,examined=len(pages),urls=len(page_keys),candidates=len(records),
        discovery_units=len(stats),mentions=sum(types.values()),categories=dict(types),interim=interim)
    return records,len(stats)


def verify_name(p,cfg,job,provider):
    town=p["clue"]["city"]
    job["subject"]=(p["name"],town)
    hits=query(job,provider,match_query(p["name"],town))
    choices=defaultdict(list)
    for item in hits:
        h=root(item["url"])
        if not valid_host(h) or not agrees(p["name"],h) or REJECT.search(item["title"]):continue
        if item["source"]!="extract":continue
        if norm(p["name"]) not in norm(item["title"]+" "+item["text"]):continue
        choices[h].append(item)
    if len(choices)!=1:return None
    h=next(iter(choices))
    evidence=filter_seeds(hits,h,cfg)
    clue=dict(p["clue"],verified_domain=h)
    return dict(company(p["name"],h,evidence,"Resolved directory entry",clue),secondary=p.get("secondary",[]))


def projected(p,cfg):
    return lead_rank.project(p,read.analyze(p,cfg),cfg)


def allocate(pool,cfg,job,left):
    phase=cfg.program
    for p in pool:
        p["ceiling"]=0
        p["tasks"]=[]
    if not left:return
    trusted=[p for p in pool if p["domain"]]
    if phase in ("C","D"):
        order=sorted([p for p in trusted if p["current_local"]],key=lambda p:p["order_index"])
        chosen=order[:10 if phase=="D" else 60]
        # Rotate the first topic to preserve explicit capacity for each question.
        for i,p in enumerate(chosen):
            rotation=["staff","buyer","timing","meals"]
            topics=rotation[i%4:]+rotation[:i%4]
            if "industry" in p["gaps"]:topics.append("employer")
            p["tasks"]=[t for t in topics if t=="timing" or
                {"meals":"canteen","staff":"workforce","employer":"industry"}.get(t,t) in p["gaps"]]
    else:
        chosen=[p for p in trusted if not p["current_local"] and (phase!="A" or not p["known_before"])]
        chosen.sort(key=lambda p:(p.get("known_before",False),-p["discovery"]["score"]))
        for p in chosen:p["tasks"]=["site"]
        if phase in ("B","E"):
            for p in trusted:
                if p["current_local"] and (phase=="E" or "industry" in p["gaps"]):
                    p["tasks"]=["employer"] if phase=="B" else ["staff","timing","buyer","meals"]
                    chosen.append(p)
    count=6 if phase=="D" else 4 if phase in ("C","E") else 2
    for n in range(count):
        for p in chosen:
            if left and p["tasks"]:
                p["ceiling"]+=1
                left-=1
    job["screening"]["allocated"]=sum(p["ceiling"] for p in pool)


def stage(job,cfg,provider):
    phase=cfg.program
    ws=job["workspace"]
    order=[]
    cost=0
    if phase in ("A","B","E"):
        old,prior,hosts,aliases=provenance(ws)
        if phase=="E":
            refs=prior_targets(ws)
            hosts.update(v["domain"] for v in refs if v["domain"])
            aliases.update(key(v["name"]) for v in refs)
        if phase in ("A","E"):
            records,cost=collect(job,cfg,provider,hosts,aliases)
        else:
            records=list(previous(ws,cfg))
            order=replay(old,prior,cfg)
            job["screening"]=dict(queries=[],examined=len(records)+len(order),candidates=len(records),discovery_units=0)
        known={p["domain"] for p in order if p["domain"]}
        for p in records:
            p["known_before"]=p["domain"] in hosts or key(p["name"]) in aliases
        if phase=="E":records=[p for p in records if not p["known_before"]]
        records=merge([*order,*records])
        resolved={p["domain"] for p in records if p["domain"]}
        # Resolve high-confidence named listings first. A failed identity lookup remains a clue.
        queued=[p for p in records if not p["domain"] and not p.get("looked_up") and
                not p.get("known_before") and p["clue"].get("city") and not BAD_NAME.search(p["name"])]
        queued.sort(key=lambda p:(-p["clue"]["score"],len(p["name"]),p["name"]))
        limit={"A":min(38,cfg.limit-cost-12),"B":32,"E":8}[phase]
        recovered=[]
        for p in queued[:limit]:
            p["looked_up"]=True
            candidate=verify_name(p,cfg,job,provider)
            cost+=1
            if candidate:
                h=candidate["domain"]
                candidate["known_before"]=h in hosts
                if phase=="E" and h in hosts:continue
                recovered.append(candidate)
                resolved.add(h)
        job["screening"].update(discovery_units=cost,identity_requests=min(limit,len(queued)),identities=len(recovered))
        priority=[p for p in records if p["domain"]]
        priority.sort(key=lambda p:(not bool(p.get("legacy_rank") or p.get("current_local")),-p["discovery"]["score"]))
        records=merge(priority+recovered+queued+records)
    else:
        records=list(previous(ws,cfg))
        job["screening"]=dict(queries=[],examined=len(records),candidates=len(records),discovery_units=0)
    # Store every selected candidate, including unresolved listings. Preserve the full mention stream in receipts.
    pool=records[:cfg.pool_limit]
    ratings=[]
    for p in pool:
        if p["domain"]:
            p["seeds"]=filter_seeds(p["seeds"],p["domain"],cfg,30)
        r=projected(p,cfg)
        ratings.append(r)
        p["current_local"]=r["local"]
        p["gaps"]=r["missing"]
        p["discovery"]["confirmed"]=[k for k in facts.REQUIRED if k not in r["missing"]]
    indices={r["id"]:i for i,r in enumerate(lead_rank.rank(ratings))}
    for p in pool:p["order_index"]=indices[p["id"]]
    pool.sort(key=lambda p:p["order_index"])
    job["screening"].update(combined=len(pool),domain_count=sum(bool(p["domain"]) for p in pool),
        retained_by_source=dict(Counter(p["clue"].get("method","Inherited") for p in pool)))
    allocate(pool,cfg,job,cfg.limit-cost)
    return pool,"" if pool else "No resolved employers. Review the retained discovery pages."


def investigate(p,cfg,job,provider):
    first=read.analyze(p,cfg)
    initial=lead_rank.project(p,first,cfg)
    old=initial["missing"]
    doc=first
    additions=[]
    used=p.get("used_topics",{}).copy()
    attempted=[]
    job["ceiling"]=p["ceiling"]
    remaining=p["ceiling"]
    subjects=list(p["tasks"])
    if cfg.program=="D":subjects+=subjects
    for topic in subjects:
        if not remaining:break
        row=lead_rank.project(p,doc,cfg)
        if topic=="site" and row["local"] or topic=="timing" and row["current"]:continue
        target={"buyer":"buyer","staff":"workforce","meals":"canteen","employer":"industry"}.get(topic)
        if target and target not in row["missing"]:continue
        city=row["fields"]["address"].get("city") or p["clue"].get("city") or geo.core(cfg.city)
        city=geo.place(city,cfg) or geo.core(cfg.city)
        index=used.get(topic,0)
        if index>=len(TOPICS[topic]):continue
        q=target_query(p["domain"],city,topic,index)
        advanced=cfg.program=="D" and remaining>=2 and topic in ("staff","buyer") and index>=1
        cost=2 if advanced else 1
        found=provider.request(job,"search",{"query":q,"depth":"advanced" if advanced else "basic"})
        remaining-=cost
        used[topic]=index+1
        attempted.append(topic)
        additions.extend(filter_seeds(found,p["domain"],cfg,6))
        if additions:
            doc=read.analyze(dict(p,seeds=p["seeds"]+additions),cfg)
    latest=lead_rank.project(p,doc,cfg)
    research=dict(initial=old,recovered=[k for k in old if k not in latest["missing"]],topics=used,
                  remaining={k:"No accepted evidence" for k in latest["missing"]},reserved=p["ceiling"]-remaining,
                  by_reason={"Unknown":len(latest["missing"])},next_cost=None)
    return dict(doc,research=research,pages=additions,attempted=attempted,errors=[])
