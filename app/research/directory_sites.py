"""Replay a location-labelled directory without promoting snippets to confirmed facts."""
from collections import defaultdict
import re
from .provider import destination
from .evidence import HOSTILE
from .discovery import cities, norm


def candidates(pages,cfg):
    """Join numeric snippets only to the same directory URL and named record."""
    grouped=defaultdict(list)
    for i,p in enumerate(pages):
        if (destination(p["url"])=="keytobavaria.de" and "/firmendetails/" in p["url"]
                and not HOSTILE.search(p["text"])):
            grouped[p["url"]].append((i,p))
    for url,versions in grouped.items():
        labels={}
        for i,p in versions:
            name=re.match(r"^# ([^#•]{2,130}) ##",p["text"])
            values=re.findall(r"(?<![\d.,])(\d{1,6})\s+Beschäftigte\s+\(Standort\)",p["text"])
            if name:
                for value in values:
                    labels.setdefault((name[1],int(value)),i)
        if len(labels)!=1:
            continue
        (name,value),number_source=next(iter(labels.items()))
        location={}
        for i,p in versions:
            text=p["text"].replace(" • "," ").replace("...] ","")
            if norm(name) not in norm(text):
                continue
            for addr in re.finditer(r"Straße\s+(.{2,85}?)\s+PLZ\s*/\s*Ort\s+(\d{5})\s+([\w-]+)(?=\s+Landkreis|\s+Reg\.|$)",text):
                location.setdefault(addr.groups(),i)
        if len(location)!=1:
            continue
        (street,postcode,city),address_source=next(iter(location.items()))
        if city.casefold() not in {x.casefold() for x in cities(cfg.city)}:
            continue
        page=pages[number_source]
        yield dict(employer=name,street=street,postcode=postcode,municipality=city,quantity=value,
                   scale_screen=value>=cfg.minimum,classification="Directory site indication • undated",
                   industry=page["text"].split(" ##")[1].split(" -")[0].strip()[:125],
                   number_source=number_source,address_source=address_source,url=url,
                   retrieved=page["retrieved"],published=page.get("published"),
                   confirmed_current=False,eligible=False,qualified=False)
