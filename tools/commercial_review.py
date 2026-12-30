"""Build a fresh screening revision from a sealed run. No browser-supplied paths or facts."""
from datetime import date
import json
from hashlib import sha256
from pathlib import Path
import re
from collections import defaultdict, Counter

from app.research import commercial_reading as cr, lead_permit, lead_facts, area_reading, area_market
from app.research.evidence import HOSTILE
from tools.workplace_sources import baseline,archive,load,write,records

def materials(folder,batch):
    groups=defaultdict(list)
    for f in sorted((folder/"Public").glob("*.json")):
        v=load(f)
        groups[v["id"]].extend(v['documents'])
    for f in ("Supplement.json","Independent.json","Metered.json","Additional.json","Missing.json","Validated.json","Focused.json","Correction.json"):
        if (folder/f).is_file():
            for value in load(folder/f):
                for v in value.get("documents",[value]):
                    if v.get("identity"):groups[v["identity"]].append(v)
    from tools.focused_order import read_ticket
    orders=folder/"Orders"
    for i in range(len(list(orders.glob("Hold-*.json")))):
        if not (orders/f"Receipt-{i:03}.json").exists():continue
        record=read_ticket(orders,i)
        if record["run"]!=batch["run"]["id"]:raise ValueError("Wrong order")
        for doc in record["documents"]:
            if doc["identity"]!=record["identity"]:raise ValueError("Wrong identity")
            groups[record["identity"]].append(doc)
    for v in batch["company"]:
        groups[v["identity"]].extend(v["profile"]["seeds"]+v["document"]["pages"])
    return groups

def previous_role(row,today):
    """Classify a prior flag with its original snippet before applying the signed-off field mask."""
    v=row["fields"]["buyer"]
    if not row["buyer"]:return "Absent"
    if re.search(cr.BAD_PERSON,v.get("person","")):return "Rejected non-person"
    if not cr.owner(v["url"],row["id"]):return "Check employer"
    text=v["excerpt"]
    if v["person"] not in text:return "Check primary evidence"
    page=dict(v,text=text,title=row["company"])
    found=cr.professional(page,row["fields"]["address"].get("city") or "Nürnberg",today,row["company"])
    return next((x["kind"] for x in found if x["person"]==v["person"]),"Unverified association")

def operating_sites(page,profile,cfg):
    """A legal notice alone is insufficient. Require named premises or explicit operations."""
    body=cr.normalized(re.sub(r"[•|]|(?:\+\s*)?\bTel\.?(?!\w)"," ",page["text"]))
    for entity in re.finditer(re.escape(profile["name"]),body,re.I):
        context=body[max(0,entity.start()-80):entity.end()+105]
        suffix=body[entity.end():entity.end()+95].strip(" ,-:")
        m=area_reading.STREET.match(suffix)
        if not m:continue
        town=area_market.place(suffix[m.end():m.end()+27],cfg)
        if not town or not area_market.allowed(town,m["postal"],cfg):continue
        if re.search(r"postfach|beauftragte|zustellung|rechnung|ehemalig|kundenadresse|registersitz|vormals|früher",context,re.I):continue
        nav=page["url"].lower()
        if not (re.search(r"/standorte|/locations|/niederlassungen",nav)
                or re.search(r"Verwaltung:|Produktion:|Hauptsitz:|Zentrale:",context,re.I)
                or re.search(r"aus "+re.escape(town)+r".{0,55}Wir bei ",body,re.I)):continue
        yield f"{m['road']} {m['number']}, {m['postal']} {town}",town,context

def scan(batch,scope,folder,day):
    cfg=lead_permit.Config.model_validate(batch["run"]["config"])
    reviews={v['id']:v for v in records("Reviewed-Workplaces")}
    profiles={v["identity"]:v['profile'] for v in batch["company"]}
    original={r["id"]:r for r in batch["rows"]}
    hints={}
    roles={}
    for domain,row in original.items():
        if row["buyer"]:roles[domain]=previous_role(row,day)
    for domain,pages in materials(folder,batch).items():
        if domain not in scope['domains']:continue
        row=original[domain]
        reviewed=reviews.get(domain)
        if not reviewed and row["local"]:continue
        company=row["company"]
        addr=reviewed["address_value"] if reviewed else ""
        town=area_market.place(addr,cfg) or area_market.core(cfg.city)
        seen=set()
        for page in pages:
            link=page["url"]
            if not link.startswith("https://") or not page.get("retrieved"):continue
            if (lead_facts.iso(page['retrieved']) or date.max)>day:continue
            if HOSTILE.search(page["text"]+" "+page["title"]):continue
            own=cr.owner(link,domain)
            directory=(page.get("origin")=="Archived directory" and cr.owner(link,"keytobavaria.de"))
            if not directory and not own and page.get('origin') not in ("Suggested URL","Independent verification","Independent official source"):continue
            if page.get('origin')=="Suggested URL" and link not in scope["sources"].get(domain,[]):continue
            if not own and page.get('origin')!="Independent verification" and company.split()[0].casefold() not in page["text"].casefold():continue
            if not own and page.get("origin")=="Independent verification":
                if not any(w.casefold() in link.casefold() or (w.casefold() in page["title"].casefold()
                        and cr.is_here(page["title"],town) and cr.is_here(page["text"],town)) for w in company.split() if len(w)>=6):continue
            fingerprint=sha256(cr.normalized(page["text"]).encode()).hexdigest()
            if fingerprint in seen:continue
            seen.add(fingerprint)
            proposals=[]
            if not reviewed and own:
                for address,t,context in operating_sites(page,profiles[domain],cfg):
                    proposals.append(cr.hint(page,"address",address,context,"Workplace","Named premises and operating context",city=t))
                for address,t,context in area_reading.local_address(dict(page,text=cr.normalized(page["text"])),profiles[domain],cfg):
                    proposals.append(cr.hint(page,"address",address,context,"Workplace","Location page and postal code",city=t))
            if own or directory:proposals.extend(cr.site_tables(page,town,day,company,addr))
            if directory:
                for h in proposals:
                    marker=sha256(json.dumps([domain,h],ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:20]
                    hints[marker]=dict(h,identity=domain)
                continue
            proposals.extend(cr.staffing(page,town,day,own))
            for h in cr.meals(page,town,day):
                compact=lambda text:re.sub(r"[^a-z0-9]","",text.casefold().replace("strasse","str"))
                if addr and compact(addr) in compact(h["excerpt"]):h["scope"]="Workplace"
                proposals.append(h)
            if own:proposals.extend(cr.vacancy(page,town,day,company))
            proposals.extend(cr.events(page,town,addr,day))
            if own and (not reviewed or not reviewed["buyer_ref"] or reviewed["role_class"]=="Management referral"):
                proposals.extend(cr.professional(page,town,day,company))
                proposals.extend(cr.leadership(page,day,company))
            if not reviewed or not reviewed["industry_ref"]:
                proposals.extend(cr.activity(page,company))
            for h in proposals:
                marker=sha256(json.dumps([domain,h],ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:20]
                hints[marker]=dict(h,identity=domain)
    return dict(observed=day.isoformat(),run=batch["run"]["id"],suggestions=hints,roles=roles)

def propose(name):
    batch,scope=baseline()
    _,folder=archive()
    data=scan(batch,scope,folder,date.today())
    write(folder/name,data)
    print("Claim proposals",len(data["suggestions"]),Counter(v["field"] for v in data["suggestions"].values()))
    print("Prior flags",len(data["roles"]),Counter(data["roles"].values()))
