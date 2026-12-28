"""Local public discovery and conservative legal-entity resolution."""
import re
from unicodedata import normalize

from ..campaign import ALIASES
from .provider import destination

SUFFIX = r"(?:GmbH(?:\s*&\s*Co\.?\s*KG)?|AG|SE|KG|UG(?:\s*\(haftungsbeschränkt\))?|eG|KGaA)"
LEGAL = re.compile(r"(?<![\w-])((?:[A-ZÄÖÜ0-9a-z][\w&.+-]*[ \t]+){1,6}"+SUFFIX+r")\b")
DENY = {"kununu","indeed","stepstone","meinestadt","gelbeseiten","northdata","stadtbranchenbuch",
        "wikipedia","jobradar","nuernberg","metropolregionnuernberg","ihk","ausbildung","glassdoor",
        "branchenbuch","stellenanzeigen","jobs","jobware","firmendb","dasoertliche","karriere","implisense","rekruter","aeroleads","join",
        "arbeitsagentur","stellenonline","kimeta","creditreform","companyhouse","jobvector","online-handelsregister"}


def norm(value):
    return re.sub("[^a-z0-9]", "", normalize("NFKC",value).casefold().replace("ä","ae")
                  .replace("ü","ue").replace("ö","oe"))


def brand(name):
    return norm(re.sub(r"\s+"+SUFFIX+r"$","",name,flags=re.I))


def cities(city):
    return tuple(dict.fromkeys([city,*ALIASES.get(city,())]))


def geography(text,cfg):
    city=r"\b(?:"+"|".join(re.escape(c) for c in cities(cfg.city))+r")\b"
    distance=re.search(r"\b(\d{1,3}(?:[.,]\d+)?)\s*km\s+(?:von|from|außerhalb von)\s+"+city,text,re.I)
    if distance:
        return "nearby" if float(distance[1].replace(",","."))<=cfg.radius else "outside"
    if getattr(cfg,"scope","core")=="municipalities" and any(re.search(r"\b"+re.escape(m)+r"\b",text,re.I) for m in cfg.municipalities):
        return "approved"
    return "city" if re.search(city,text,re.I) else "unknown"


def queries(cfg):
    from .strategy import market_queries
    yield from market_queries(cfg)


def legal_names(text,domain):
    stem=norm(domain.split(".")[-2])
    names=[]
    for match in LEGAL.finditer(text):
        words=match[1].split()
        for i in range(len(words)-1):
            name=" ".join(words[i:])
            b=brand(name)
            if len(b)>=3 and (stem.startswith(b) or b.startswith(stem)):
                names.append(name)
                break
    return list(dict.fromkeys(names))


def candidates(rows,cfg):
    found={}
    for row in rows:
        domain=destination(row["url"])
        if not domain or set(domain.split(".")) & DENY:
            continue
        root=".".join(domain.split(".")[-2:])
        text=row["title"]+" • "+row["text"]
        if geography(text,cfg)=="outside" or (geography(text,cfg)!="approved" and not any(norm(c) in norm(text) for c in cities(cfg.city))):
            continue
        names=legal_names(text,root)
        display=names[0] if names else root.split(".")[0].replace("-"," ").title()
        # Directories and job portals can seed discoveries but aren't automatically employers.
        title=norm(row["title"])
        stem=norm(root.split(".")[0])
        own_page=("impressum" in title and bool(re.search(r"\b\d{5}\s+("+ "|".join(cities(cfg.city))+r")\b",text,re.I))
                  or stem in title and bool(re.search(r"(?i)standort|location|hauptsitz|firmensitz|neue[rs]? büro|präsenz",row["title"])))
        if re.search(r"(?i)emails? &|email & phone|jobs at|archives|jobbörse|stellenangebote|business directory|top \d+",row["title"]):
            continue
        if not names and (not own_page or stem not in title or LEGAL.search(text)):
            continue
        if len(brand(display))<3:
            continue
        item=found.setdefault(root,dict(id=root,name=display,legal=None,aliases=[],seeds=[],ambiguous=False))
        item["seeds"].append(row)
        item["aliases"]=list(dict.fromkeys(item["aliases"]+names))
        if item["aliases"]:
            item["legal"]=item["name"]=item["aliases"][0]
            item["ambiguous"]=len({norm(n) for n in item["aliases"]})>1
    seen=set()
    for item in sorted(found.values(),key=lambda x:(not x["legal"],x["ambiguous"],-len(x["seeds"]))):
        key=norm(item["name"])
        if key not in seen:
            seen.add(key)
            yield item


def discover(job,cfg,provider):
    from .screening import plan
    from .strategy import resolve
    rows=[]
    stats=[]
    seen=set()
    for channel,query in plan(cfg):
        if query in seen:
            continue
        seen.add(query)
        batch=provider.request(job,"search",{"query":query})
        rows.extend(dict(r,channel=channel) for r in batch)
        stats.append(dict(channel=channel,hits=len(batch),**job.get("request_stats",{})))
        if cfg.preview or (cfg.target==1 and resolve(rows,cfg,job,None,0)[0]):
            break
    profiles,audit=resolve(rows,cfg,job,provider,limit=0 if cfg.preview else cfg.resolution_requests)
    if not audit:
        audit.append(dict(reason="No usable results",outcome="Rejected"))
    offset=0
    for request in stats:
        chunk=audit[offset:offset+request["hits"]]
        retained={p["id"] for p in profiles}
        request["retained"]=len({domain for a in chunk for domain in
            [a.get("employer"),*a.get("matched_domains",[])] if domain in retained})
        offset+=request["hits"]
    audit[0]["channel_requests"]=stats
    job["screening"]=audit
    return profiles


def extend(job,cfg,provider,existing,count):
    from .strategy import resolve
    seen={p["id"] for p in existing}
    aliases={norm(p["name"]) for p in existing}
    results=[]
    for query in list(queries(cfg))[:6]:
        batch=provider.request(job,"search",{"query":query})
        matches,_=resolve(batch,cfg,job,provider,limit=0)
        for item in matches:
            if item["id"] in seen or norm(item["name"]) in aliases or item["ambiguous"]:
                continue
            if not item["ceiling"]:
                continue
            seen.add(item["id"])
            aliases.add(norm(item["name"]))
            results.append(item)
            if len(results)>=count:
                return results
    return results
