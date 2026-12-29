"""Constrained interpretations of evidence. No browser-supplied speech or appointment facts."""
import re

from ..core import Problem
from ..voice.evidence import identify, normalized, UNTRUSTED, withdrawn
from .outcome import derive, decision


def choices(data):
    """Offer only matching buyer references, never the entire list of turns."""
    result = {}
    def add(key, value, turn):
        if turn in data["user_turns"]:
            result.setdefault(key, []).append(dict(value=str(value),turn=turn))
    for k,f in data["facts"].items():
        if k not in ("home","canteen","refused","menu","switching"):
            add(k, "External" if k=="provider" else f["value"], f["turns"][-1])
    for key,ref in (("employees","employee_turn"),("attendance","attendance_turn")):
        if data["evidence"][key] and key not in result:
            add(key,data["evidence"][key],data["evidence"][ref])
    if data["evidence"]["canteen"]:
        add("arrangement","Workplace canteen",data["evidence"]["canteen"])
    if data["evidence"]["home"]:
        add("arrangement","Packed lunches",data["evidence"]["home"])
    for item in data["objections"]:
        add("objection", item["title"], item["turn"])
        if item["title"]=="Canteen" and data["evidence"]["canteen"] and item["turn"]!=data["evidence"]["canteen"]:
            add("arrangement","Workplace canteen",item["turn"])
    for action,fields in (
        ("Check menu options",("menu","meal","cuisine")),
        ("Clarify attendance",("attendance","frequency")),
        ("Review affordability",("price","contribution","budget","employee_share")),
        ("Compare lunch arrangements",("provider","arrangement","canteen")),
        ("Verify commercial requirements",("interest","authority")),
        ("Review catering coverage",("late_shift","canteen"))):
        for field in fields:
            if field in data["facts"]:
                add("next",action,data["facts"][field]["turns"][-1])
    return result


def validate(data,changes):
    options=choices(data)
    edits=dict(changes.get("details",{}))
    sources=changes.get("sources",{})
    if set(sources)!=set(changes).intersection({"employees","attendance"}):
        raise Problem(409,"source","Cite the buyer turn for each workplace figure.")
    for key,n in sources.items():
        edits[key]=dict(value=str(changes[key]),turn=n)
    for name,edit in edits.items():
        if data["stopped"] and name in ("next","interest"):
            raise Problem(409,"action","A refusal closes the opportunity.")
        if edit not in options.get(name,[]):
            raise Problem(409,"source","The selected speech does not support this field and value.")


def interpretations(turns):
    """Closed vocabulary of local ASR substitutions, applied only to buyer speech."""
    fixes=[]
    for i,t in enumerate(turns):
        s=normalized(t.content)
        if t.role!="user" or UNTRUSTED.search(s):
            continue
        def offer(old,new):
            fixes.append(dict(turn=i+1,original=old,replacement=new))
        if (re.search(r"\bcampaign (?:closes?|shuts?)\b",s)
                and any("canteen" in normalized(p.content) for p in turns[max(0,i-3):i])):
            offer("campaign","canteen")
        if (re.search(r"\btesting\b",s) and re.search(r"\b(try|trying|simulat\w*|interested)\b",s)
                and any(p.role=="agent" and re.search(r"\btasting\b",normalized(p.content))
                        for p in turns[max(0,i-1):i+2])):
            offer("testing","tasting")
    return fixes


def reassess(turns, persona, live, accepted):
    if withdrawn(turns):
        raise Problem(409,"consent","Consent withdrawn.")
    options=interpretations(turns)
    if len(set(accepted))!=len(accepted) or not set(accepted)<=set(range(len(options))):
        raise Problem(409,"source","Select a listed interpretation.")
    interpreted=list(turns)
    for index in accepted:
        option=options[index]
        i=option["turn"]-1
        text=re.sub(r"\b"+option["original"]+r"\b",option["replacement"],interpreted[i].content,flags=re.I)
        interpreted[i]=interpreted[i].model_copy(update={"content":text})
    if live:
        live=live.model_copy(update={"evidence":identify(interpreted)})
    proposed=derive(interpreted,persona,live=live)
    if proposed["proof"] and len(options)!=len(accepted):
        proposed["proof"]=None
        proposed["validation"]["issues"].append("Verify the outstanding audio interpretations first.")
    if not proposed["stopped"] and not proposed["proof"] and proposed["validation"]["issues"]:
        proposed["commercial"]["action"]="Review outstanding evidence before any booking."
    return proposed, options


def values(data, changes):
    fields={k:f["value"] for k,f in data["facts"].items()}
    for key in ("employees","attendance"):
        fields[key]=changes.get(key,data["evidence"][key])
    fields.update({k:v["value"] for k,v in changes.get("details",{}).items()})
    return fields


def proposed_view(data, changes, book):
    validate(data,changes)
    status,action,summary=decision(data,changes,book)
    return dict(status=status,action=action,summary=summary,changes=changes,
                **{k:data[k] for k in ("commercial","facts","evidence","validation","objections",
                                       "proof","extra","references","stopped","user_turns")})
