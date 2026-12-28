"""Exact, first-party site tables only. A reporting year is never a census date."""
import re
from .discovery import norm


def historical_lead(text,profile,row,city,emit):
    """Keep dated third-party leads in review. Do not infer publication or census dates."""
    from .workforce import NUM, UNIT
    title=norm(row["title"])
    name=norm(re.sub(r"\s+(?:AG|SE|GmbH)$","",profile["name"]))
    if len(name)<3 or name not in title or not re.search(city,text,re.I):
        return
    years={int(v) for v in re.findall(r"\b20\d\d\b",text)}
    past=[v for v in years if v<int(row["retrieved"][:4])-1]
    if not past or len(past)>3:
        return
    for m in re.finditer(r"(?i)(?:über|mehr als|rund|ca\.?) "+NUM+r" "+UNIT,text):
        block=text[max(0,m.start()-110):m.end()+110]
        if (re.search(city,block,re.I) and re.search("standort",block,re.I) and
                not re.search(r"(?i)regional|weltweit|konzern|mehrere|kund\w*|zusammen|standorten",block)):
            emit("archive_staff",m[0],m[0],block,"Dated article context only. Verify employer, workplace and census separately.",
                 True,unit="people",scope="secondary source",context_year=" / ".join(map(str,sorted(past))))


def edition(row):
    head=row["title"]+" "+row["text"][:230]
    if not re.search(r"(?i)umwelterklärung|environmental statement|sustainability report|nachhaltigkeitsbericht",head):
        return None
    match=re.search(r"(?<!\d)20\d\d(?!\d)",row["title"]+" "+row["url"].split("/")[-1]+" "+head)
    if match and int(match[0])<=int(row["retrieved"][:4]):
        return int(match[0])


def tables(text,profile,row,city,emit):
    from .workforce import integer, NUM
    from .subjects import key
    name=profile.get("legal") or profile.get("name")
    year=edition(row)
    if not name or not year:
        return
    if norm(name) in norm(text[:250]):
        for m in re.finditer(r"(?i)Mitarbeiteranzahl (Zentrale|gesamt):\s*("+NUM+r") FTE\b",text):
            emit("capacity",m[0],m[0],m[0],"Workload only. Never count as people.",True,unit="FTE",
                 scope="headquarters" if m[1].lower()=="zentrale" else "company",report_year=year)
    marker=re.compile(r"(?i)\|\s*Standort\s*\|\s*([^|]{3,85}\d+[a-z]?)\s*\|")
    # Explicit column labels survive page breaks. Only a repeated identical
    # heading may intervene. Never carry a guessed column across a changed header.
    for head in re.finditer(r"\|(?:Mitarbeitende|Employees)\s*\|((?:[^|•]{3,90}\|){2,5})",text):
        labels=[s.strip() for s in head[1].strip("|").split("|")]
        before=text[max(0,head.start()-600):head.start()]
        sites=marker.findall(before)
        if (len(set(sites))!=1 or not re.search(city,before,re.I) or len(set(labels))!=len(labels)
                or not all(re.search(r"\b(?:GmbH|AG|KG|SE|Ltd)\b",s) for s in labels)):
            continue
        line=re.match(r"[\s•…\[\]]*\|\s*(?:Anzahl|Employees|Mitarbeitende)\s*\|((?:[^|•]{1,14}\|){2,5})",text[head.end():])
        if not line:
            continue
        values=[s.strip() for s in line[1].strip("|").split("|")]
        if len(values)!=len(labels) or not all(re.fullmatch(NUM,v) and 0<integer(v)<=1000000 for v in values):
            continue
        if sum(key(label)==key(name) and bool(re.search(city,label,re.I)) for label in labels)!=1:
            continue
        for label,value in zip(labels,values):
            own=key(label)==key(name)
            excerpt=before+head[0]+line[0]
            emit("local" if own else "co_tenant",value+" ("+label+")",value,excerpt,
                 "Explicitly labelled report column. No current floor.",scope="site" if own else "separate entity",
                 unit="employees",reported=integer(value),report_year=year,site_evidence=sites[0],
                 independent=True,measurement_date=None,employer=label,entity_table=True)
            if own:
                emit("legal",label,label,excerpt,"Operator in workforce column",operator=True,report_year=year,independent=True)
    # Keep headings and entity labels across repeated page headers, never align naked numbers by position.
    blocks=re.compile(r"(?i)\|\s*((?:Mitarbeitende(?:\s+[A-Z]{2,6})?\s*){1,5})\|([^|]{5,460})\|")
    for block in blocks.finditer(text):
        before=text[max(0,block.start()-640):block.start()]
        markers=list(marker.finditer(before))
        if not markers or not re.search(city,before,re.I):
            continue
        if len({norm(x[1]) for x in markers})!=1:
            continue
        if re.search(r"(?i)geplant|zukünftig|konzern|weltweit|forecast|fte|gesamte gruppe|mehrere standorte",before[-145:]+block[0]):
            continue
        entries=list(re.finditer(r"(?:^|(?<=\)))\s*(?:ca\.\s*)?("+NUM+r")\s+\(([^()]{3,95})\)",block[2]))
        matches=[m for m in entries if key(m[2])==key(name) and re.search(city,m[2],re.I)]
        if len(matches)!=1 or len(entries)!=len(re.findall("Mitarbeitende",block[1],re.I)):
            continue
        for hit in entries:
            if not 0<integer(hit[1])<=1000000:
                continue
            own=hit is matches[0]
            emit("local" if own else "co_tenant",hit[0].strip(),hit[0].strip(),before+block[0],
                 "Operating entity in site table. No current floor." if own else "Separate employer at shared site. Excluded from target.",
                 scope="site" if own else "separate entity",kind="reported headcount",reported=integer(hit[1]),
                 report_year=year,lower=None,upper=None,measurement_date=None,independent=True,unit="employees",
                 site_evidence=markers[-1][1],employer=hit[2],estimate=True,entity_table=True)
            if own and re.search(r"\b(?:GmbH|AG|KG|SE|Ltd)\b",hit[2]):
                emit("legal",hit[2],hit[2],block[0],"Local operator explicitly named in the workforce table",
                     operator=True,report_year=year,independent=True)
