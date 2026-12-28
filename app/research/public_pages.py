"""Supervised first-party reading. No provider credentials, browser, redirects or recursive traversal."""
from datetime import datetime, timezone
from html.parser import HTMLParser
import ipaddress
import re
import socket
import time
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from . import focus, store
from .discovery import norm
from .provider import Gap, clean, destination

AGENT="AssessmentResearch"
MAX=1_000_000
BLOCK=re.compile(r"(?i)login|sign.?in|register|account|private|admin|auth|logout|subscribe|download|apply|bewerben|captcha|unsubscribe|/api/|/wp-json|apply-now|/form")
TOPIC=re.compile(r"(?i)about|career|jobs|benefit|unternehmen|ueber-uns|team|people|arbeitgeber|karriere|standort|location|office|imprint|impressum|contact|kontakt|management|culture|arbeit|news|presse|company|story|history|profil|who-we-are|leadership|values|philosoph|familie|wir-")


def allowed_url(url,host):
    if not destination(url) or urlsplit(url).netloc!=host or BLOCK.search(urlsplit(url).path):
        return False
    path=urlsplit(url).path
    return (len(url)<=300 and bool(re.fullmatch(r"/[A-Za-z0-9_./~-]*",path))
            and not any(x in (".","..") for x in path.split("/")) and "//" not in path
            and not re.search(r"\.(?!html?$|txt$)[A-Za-z0-9]+$",path,re.I))


def address(host):
    addresses=[ipaddress.ip_address(x[4][0]) for x in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)]
    if not addresses or any(not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback
            or ip.is_link_local or (ip.version==6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo
            or ip in ipaddress.ip_network("64:ff9b::/96"))) for ip in addresses):
        raise Gap("Nonpublic DNS")
    return str(min(addresses,key=lambda ip:ip.version))


def rules(text,url):
    # Reject ambiguous wildcard exclusions rather than depending on parser-specific matching.
    if not re.search(r"(?im)^\s*user-agent\s*:",text) or "<html" in text.lower():
        raise Gap("No readable robots policy")
    delay=3
    for line in text.splitlines():
        key,_,value=line.split("#",1)[0].partition(":")
        value=value.strip()
        if key.strip().lower()=="crawl-delay":
            if not value.isdigit() or int(value)>10:
                raise Gap("Unsupported pacing")
            delay=max(delay,int(value))
        if key.strip().lower()=="request-rate":
            raise Gap("Unsupported request rate")
        if key.strip().lower()=="disallow" and value:
            if len(value)>300 or value.count("*")>3:
                raise Gap("Ambiguous rule")
            pattern=re.escape(value.removesuffix("$")).replace(r"\*",".*")
            if re.match(pattern+("$" if value.endswith("$") else ""),urlsplit(url).path):
                # Apply the standard agent groups to simple paths below.
                if "*" in value or "$" in value:
                    raise Gap("Path restricted")
    parser=RobotFileParser()
    parser.parse(text.splitlines())
    if not parser.can_fetch(AGENT,url):
        raise Gap("Path restricted")
    return delay


class Text(HTMLParser):
    def __init__(self,url):
        super().__init__()
        self.url=url
        self.skip=[]
        self.words=[]
        self.links=[]

    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","form","template","noscript","svg","iframe"):
            self.skip.append(tag)
        if self.skip:
            return
        attrs=dict(attrs)
        if tag=="meta" and (attrs.get("name") or "").lower() in ("robots",AGENT.lower()):
            if re.search("noindex|noarchive|none|nosnippet|nofollow",attrs.get("content") or "",re.I):
                raise Gap("Restricted resource")
        if tag in ("p","li","br","h1","h2","h3","section","div","tr"):
            self.words.append("•")
        if tag=="a" and len(self.links)<100:
            href=attrs.get("href") or ""
            if not href or "nofollow" in (attrs.get("rel") or "").lower():
                return
            url=urljoin(self.url,href)
            if allowed_url(url,urlsplit(self.url).netloc) and TOPIC.search(urlsplit(url).path) and url not in self.links:
                self.links.append(url)

    def handle_endtag(self,tag):
        if self.skip and self.skip[-1]==tag:
            self.skip.pop()

    def handle_data(self,data):
        if not self.skip and data.strip():
            self.words.append(data.strip())


def read_response(response,robot,start):
    if response.status_code!=200:
        # Even same-host redirects are not followed.
        raise Gap("HTTP "+str(response.status_code))
    mime=response.headers.get("content-type","").split(";")[0].strip().lower()
    if mime!=("text/plain" if robot else "text/html") or response.headers.get("content-encoding","identity")!="identity":
        raise Gap("Unsupported format")
    if response.headers.get("x-robots-tag") or response.headers.get("content-disposition"):
        raise Gap("Restricted headers")
    raw=bytearray()
    for chunk in response.iter_raw():
        if len(raw)+len(chunk)>(128000 if robot else MAX) or time.monotonic()-start>16:
            raise Gap("Document limit")
        raw.extend(chunk)
    text=raw.decode("utf-8-sig",errors="strict")
    if re.search(r"(?i)<title[^>]*>[^<]*(?:captcha|access denied|just a moment|log in|sign in)|type=['\"]password",text):
        raise Gap("Access barrier")
    return text


def fetch(url,robot):
    host=urlsplit(url).hostname
    start=time.monotonic()
    ip=address(host)
    # Pin the TCP address while preserving TLS SNI and certificate verification for the reviewed host.
    pinned=httpx.URL(url).copy_with(host=ip)
    with httpx.Client(timeout=httpx.Timeout(6,connect=4),trust_env=False,follow_redirects=False) as client:
        with client.stream("GET",pinned,headers={"Host":host,"User-Agent":AGENT+"/1.0",
                           "Accept-Encoding":"identity","Accept":"text/plain" if robot else "text/html"},
                           extensions={"sni_hostname":host}) as response:
            return read_response(response,robot,start)


def plan(f,slot,rows,origin,index,*,verification=False):
    if verification:
        from .verification import target as subject
        target=subject(f,slot)
        if len(f["direct"])>=66 or sum(d["slot"]==slot for d in f["direct"])>=6:
            raise Gap("Direct request cap")
    else:
        target=focus.check(f,slot,True)
    if type(origin)!=int or not 0<=origin<len(rows) or rows[origin]["source"]!="extract":
        raise Gap("Reviewed corporate extract required")
    base=rows[origin]["url"]
    host=urlsplit(base).hostname
    brand=norm(target["employer"].split()[0])
    text=rows[origin]["text"]
    if (not destination(base) or not host or len(brand)<3 or not norm(host.split(".")[-2]).startswith(brand)
            or brand not in norm(text) or not re.search(r"(?i)impressum|imprint|hauptsitz|headquarters|geschäftsführer|managing director",text)
            or not re.search(r"\b\d{5}\b",text)):
        raise Gap("Corporate identity evidence required")
    history=[d for d in f["direct"] if d["slot"]==slot]
    root="https://"+host+"/"
    if not history:
        if index!=-2:
            raise Gap("Read policy first")
        return root+"robots.txt",0
    if history[0]["origin"]!=origin or any(x["state"]!="ok" for x in history):
        raise Gap("Stop site")
    links=[link for x in history for link in x.get("links",[])]
    if type(index)!=int or index< -1 or index>=len(links):
        raise Gap("Select one reviewed link")
    url=root if index==-1 else links[index]
    used={r["url"].rstrip("/") for r in rows if r["source"]=="extract"}
    used.update(r["url"].rstrip("/") for r in f["direct"])
    if not allowed_url(url,host) or url.rstrip("/") in used:
        raise Gap("Duplicate or unsafe page")
    return url,rules(history[0]["policy"],url)


def request(run,slot,origin,index,*,verification=False):
    """Trusted offline operator selects an already verified origin, then one navigation index per call."""
    ws=store.PRIVATE.joinpath("operator").read_text().strip()
    with store.tx(ws,worker=True) as db:
        table="verification" if verification else "focus"
        f=db.execute(f"""select f.* from {table} f join runs r on f.run=r.id where f.run=%s
                     and r.workspace=%s for update of f""",(run,ws)).fetchone()
        if not f or any(x["state"]=="pending" for x in f["direct"]):
            raise Gap("Check pending requests")
        if verification:
            from .verification import ledger,pages
            ledger(db)
            rows=pages(db,f,slot)
        else:
            focus.ledger(db)
            rows=focus.hits(db,f,slot)
        url,delay=plan(f,slot,rows,origin,index,verification=verification)
        a=dict(slot=slot,origin=origin,url=url,state="pending",robot=index==-2,
               created=datetime.now(timezone.utc).isoformat())
        pos=len(f["direct"])
        db.execute(f"update {table} set direct=direct||%s where run=%s",(store.Jsonb([a]),run))
    start=time.monotonic()
    try:
        time.sleep(delay)
        text=fetch(url,a["robot"])
        if a["robot"]:
            rules(text,urljoin(url,"/"))
            a["policy"]=text
        else:
            parser=Text(url)
            parser.feed(text)
            parser.close()
            body=clean(re.sub(r"(?:•\s*)+"," • "," ".join(parser.words)),48000)
            if not body:
                raise Gap("No readable text")
            a.update(links=parser.links,page=dict(url=url,title=urlsplit(url).path,source="extract",
                     provenance="Direct first party",retrieved=datetime.now(timezone.utc).isoformat(),
                     published=None,text=body))
        a.update(state="ok")
    except (OSError,httpx.HTTPError,ValueError,Gap) as exc:
        a.update(state="stopped",reason=str(exc) if isinstance(exc,Gap) else type(exc).__name__)
    a.update(elapsed=round(1000*(time.monotonic()-start)))
    with store.tx(ws,worker=True) as db:
        db.execute(f"update {table} set direct=jsonb_set(direct,%s,%s) where run=%s",
                   ([str(pos)],store.Jsonb(a),run))
    return a
