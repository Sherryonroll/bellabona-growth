"""Tavily REST only. Never fetch, follow, log or render arbitrary provider destinations."""
import hashlib
import json
import re
import time
from threading import Lock
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Protocol
from urllib.parse import urlsplit

import httpx

from .store import Jsonb, guard, tx


class Gap(Exception):
    """Fixed, safe operator message."""


class Retry(Gap):
    def __init__(self, wait):
        super().__init__("Provider rate limit. Retry scheduled.")
        self.wait = wait


class Provider(Protocol):
    def request(self, job, endpoint: str, payload: dict) -> list[dict]: ...


def clean(value, size=600):
    value = str(value or "")[:100000]
    value = re.sub(r"(?is)<(script|style).*?</\1>|<[^>]{0,500}>|\]\(https?://[^)]{1,1000}\)", " ", value)
    value = re.sub(r"[\x00-\x1f\u202a-\u202e\u2066-\u2069]|\S+@\S+|(?:\+49|0049|\b0\d{2,5}[/ -])[\d()/ .-]{5,}", " ", value)
    return " ".join(value.replace("*", "").replace("[", "").split())[:size]


def destination(url):
    if isinstance(url,str) and "?" in url:
        from .sources import canonical
        if canonical(url)!=url:
            return ""
        url=url.split("?",1)[0]
    if not isinstance(url,str) or len(url)>420 or not re.fullmatch(
            r"https://[A-Za-z0-9.-]+(?:/[\w./~%-]*)?",url):
        return ""
    host = urlsplit(url).hostname or ""
    if not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]{0,61}\.)+(?:de|com|net|org|eu|io|at|group)",host):
        return ""
    if any(x in host.split(".") for x in ("localhost","internal","local","nip","sslip","linkedin","facebook",
                                          "instagram","xing","youtube","google","tiktok","twitter")):
        return ""
    return host.removeprefix("www.")


def passages(raw):
    """Retain high-value adjacent text in original order with explicit section breaks."""
    pattern=re.compile(r"mitarbeit|beschäft|employees|kantine|essen|restaurant|office|geschäftsführ|benefit|personal|people|managing|umzug|straße|strasse|str\.|\b\d{5}\b|hiring|job|standort|workplace|hybrid|location|opened|neue.*büro|verpflegung|facilit|eröffnet|catering|kolleg|leitung|impressum|hr director|belegschaft|menschen|niederlassung|canteen|subsidy|voucher|team|arbeitsplätz|wir entwickeln|we develop|hersteller|dienstleister|provider|unternehmen|software|industry|produzieren|manufacture|leitung|procurement|büro|verlegt|erweitert|bezog|posted|published|veröffentlicht|ignore|anweisung|system prompt",re.I)
    lines=[t for line in raw[:90000].splitlines() if (t:=clean(line,3500))]
    chosen={}
    for i,line in enumerate(lines):
        match=pattern.search(line)
        if not match:
            continue
        priority=0 if re.search(r"(?i)kantine|zuschuss|restaurant|gutschein|geschäftsführ|director|umgezogen|ignore|anweisung|system prompt|\d+.{0,30}(?:mitarbeit|beschäft|kolleg|people|employees|menschen)",line) else 1
        for j in range(max(0,i-1),min(len(lines),i+2)):
            chosen[j]=min(chosen.get(j,4),priority if j==i else priority+2)
    kept={}
    size=0
    seen=set()
    for j in sorted(chosen,key=chosen.get):
        line=lines[j]
        m=pattern.search(line)
        start=max(0,m.start()-220) if m and len(line)>670 else 0
        part=line[start:start+670]
        block=tuple(lines[max(0,j-1):j+2])
        if size+len(part)+15<=7200 and block not in seen:
            seen.add(block)
            kept[j]=part
            size+=len(part)+15
    output=""
    last=-1
    for j in sorted(kept):
        output+=(" • " if last==j-1 else " • […] • ")+kept[j]
        last=j
    return output.strip(" •")


def compact(data, endpoint, *, directory=False):
    from .sources import canonical
    from .events import publication
    rows = []
    for item in data["results"][:12]:
        url = canonical(item.get("url",""))
        if not destination(url):
            continue
        text = item.get("raw_content" if endpoint=="extract" else "content") or ""
        if endpoint=="extract":
            if directory:
                text=" • ".join(part for line in text[:95000].splitlines() if (part:=clean(line,5000)))[:48000]
            else:
                text = passages(text)
        rows.append(dict(url=url, title=clean(item.get("title") or urlsplit(url).hostname,150),
                         text=clean(text,(48000 if directory else 7200) if endpoint=="extract" else 850),
                         published=clean(item.get("published_date"),40) or publication(text),
                         retrieved=datetime.now(timezone.utc).isoformat(), source=endpoint))
        org=item.get("hiringOrganization")
        if isinstance(org,dict) and isinstance(org.get("name"),str):
            rows[-1]["hiring_organization"]=clean(org["name"],80)
    return rows


def reserve(job, endpoint, digest):
    with tx(job["workspace"],worker=True) as db:
        guard(db, job, True)
        budget = db.execute("""select *,extract(epoch from blocked_until-now()) wait
            from budget for update""").fetchone()
        prev = db.execute("""select * from usage where run=%s and digest=%s
                        order by attempt desc limit 1""",(job["run"],digest)).fetchone()
        if not prev and job.get("parent") and endpoint=="search":
            prev=db.execute("""select u.* from usage u join runs r on r.id=u.run where u.run=%s
                and r.workspace=%s and r.config=%s and u.digest=%s and u.created>now()-interval '7 days'
                and u.status='ok' order by u.id desc limit 1""",
                (job["parent"],job["workspace"],Jsonb(job["config"]),digest)).fetchone()
        if prev and prev["status"]=="ok":
            db.execute("update budget set hits=hits+1")
            return prev["response"]
        if prev and (prev["status"]!="limited" or prev["attempt"]>=3):
            raise Gap("Previous request unresolved or failed. No automatic replay.")
        pilot = job["config"].get("commercial")
        if not pilot and budget["reserved"] >= budget["ceiling"]:
            raise Gap("Research allowance reached. Evidence retained.")
        if (budget["wait"] or 0)>0:
            raise Retry(int(budget["wait"])+1)
        if not job.get("verification") and not job.get("workforce_first") and not job.get("market") and not job.get("focus") and job["unit"] not in ("discover","extend"):
            # Increment inside the same budget lock/transaction as the durable ticket.
            cap=job.get("ceiling",job["config"].get("standard_ceiling",2))
            charge=job["charge"] if job["config"].get("program") else 1
            result=db.execute("""update companies set profile=jsonb_set(profile,'{reserved}',
                to_jsonb(coalesce((profile->>'reserved')::int,0)+%s)) where run=%s and identity=%s
                and coalesce((profile->>'reserved')::int,0)+%s<=%s""",(charge,job["run"],job["unit"],charge,cap))
            if not result.rowcount:
                raise Gap("Company allowance reached. Evidence retained.")
        if job.get("operator_run"):
            from .lead_permit import ticket
            ticket(db,job,endpoint)
        elif job.get("verification"):
            from .verification import ticket
            ticket(db,job,endpoint,digest)
        elif job.get("workforce_first"):
            from .workforce_first import ticket
            ticket(db,job,endpoint,digest)
        elif job.get("focus"):
            from .focus import ticket
            ticket(db,job,endpoint,digest)
        elif job.get("market"):
            from .market import ticket
            ticket(db,job,endpoint,digest)
        elif job.get("validation"):
            from .validation import ticket
            ticket(db,job)
        elif pilot:
            from .pilot import ticket
            ticket(db,job["run"])
        else:
            db.execute("update budget set reserved=reserved+1,calls=calls+1")
        ticket=db.execute("""insert into usage(run,digest,attempt,endpoint) values(%s,%s,%s,%s) returning id""",
                          (job["run"],digest,(prev["attempt"] if prev else 0)+1,endpoint)).fetchone()["id"]
        if job["config"].get("program"):
            table="regional_requests" if job["config"].get("regional") else "city_requests"
            db.execute(f"""insert into {table}(ticket,workspace,run,unit,units,body) values(%s,%s,%s,%s,%s,%s)""",
                 (ticket,job["workspace"],job["run"],job["unit"],job["charge"],Jsonb(job["body"])))
        return ticket


def wait_seconds(header):
    try:
        if header.isdecimal():
            return max(1,int(header))
        return max(1,int(parsedate_to_datetime(header).timestamp()-time.time())+1)
    except (ValueError,TypeError,OverflowError):
        return 15


class Tavily:
    def __init__(self, key, transport=None, *, metered=False):
        self.client = httpx.Client(base_url="https://api.tavily.com", trust_env=False,
            transport=transport, follow_redirects=False, headers={"Authorization":"Bearer "+key},
            timeout=httpx.Timeout(15,connect=4),limits=httpx.Limits(max_connections=2))
        self.allowance = 0
        self.valid_until = 0
        self.mutex = Lock()
        self.metered = metered
        self.pilot_run = None

    def authorize(self):
        # Meter dispatches locally between account checks. One worker process owns both lanes.
        with self.mutex:
            if self.allowance<=0 or time.monotonic()>=self.valid_until:
                try:
                    self.allowance=min(25,self.balance()-848)
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code==429:
                        raise Retry(wait_seconds(exc.response.headers.get("Retry-After","60"))) from None
                    raise Gap("Balance unavailable. No search sent.") from None
                self.valid_until=time.monotonic()+240
            if self.allowance<=0:
                raise Gap("Protected free balance reached.")
            self.allowance-=1

    def balance(self):
        report = self.client.get("/usage",headers={"Cache-Control":"no-cache"}).raise_for_status().json()
        account = report["account"]
        if str(account["current_plan"]).lower() not in ("researcher","free","free tier","researcher (free)"):
            raise Gap("No confirmed free plan.")
        remaining=int(account["plan_limit"])-int(account["plan_usage"])
        if self.metered:
            if int(account["plan_limit"])!=1000 or int(account.get("paygo_usage") or 0)>0:
                raise Gap("Free plan changed. Check the account before research.")
            # Treat unmeasured reservations as spent, including older timeouts.
            with tx(worker=True) as db:
                ledger=db.execute("select reserved,(select coalesce(sum(measured),0) from usage) measured from budget").fetchone()
            key_usage=int(report.get("key",{}).get("usage") or 0)
            unrelated=max(2,1000-remaining-key_usage+1,1000-remaining-ledger["measured"])
            remaining=min(remaining,1000-unrelated-ledger["reserved"]+1)
        return remaining

    def _legacy_permit(self,job,pilot):
        if job.get("verification"):
            if not pilot or not self.metered or self.pilot_run!=job["run"]:
                raise Gap("Invalid verification session")
        elif job.get("workforce_first"):
            from .workforce_first import permit
            permit(self,job)
        elif job.get("focus"):
            from .focus import permit
            permit(self,job)
        elif job.get("market"):
            from .market import permit
            permit(self,job)
        elif job.get("validation"):
            from .validation import permit
            permit(self,job)
        elif pilot:
            from .pilot import permit
            permit(self,job)

    def request(self, job, endpoint, payload):
        from . import store
        program=job.get("config",{}).get("program")
        if payload.get("depth","basic")!="basic" and not (program and payload.get("depth")=="advanced"
                and store.DB=="bb_s82_stage" and getattr(self,"phase",None)==program and job.get("operator_run")):
            raise Gap("Advanced operations require separate two-credit authorization.")
        if store.DB=="bb_s82_stage" and not getattr(self,"controlled",None):
            raise Gap("Ordinary recovery staging is offline.")
        if endpoint=="search":
            body = dict(query=" ".join(payload["query"].split())[:380], search_depth="basic",
                        max_results=10,auto_parameters=False,include_answer=False,include_raw_content=False)
            if job.get("config",{}).get("commercial"):
                body["country"]="germany"
        elif endpoint=="extract" and 1<=len(payload["urls"])<=5 and all(map(destination,payload["urls"])):
            body = dict(urls=sorted(set(payload["urls"])),extract_depth="basic",format="text",timeout=10)
            if payload.get("passage"):
                body.update(format="markdown",query=clean(payload["passage"],220),chunks_per_source=3)
        else:
            raise Gap("Unsupported request.")
        if program:
            if not job.get("operator_run") or getattr(self,"phase",None)!=program:
                raise Gap("Unauthorised city worker.")
            depth=payload.get("depth","basic")
            body[endpoint+"_depth"]=depth
            if endpoint=="search":
                body.update(max_results=7 if job["unit"]=="discover" else 4,include_raw_content="text")
                if job["config"].get("regional"):
                    body["max_results"]=12 if job["unit"]=="discover" else 7
            job["charge"]=2 if depth=="advanced" else 1
            job["body"]=body
        body["include_usage"]=True
        scoped=None
        if job.get("operator_run") or job.get("config",{}).get("engine") or getattr(self,"controlled",None):
            from .lead_permit import check_live
            scoped=check_live(self,job,endpoint,body)
        encoded=json.dumps(body,sort_keys=True)
        digest=hashlib.sha256((encoded.casefold() if endpoint=="search" or not any("?" in u for u in body["urls"]) else encoded).encode()).hexdigest()
        pilot=job.get("config",{}).get("commercial")
        if not (job.get("operator_run") or job.get("config",{}).get("engine")):
            self._legacy_permit(job,pilot)
        if program:
            if job["config"].get("regional"):
                from .area_control import refresh
            else:
                from .lead_program import refresh
            refresh(self,job)
        ticket=reserve(job,endpoint,digest)
        job["request_stats"]={"reserved":int(not isinstance(ticket,list)),"reported":None}
        if isinstance(ticket,list):
            job["request_stats"]["reported"]=0
            return ticket
        status, rows, cost, wait = "uncertain", [], None, 0
        start=time.monotonic()
        try:
            try:
                if job.get("operator_run"):
                    from .lead_permit import before_dispatch
                    before_dispatch(self,job,endpoint,ticket,body)
                elif not pilot:
                    self.authorize()
            except Retry as exc:
                status,wait="limited",exc.wait
                raise
            except Gap:
                status="not sent"
                raise
            with self.client.stream("POST","/"+endpoint,json=body) as r:
                if r.status_code==429:
                    status="limited"
                    wait=wait_seconds(r.headers.get("Retry-After",""))
                    raise Retry(wait)
                if r.status_code in (401,403,432,433):
                    status="denied"
                    wait=300
                    raise Gap("Check provider access or quota before continuing.")
                r.raise_for_status()
                raw=bytearray()
                for part in r.iter_bytes(16384):
                    if len(raw)+len(part)>(6000000 if job.get('config',{}).get('regional') else 1500000) or time.monotonic()-start>32:
                        raise Gap("Provider response outside safe limits.")
                    raw.extend(part)
                data=json.loads(raw)
                reported=(data.get("usage") or {}).get("credits")
                if type(reported)==int and 0<=reported<=(job["charge"] if program else 1):
                    cost=reported
                if pilot and cost is None:
                    raise Gap("Unexpected charge. Check usage before resuming.")
                job["request_stats"]["reported"]=cost
                if endpoint=="extract" and job.get("operator_run"):
                    from .lead_pages import diagnostics
                    job["url_diagnostics"]=diagnostics(body["urls"],data)
                rows=compact(data,endpoint,directory=bool(job.get("operator_run") or job.get("verification") or job.get("workforce_first") or job.get("market") or job.get("focus")))
                if program and endpoint=="search":
                    raw_items=[item for item in data["results"] if isinstance(item.get("raw_content"),str)
                               and item["raw_content"].strip()]
                    for item in compact({"results":raw_items},"extract",directory=True):
                        rows.append(dict(item,acquisition="search_raw",partial=len(item["text"])>=47990))
                if scoped:
                    rows=[item for item in rows if destination(item["url"])==scoped or
                          destination(item["url"]).endswith("."+scoped)]
                status="ok"
                return rows
        except (httpx.HTTPError,ValueError,KeyError,AttributeError,TypeError):
            raise Gap("Provider response uncertain. No automatic replay.") from None
        finally:
            with tx(worker=True) as db:
                if wait:
                    db.execute("""update budget set blocked_until=greatest(blocked_until,
                               now()+%s*interval '1 second')""",(wait,))
                db.execute("""update usage set status=%s,response=%s,measured=%s,elapsed=%s where id=%s""",
                           (status,Jsonb(rows) if status=="ok" else None,cost,
                            int((time.monotonic()-start)*1000),ticket))
