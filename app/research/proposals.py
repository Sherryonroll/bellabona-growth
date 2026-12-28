"""Pass only one bounded public passage to the local extractor."""
import re
from hashlib import sha256
from .provider import destination


def passage(profile,row,cfg):
    domain=profile["id"]
    host=destination(row["url"])
    if row["source"]!="extract" or not (host==domain or host.endswith("."+domain)):
        return None
    from .evidence import HOSTILE
    if not row["text"] or HOSTILE.search(row["text"]+" • "+row["title"]):
        return None
    text=row["text"]
    if len(text)>1200:
        terms=r"(?i)\d+\s+(mitarbeit|beschäftigt|employees|personen)|kantine|zuschuss|umgezogen|eröffnet|personal|HR |office manager|workplace|leitung|verantwort"
        hit=re.search(terms,text)
        pos=max(0,hit.start()-260) if hit else 0
        text=text[pos:pos+1200]
    ref=sha256((domain+"\n"+row["url"]+"\n"+text).encode()).hexdigest()[:16]
    return dict(document=ref,employer=profile.get("legal") or domain,city=cfg.city,title=row["title"][:120],
                published=row["published"],retrieved=row["retrieved"][:10],text=text)


def bind_role(p,profile,row,cfg):
    """Independently verify a proposed subject in an explicit responsibility clause."""
    from . import context
    from .discovery import geography
    legal=profile.get("legal")
    if not legal or p.field!="buyer" or not re.fullmatch(context.PERSON,p.value):
        return None
    if not re.search(r"/(team|leitung|management|people|about|leadership|unternehmen)(/|$)",row["url"]):
        return None
    for part in row["text"].split("•"):
        text=part.strip()
        if (p.quote not in text or legal not in text or context.other_employer(text,profile)
                or re.search(context.JOB+"|"+context.FORMER+r"|\b20\d\d\b|nicht|kein|Kunde|client|not ",text,re.I)):
            continue
        name=re.escape(p.value)
        match=re.search(r"(?:\b"+name+r" (?:leitet|verantwortet|heads|oversees) |"
                        r"(?:verantwortet|leitet) "+name+r" )(?:das |die |den |the )?("+context.ROLE+r")\b",text)
        if not match:
            match=re.search(r"\bBei "+re.escape(legal)+r" ist "+name+
                            r" für (?:die |das |den )?("+context.ROLE+r") zuständig\b",text)
        if not match or match[0] not in p.quote:
            continue
        scope="local" if geography(text,cfg)=="city" else "company"
        if scope!=p.scope or not re.search("office|people|personal|HR |facility|workplace|procurement|einkauf",match[1],re.I):
            return None
        ref=sha256((row["url"]+text+"buyer"+match[0]).encode()).hexdigest()[:16]
        return dict(field="buyer",value=p.value+" · "+match[1],span=match[0],excerpt=text,ref=ref,
                    url=row["url"],title=row["title"],published=row["published"],retrieved=row["retrieved"],
                    source="extract",status="review",reason="Verified explicit responsibility clause",
                    person=p.value,role=match[1],scope=scope,employer=legal,identity_supported=True,
                    current_role=True,relationship=True,site_relevance=scope=="local",role_family=match[1],
                    strong=True,direct=True,relevant=True,authority="Unconfirmed",relevance="Department responsibility")


def validate(p,packet,row,profile,cfg,items):
    if p.uncertain or p.document!=packet["document"] or p.employer!=packet["employer"]:
        return None
    if p.quote not in packet["text"] or p.quote not in row["text"]:
        return None
    for c in items:
        if c["url"]!=row["url"] or c["source"]!="extract" or c["field"]!=p.field:
            continue
        expected=c.get("person",c["value"])
        scope="company" if p.field in ("industry","employer_lunch") else "local"
        if p.field=="buyer":
            scope=c["scope"]
        if (p.value==expected and c.get("event")==p.date and scope==p.scope and c["span"] in p.quote
                and c["excerpt"] in row["text"] and (c["status"]=="supported" or c.get("strong"))):
            return c
    if not p.date:
        return bind_role(p,profile,row,cfg)
    return None


TOPICS={
    "contact":("A local workplace contact may help clarify responsibility.",
               "Purchasing authority and current remit need confirmation.","Check the current department directory."),
    "site":("Site size or a recent change may affect weekday attendance.",
            "Daily occupancy and demand are unknown.","Verify the headcount and attendance at this site."),
    "coverage":("The benefit may affect the need for additional lunch options.",
                "Eligibility, shifts and gaps are unknown.","Check who is covered at the site.")
}


def interpretation(items):
    for c in items:
        if c.get("hypothesis") in TOPICS and c["status"]=="supported":
            implication,unknown,action=TOPICS[c["hypothesis"]]
            return dict(ref=c["ref"],observation=c["value"],potential=implication,unknown=unknown,action=action)
    return None


def augment(profile,rows,cfg,items,judge,limit):
    from .model import Proposals
    checks=[]
    seen=set()
    for row in rows:
        if len(checks)>=limit:
            break
        packet=passage(profile,row,cfg)
        if not packet or packet["text"] in seen:
            continue
        seen.add(packet["text"])
        result=judge(packet)
        check={"status":result.get("status"),"document":packet["document"],"ms":result.get("ms"),"decisions":[]}
        checks.append(check)
        if check["status"]!="ok":
            continue
        try:
            candidates=Proposals.model_validate({"claims":result["claims"]}).claims
        except (ValueError,TypeError,KeyError):
            check["status"]="invalid"
            continue
        for p in candidates:
            claim=validate(p,packet,row,profile,cfg,items)
            check["decisions"].append(claim["ref"] if claim else None)
            if not claim:
                continue
            if claim not in items:
                claim["ai_added"]=True
                items.append(claim)
            claim["model"]="Independent proposal matched"
            if p.hypothesis=={"buyer":"contact","local":"site","move":"site","hiring":"site","address":"site",
                             "lunch":"coverage","employer_lunch":"coverage"}.get(p.field):
                claim["hypothesis"]=p.hypothesis
    return checks
