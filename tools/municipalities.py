"""Offline German municipal markets. No delivery or boundary inference."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path
import re
import unicodedata

from app.core import Problem
from app.campaign import ALIASES

DATA=Path(__file__).with_name("gv100.json")
DIGEST="0cd97c2a1427e3699c52c6eab265dd003484bf94c833290f764bfa7c093a6cee"
ENGLISH={v[0]:k for k,v in ALIASES.items()}


def clean(s):
    return " ".join(re.sub(r"[^\w -]"," ",unicodedata.normalize("NFC",s)).split())


def fold(s):
    return " ".join(unicodedata.normalize("NFC",s).strip().casefold().split())


def forms(s):
    name=fold(s)
    return {name,name.translate(str.maketrans({"ä":"ae","ö":"oe","ü":"ue"})),
            "".join(c for c in unicodedata.normalize("NFD",name) if not unicodedata.combining(c))}


@lru_cache(maxsize=1)
def catalogue():
    raw=DATA.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=DIGEST:raise OSError()
    data=json.loads(raw)
    index={}
    markets={}
    names={}
    for ags,full,post,multi in data["towns"]:
        native=full.split("/")[0].strip() if ags=="12052000" or " / " in full else full
        if not re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+)*",native):
            if native!="Frankfurt (Oder)":continue
        name=ENGLISH.get(native,clean(native))
        if not 2<=len(name)<=48:continue
        state=data["states"][ags[:2]]
        district=clean(data["districts"][ags[:5]].split(",")[0])
        names.setdefault(fold(name),[]).append(dict(ags=ags,city=name,local=native,country="DE",state=state,
               district=district,seat=post,multi=multi,edition="GV100AD 2025"))
    for group in names.values():
        for m in group:
            aliases={m["city"],m["local"],*ALIASES.get(m["city"],())}
            if m["city"]=="Hannover":aliases.add("Hanover")
            if m["city"].startswith("Frankfurt "):aliases.add("Frankfurt")
            if len(group)>1:
                m["city"]+=" "+m["district"]
                aliases.add(m["city"])
            m["disambiguated"]=len(group)>1
            if len(m["city"])>48:continue
            for alias in aliases:
                for k in forms(alias):index.setdefault(k,{})[m["ags"]]=m
            markets[m["ags"]]=m
    return index,markets


def resolve(value):
    try:index,_=catalogue()
    except (OSError,ValueError,KeyError):
        raise Problem(503,"directory","The offline municipality register is unavailable. Restore the reviewed file and retry. Saved leads remain accessible.") from None
    matches=list(index.get(fold(value),{}).values())
    if not matches and len(fold(value))>=4:
        options=search(value)
        if len(options)>1:
            raise Problem(422,"city","Use the full municipality name · "+" / ".join(options[:6]))
    if not matches:
        raise Problem(422,"city","No supported German municipality matched. Use the complete official name or choose a saved market. No research was started.")
    if len(matches)!=1:
        raise Problem(422,"city","Ambiguous name. Enter the municipality and district as shown · "+" / ".join(sorted(m["city"] for m in matches)[:9]))
    return dict(matches[0])


def search(q):
    index,entries=catalogue()
    prefix=fold(q)
    ids=dict.fromkeys(i for name,ids in index.items() if prefix and name.startswith(prefix) for i in ids)
    return sorted({entries[i]["city"] for i in ids})[:30]

