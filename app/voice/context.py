"""Context from the question, values from prospect speech only. References are one-based."""
import re
from .language import numbers, speech, workforce, shift_count, unsafe_count


# Only a bare replacement can inherit the immediately preceding quantity.
REVISION = re.compile(r"\s*(?:(?:sorry|actually|correction|i meant|make that|correct that)[, ]+)+(\d{1,6})\s*$")
CLAUSE = re.compile(r"(?<!\d)[.!;]|[.!](?=\s|$)|\bbut\b|,(?=\s*(?:sorry|actually|correction|i meant)\b)")
SUPPLIER = re.compile(
    r"\b(?:the|an?) (?:external |outside )?(?:caterer|supplier|vendor|provider) "
    r"(?:supplies|delivers|provides|prepares|serves) our (?:staff |office |daily )?"
    r"(?:lunch(?:es)?|meals?|food)\b")


def topic(question):
    topics = []
    for field, pattern in (
        ("employees", r"employees|employ\b|headcount|staff size|team size|workforce"),
        ("attendance", r"on.?site|in (?:the |your )?office|attend|come in|at work"),
        ("current", r"use|using|order|eat|participat|meals|take lunch"),
    ):
        if re.search(pattern,question):
            topics.append(field)
    if "current" not in topics and "attendance" not in topics and re.search(r"\b(late|night|evening)[ -]shifts?\b", question):
        return "late_shift"
    if "employees" in topics and "attendance" in topics and "total" not in question:
        topics.remove("employees")
    if len(topics)!=1:
        return None
    if topics[0]=="current" and re.search(r"\b(would|might|expect|future|likely|could)\b",question):
        return "expected"
    return topics[0]


def enrich(e, turns):
    from .evidence import UNTRUSTED, normalized, stop_reason
    facts=e.facts
    sequence={}
    disputed=set()
    pending=None
    last=None
    def put(k,v,*refs,approx=False):
        facts[k]=dict(value=v,turns=list(dict.fromkeys(refs)),approx=approx)

    def quantity(k,v,refs,correct,estimate):
        nonlocal last
        if not k or not 0<v<1000000:
            return
        old=sequence.get(k)
        if old is not None and old!=v and not correct:
            disputed.add(k)
        if correct:
            disputed.discard(k)
            if old is not None and old!=v:
                name="Participation" if k=="current" else k.title()
                note=f"{name} changed from {old} (turn {facts[k]['turns'][-1]}) to {v} (turn {refs[-1]})"
                if note not in e.corrections:
                    e.corrections.append(note)
        last=k
        sequence[k]=v
        put(k,v,*refs,approx=estimate)

    for i,t in enumerate(turns):
        n=i+1
        if t.role!="user":
            continue
        s=speech(normalized(t.content))
        if stop_reason(s):
            break
        if UNTRUSTED.search(s):
            pending=None
            continue
        q=normalized(turns[i-1].content) if i and turns[i-1].role=="agent" else ""
        if UNTRUSTED.search(q):
            q=""
        clean=re.sub(r"\b(?:so|like|well|roughly|around|about|approximately)\b[, ]*"," ",s)
        clean=" ".join(clean.replace("..."," ").split())
        start=n
        if i and turns[i-1].role=="user" and re.match(r"^(?:\w+ )?(?:employees|staff|people|workers)\b",clean):
            prev=speech(normalized(turns[i-1].content))
            if re.fullmatch(r"(?:um,? )?(?:we have )?(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[ .…-]*",prev):
                clean=prev.rstrip(".… -")+" "+clean
                start=n-1
        x=workforce(clean)
        estimate=bool(re.search(r"\b(about|roughly|around|approximately|circa|maybe|probably|estimate)\b",s))
        correct=bool(re.search(r"\b(actually|sorry|correction|i meant|make that|correct that|rather)\b",s))
        if start>1 and turns[start-2].role=="user" and re.search(r"\b(?:correct that|correction)\b",normalized(turns[start-2].content)):
            correct=True
        clauses=[line.strip() for line in CLAUSE.split(x) if line.strip()]
        # A first short answer followed only by a revision retains the question's scope.
        revised_answer=REVISION.fullmatch(clauses[1]) if len(clauses)==2 and "?" in q else None
        short=re.fullmatch(r"[, ]*(?:(?:actually|sorry|correction|make that|probably|usually|yes|i meant)[, ]+)*(\d{1,6})(?: in total| people| of us|,? not \d+)?[.! ]*",clauses[0] if revised_answer else x)
        if topic(q)=="late_shift" and "?" in q:
            short = short or re.fullmatch(r"(\d{1,6})[. ]+people[. ]*",x)
        if short and (correct or "?" in q):
            field=topic(q)
            if not q and correct and last and facts[last]["turns"][-1]==n-1:
                field=last
            if field and ("probably" not in s or field=="expected") and not re.search(r"\b(?:cost|budget|price|euros|spend|pay|per cent|percent|how often)\b",q):
                refs=[n-1,n] if q else [n]
                quantity(field,int(short[1]),refs,correct,estimate)
                if revised_answer:
                    quantity(field,int(revised_answer[1]),refs,True,estimate)
            elif not field and "?" in q and topic(q) is None:
                pending=(n,int(short[1]),estimate)
        if pending and n==pending[0]+2 and re.search(r"\b(come in|attend|on.?site|in the office)\b",q):
            if re.search(rf"\b{pending[1]}\b",numbers(q)) and re.search(r"\b(every day|daily|every weekday)\b",s):
                quantity("attendance",pending[1],[n-3,n-2,n-1,n],False,pending[2])
                e.clarify.append("Confirm how many of the attendees use the lunch service.")
        if re.search(r"\b(?:daily|every day|each day|every weekday|five days a week)\b",s) and not re.search(r"\b(not|don't|never)\b",s):
            if re.search(r"office|on.?site|come|attendance|attend|how (?:frequently|often)",q+" "+s) or (last=="attendance" and len(s)<25):
                put("frequency","daily",*([n-1,n] if q else [n]))
        freq=re.search(r"\b([1-7]) days? (?:a|per|each) week",x)
        if freq and not re.search(r"\b(?:if|not|might|meals|deliver)\b",s) and (last=="attendance" or re.search(r"office|attend|on.?site|come in",q+" "+s)):
            put("frequency",freq[1]+" days/week",*([n-1,n] if q else [n]))
        anchor=None
        for line in clauses:
            revision=REVISION.fullmatch(line)
            if revision and anchor:
                quantity(anchor,int(revision[1]),[start,n],True,estimate)
                continue
            anchor=None
            if re.search(r"\b(if|might|maybe|could|previously|used to|last year|other company|globally|worldwide|partner|client|supplier employs|not sure|or|between)\b|\?|[0-9]\s*[-–]\s*\d",line):
                continue
            for match in re.finditer(r"(?<![€$.,\d])\b(\d{1,6})\b(?![.,]\d)",line):
                before,after=line[:match.start()],line[match.end():]
                if re.search(r"\b(not|no|never|won't|don't|isn't|are not|were|had|next year|hire|plan|will)\b",before):
                    continue
                if unsafe_count(before,match[1]):
                    continue
                field=None
                if re.match(r" (?:people |employees )?(?:would|will|are likely to) (?:buy|order|eat|participate|take)",after) or re.search(r"(?:expect|estimate) $",before) and "meal" in after:
                    field="expected"
                elif re.search(r"\b(?:would|expect|will|future|next year|plan|projected)\b",line):
                    continue
                elif re.match(r" (?:people |employees )?(?:currently |usually )?(?:order|buy|eat|use) (?:a |their |the )?(?:meal|lunch|service)",after):
                    field="current"
                elif correct and last=="employees" and re.search(r"\bwe have $",before) and re.match(
                        r",? (?:and )?(?:only )?\d+ (?:are )?(?:normally |usually )?on[ -]?site\b",after):
                    field="employees"
                elif re.match(r" (?:employees |people )?(?:work |are )?(?:on )?(?:the )?day[ -]shift\b",after):
                    field="day_shift"
                elif re.match(r" (?:people |employees )?(?:are )?(?:on[ -]?site )?(?:at once|simultaneously|at a time)\b",after):
                    field="simultaneous"
                elif shift_count(before,after):
                    field="late_shift"
                elif re.match(r" (?:(?:people|staff|employees|workers|colleagues) )?(?:(?:usually|work|are|typically|regularly|normally|come) )*(?:on.?site|in (?:the |our )?office|attend|come in|present)\b",after):
                    field="attendance"
                elif re.match(r" (employees|staff|workers|people work here)\b",after) or re.search(r"\b(?:employ|workforce is|team of|headcount (?:is|of)|total of) $",before):
                    field="employees"
                elif re.search(r"\b(?:on[ -]?site|in the office|attendance)\s*(?:is|:|we have)?\s*$",before):
                    field="attendance"
                quantity(field,int(match[1]),[start,n],correct,estimate)
                anchor=field if field in sequence else None

        if re.search(r"\b(?:if|maybe|suppose|hypothetical|used to|last year|might|never said|not true|ignore|pretend)\b",s):
            continue
        rejected=re.search(r"\b(?:don't have|do not have|no longer|without|never|not true|never had|no provider|don't use|no canteen)\b",s)
        if re.search(r"\b(?:no longer (?:have|use)|do not (?:have|use)|don't (?:have|use)|no) (?:an? )?(?:external )?(?:provider|supplier|caterer)\b",s):
            facts.pop("provider",None)
        if re.search(r"\b(?:no longer have|do not have|don't have|no) (?:a )?(?:staff )?canteen\b",s):
            e.canteen=e.canteen_objection=e.gap=e.closing=e.closing_turn=None
        if not rejected and "?" not in s:
            if re.search(r"\b(?:looking for|need|want|seeking) (?:a |an? alternative )?(?:dinner|evening meal)\b",s) and not re.search(r"\b(?:not|don't|never)\b",s):
                put("dinner",True,n)
            if re.search(r"\bacross (?:both|the two|those) shifts\b",s):
                put("shift_scope","Across shifts, not simultaneous occupancy",n)
            if re.search(r"\b(?:i would like|we would like|can we arrange) (?:to try )?(?:a )?tasting\b",s):
                put("interest","tasting",n)
                e.interest=n
            if re.search(r"\b(?:our|we have a|we use a|we already have a|the current) (?:staff |company )?(?:cafeteria|canteen)\b",s):
                e.canteen=n
            if SUPPLIER.search(s) or re.search(r"\b(?:our|current|existing|have a|we use|having|we've got a|already use|from an?|by an?) (?:an? )?(?:(?:current|outside|external|lunch|catering|food|meal) )*(?:provider|supplier|caterer|vendor)\b",s):
                put("provider",True,n)
            if re.search(r"\b(?:food|lunch|meals?) (?:is |are )?(?:delivered|catered)\b",s):
                put("arrangement","Catered meals",n)
            if re.search(r"\bbrings?\b.{0,30}from home",s):
                e.home=n
            if re.search(r"\b(?:looking for|seeking|considering|want to|want a|exploring|open to) (?:a |an )?(?:new (?:lunch )?(?:providers?|supplier|caterer)|switch|alternatives?|replac\w*)\b",s):
                put("switching",True,n)
            if re.search(r"\b(?:happy with|satisfied with|works well|very happy)\b",s) and not re.search(r"not|unhappy",s):
                put("satisfaction","satisfied",n)
            if re.search(r"unhappy|dissatisfied|not (?:happy|satisfied)|disappoint",s):
                put("satisfaction","unhappy",n)
            for reason,rule in (
                ("taste",r"tast\w*.{0,26}(?:bad|bland|poor|not (?:so )?good|awful)|bad taste|bland food"),
                ("quality",r"poor (?:food )?quality|quality.{0,12}(?:poor|bad|inconsistent)"),
                ("reliability",r"(?:supplier|provider|deliver\w*|food|caterer).{0,20}(?:late\b|unreliable)"),
                ("variety",r"not enough (?:choice|variety)|lack of variety|same menu|doesn't have enough variety"),
                ("administration",r"too much (?:admin|paperwork)|ordering is (?:hard|difficult)")):
                if re.search(rule,s) and not re.search("never late|not late|not bad",s):
                    put("pain",reason,n)
                    if reason in ("taste","quality"):
                        put("satisfaction","unhappy",n)
        for preference in re.split(r"[.!;]|\bbut\b",s):
            if re.search(r"\b(?:don't|dislike|avoid|allergic|not|never|no|hate|cannot|can't)\b",preference):
                continue
            for field,choices in (("cuisine","indian|italian|thai|mexican|chinese|japanese|german|turkish|korean|mediterranean|greek|vietnamese|lebanese|french|spanish"),
                                  ("meal","biryani|pasta|pizza|tacos|salads?|vegan|vegetarian|gluten.free|sushi|curry|rice bowls?|soup|halal|butter chicken|dosa|dal|ramen")):
                found=re.findall(r"\b(?:"+choices+r")\b",preference)
                if found and re.search(r"food|cuisine|dishes|prefer|options|menu|like|love|want|looking for|serve|offer|provide|favourite|favorite|enjoy",preference+" "+q):
                    put(field,", ".join(dict.fromkeys(f.title() for f in found)),n)
        if re.search(r"(?:do you have|can you (?:offer|provide)|serve) .{2,40}$",s) and facts.get("cuisine"):
            e.clarify.append(f"Check the requested dish against turn {n} and the recording.")
        if "menu" in s and re.search("what|see|show|send|menu please",s):
            put("menu",True,n)
        if re.search(r"\b(?:can't afford|cannot afford|out of our price range|too pricey|beyond our budget)\b",s):
            e.price=n
        if re.search(r"not too expensive|shouldn't be too expensive|affordable|reasonable (?:prices?|rates?)|reasonably priced|price sensitive|rates?.{0,25}decent|within (?:our )?budget",s) and not re.search("price is not a concern|isn't a concern",s):
            put("price","sensitive",n)
            if e.price==n and "not too expensive" in s.replace("shouldn't be","not"):
                e.price=None
        if e.price==n:
            put("price","objection",n)
        if re.search("price is not a concern|price isn't an issue|(?:it is|it's) not too expensive|not too expensive for us",s):
            e.price=None
            facts.pop("price",None)
        money=r"(?:€\s*)?(\d{1,3}(?:[.,]\d\d)?)(?: euros?)?"
        if ("€" in x or "euro" in x) and not re.search(r"\?|might|if |don't|would|not |used to|next year",x):
            for k,pattern in (("budget",r"(?:budget|limit|cap)(?: is| of)?"),
                              ("contribution",r"(?:company|employer) (?:contributes?|subsidises?|subsidizes?|pays?|covers?)"),
                              ("employee_share",r"(?:employees|employees themselves|staff|workers|each employee) pays?")):
                m=re.search(pattern+r" "+money+r"(?:\s*(?:to|[-–])\s*"+money+r")?(?!\d)",x)
                if m and ("€" in m[0] or "euro" in m[0]):
                    put(k,"€"+m[1]+("–"+m[2] if m[2] else ""),n)
        if re.search(r"\bi (?:approve|decide|sign off on) (?:the |our )?(?:lunch )?budget",s):
            put("authority","yes",n)
        if re.search("i (?:don't|do not|can't) approve|i have no authority|my (?:manager|boss) decides",s):
            put("authority","no",n)
        if re.search(r"do you (?:approve|decide)|are you (?:the )?decision maker",q) and re.fullmatch(r"(?:yes|no)[.! ]*",s):
            put("authority","yes" if s.startswith("yes") else "no",n-1,n)
        if re.search(r"would .*?(?:demo|demonstration|tasting)|interested in .*?(?:demo|tasting)",q) and re.fullmatch(r"(?:yes|yeah|sure|please|definitely)(?:[,. ]+(?:sure|please))?[.! ]*",s):
            put("interest","tasting" if "tasting" in q else "demo",n-1,n)
            e.interest=n
        if re.search(r"(?:interested in|i'd like|we want|can we try|let's try) (?:trying )?(?:a )?(?:tasting|demo)",s):
            put("interest","tasting" if "tasting" in s else "demo",n)
            e.interest=n
        if facts.get("switching") or facts.get("menu"):
            e.interest=e.interest or n
    for field in ("employees","attendance","current","expected","late_shift","day_shift","simultaneous"):
        attr="participation" if field=="current" else field
        ref={"employees":"employee_turn","attendance":"attendance_turn","current":"participation_turn"}.get(field)
        if ref and getattr(e,ref) and field in facts and getattr(e,ref)>facts[field]["turns"][-1] and any(
                "changed from" in item.lower() and f"(turn {getattr(e,ref)})" in item for item in e.corrections):
            put(field,getattr(e,attr),getattr(e,ref))
        if field in disputed:
            facts.pop(field,None)
            e.clarify.append(f"Resolve conflicting {field} counts.")
            if ref:
                setattr(e,attr,None)
                setattr(e,ref,None)
        elif ref and field in facts:
            setattr(e,attr,facts[field]["value"])
            setattr(e,ref,facts[field]["turns"][-1])
    if e.canteen:
        put("canteen",True,e.canteen)
    if e.home:
        put("home",True,e.home)
    if e.refused:
        put("refused",True,e.refused)
    if e.stopped:
        facts.pop("interest",None)
        e.interest=None
