"""Opt-in public reader. No proxy, cookies, credentials, scripts or off-list redirects."""
import datetime as dt
import hashlib
import json
from html.parser import HTMLParser
import http.client
import ipaddress
import os
import re
import socket
import ssl
import subprocess
import time
from urllib.parse import urljoin, urlsplit, quote, unquote
from urllib.robotparser import RobotFileParser

from .provider import destination
from .evidence import HOSTILE

AGENT="WorkplaceEvidence"
TOPIC=re.compile(r"standort|location|karriere|career|benefit|nachhaltig|leitun[g]|impressum|press[e]?|umwelt|unternehmen|team|ueber-uns|über-uns|management|jobs?|company|leadership|sustainabil|arbeitgeber|mitarbeiter|vorteile|ausbildung|ansprechpartner|jahresbericht|geschäftsbericht|annual.report|kantine|n[uü]r[n]*berg|nuremberg|erlangen|fuerth|benefits|personal|kultur|faq",re.I)
DENY=re.compile(r"(?i)(?:^|[/._-])(?:login|logout|sign.?in|account|auth|oauth|anmelden|abmelden|registrieren|warenkorb|admin|apply|bewerben|passwort|wp-admin|intranet|kontaktformular|unsubscribe|register|search|suche|delete|termin|datenschutz|privacy|api|tracking)(?:$|[/._-])")

def approved(url,hosts):
    if not isinstance(url,str) or len(url)>410 or re.search(r'[\s\\#@]|%(?:25|2e|2f|5c|0.|1.|7f)',url,re.I):
        return False
    try:
        p=urlsplit(url)
        path=unquote(p.path)
        return bool(p.scheme=="https" and p.netloc==p.hostname and p.hostname in hosts
            and destination("https://"+p.netloc+"/") and p.query in ("","cdh=attachment")
            and not DENY.search(path) and not re.search(r"//|(?:^|/)\.\.?(?:/|$)|[^\w./~%-]",path))
    except ValueError:
        return False

def public_ip(host):
    addrs={row[-1][0] for row in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)}
    if not addrs:raise ValueError("No address")
    for addr in addrs:
        ip=ipaddress.ip_address(addr)
        if (not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local
            or ip.version==6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo
                or ip in ipaddress.ip_network("64:ff9b::/96"))):
            raise ValueError("Non-public address")
    return min(addrs,key=lambda s:(':' in s,s))

def robots(text,url):
    # Reject wildcard exclusions not handled by urllib's prefix matcher.
    parser=RobotFileParser()
    parser.parse(text.splitlines())
    if not parser.can_fetch(AGENT,url):return False
    path=unquote(urlsplit(url).path) or "/"
    relevant=False
    for row in text.splitlines():
        key,_,value=row.partition(":")
        value=value.split("#")[0].strip()
        key=key.strip().lower()
        if key=="user-agent":relevant=value.casefold() in ("*",AGENT.casefold())
        if key=="disallow" and relevant and value and ("*" in value or "$" in value):
            from fnmatch import fnmatchcase
            pattern=unquote(value).replace("[","[[]").replace("?","[?]")
            pattern=pattern[:-1] if pattern.endswith("$") else pattern+"*"
            if fnmatchcase(path,pattern):return False
    return True

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip=0
        self.title=False
        self.heading=[]
        self.data=[]
        self.links=[]
        self.restricted=False
        self.structured=False
        self.jobs=[]

    def handle_starttag(self,t,attrs):
        a=dict(attrs)
        if t=="script" and not self.skip and a.get("type")=="application/ld+json":self.structured=True
        if t in ("script","style","template","svg","noscript","form"):self.skip+=1
        if self.skip:return
        if t=="title":self.title=True
        if t=="meta" and (a.get("name") or "").lower() in ("robots",AGENT.lower()) and re.search("noindex|nosnippet|noarchive|none|nofollow",a.get("content") or "",re.I):
            self.restricted=True
        if t=="a" and a.get("href") and "nofollow" not in (a.get("rel") or "").lower():
            self.links.append(a["href"])
        if t in ("p","li","br","td","tr","div","section","h1","h2","h3","h4"):self.data.append("\n")

    def handle_endtag(self,t):
        if t=="script":self.structured=False
        if t in ("script","style","template","svg","noscript","form"):self.skip=max(0,self.skip-1)
        if t=="title":self.title=False
        if not self.skip and t in ("p","li","td","tr","div","h2","h3","h4"):self.data.append("\n")

    def handle_data(self,text):
        if self.structured and len(text)<90000:
            try:record=json.loads(text)
            except (ValueError,RecursionError):return
            for job in record if isinstance(record,list) else [record]:
                if isinstance(job,dict) and job.get("@type")=="JobPosting":
                    info={k:job[k][:120] for k in ("title","datePosted","validThrough") if isinstance(job.get(k),str)}
                    org=job.get("hiringOrganization")
                    if isinstance(org,dict) and isinstance(org.get("name"),str):
                        info["employer"]=org["name"][:110]
                        self.jobs.append(info)
        if not self.skip:
            (self.heading if self.title else self.data).append(text)

def pdf_text(buf):
    # Use an existing operator-selected local interpreter in isolated mode.
    executable=os.environ.get("BB_PDF_PYTHON")
    if not executable or not os.path.isabs(executable) or not buf.startswith(b"%PDF-"):
        raise ValueError("PDF reader unavailable")
    code="""import sys,io
import pypdf
doc=pypdf.PdfReader(io.BytesIO(sys.stdin.buffer.read()), strict=False)
assert not doc.is_encrypted
for n,p in enumerate(doc.pages):
 if n>=90:break
 print('[Page %s]'%(n+1), (p.extract_text() or '')[:6000])
"""
    proc=subprocess.run([executable,"-I","-B","-X","utf8","-c",code],input=buf,stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,timeout=22,env={k:os.environ[k] for k in ("SystemRoot","TEMP","TMP") if k in os.environ})
    if proc.returncode:raise ValueError("PDF parse")
    return proc.stdout[:900000].decode("utf8","replace")

def clean_text(s):
    s=re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", " ",s)
    s=re.sub(r"(?i)(?:tel(?:efon)?|fax|mobil|phone)\.?\s*:?\s*[+()/\d .-]{7,}"," ",s)
    return "\n".join(line for line in (" ".join(v.split()) for v in s.splitlines()) if line)[:340000]

class Reader:
    def __init__(self,hosts,limit=9):
        self.hosts=frozenset(hosts)
        self.limit=min(limit,14)
        self.memo={}
        self.last=0
        self.pause=1.6
        self.seen=set()
        self.blocked=set()
        self.count=0

    def request(self,url,limit):
        if self.count>=self.limit or not approved(url,self.hosts):raise ValueError("Limit or invalid destination")
        p=urlsplit(url)
        if p.hostname in self.blocked:raise ValueError("Host paused")
        self.count+=1
        time.sleep(max(0,self.last+self.pause-time.monotonic()))
        self.last=time.monotonic()
        ip=public_ip(p.hostname)
        ctx=ssl.create_default_context()
        conn=http.client.HTTPSConnection(p.hostname,timeout=6,context=ctx)
        # Pin the checked IP, preserving SNI and certificate/hostname verification.
        conn._create_connection=lambda addr,*args,**kwargs:socket.create_connection((ip,443),timeout=6)
        try:
            path=quote(p.path or "/",safe="/%~-._")+("?"+p.query if p.query else "")
            conn.request("GET",path,headers={"User-Agent":AGENT+"/1.0 (public business research)",
                        "Accept-Encoding":"identity","Accept":"text/html,text/plain,application/pdf,application/xml"})
            res=conn.getresponse()
            if res.status in (401,403,407,429,503):
                self.blocked.add(p.hostname)
                raise ValueError("Restricted")
            if res.status!=200:return res.status,res.getheader("Location",""),b""
            if res.getheader("Content-Encoding","identity")!="identity" or int(res.getheader("Content-Length","0"))>limit:
                raise ValueError("Size or encoding")
            if p.path!="/robots.txt" and re.search("noindex|none|noarchive|nosnippet|nofollow",res.getheader("X-Robots-Tag",""),re.I):
                raise ValueError("No archive")
            data=bytearray()
            while len(data)<=limit:
                if time.monotonic()-self.last>16:raise TimeoutError()
                buf=res.read1(65536)
                if not buf:break
                data.extend(buf)
            if len(data)>limit:raise ValueError("Too large")
            return res.status,res.getheader("Content-Type","").split(";")[0].lower(),bytes(data)
        finally:
            conn.close()

    def policy(self,url):
        host=urlsplit(url).hostname
        if host not in self.memo:
            self.memo[host]=None
            status,typ,buf=self.request("https://"+host+"/robots.txt",400000)
            if status in (404,410):self.memo[host]=""
            elif status==200 and typ in ("text/plain","application/octet-stream"):
                rules=buf.decode("utf-8-sig","replace")
                r=RobotFileParser()
                r.parse(rules.splitlines())
                delay=r.crawl_delay(AGENT) or 0
                ratio=r.request_rate(AGENT)
                if ratio:delay=max(delay,ratio.seconds/max(1,ratio.requests))
                if delay<=8:
                    self.pause=max(self.pause,delay)
                    self.memo[host]=rules
        if self.memo[host] is None or not robots(self.memo[host],url):
            raise ValueError("Robots restriction")

    def fetch(self,url):
        for n in range(3):
            if not approved(url,self.hosts) or url in self.seen:raise ValueError("Outside scope or duplicate")
            self.seen.add(url)
            self.policy(url)
            status,typ,buf=self.request(url,9_000_000)
            if status in (301,302,303,307,308) and typ:
                url=urljoin(url,typ)
                continue
            if status!=200:raise ValueError("HTTP "+str(status))
            links=[]
            if typ=="application/pdf":
                text=pdf_text(buf)
                kind="PDF"
                title=text[:85]
            elif typ in ("text/html","application/xhtml+xml","application/xml","text/xml"):
                if len(buf)>2200000:raise ValueError("Large markup")
                s=buf.decode("utf8","replace")
                if re.search(r"(?i)cf-chl-|challenge-platform|captcha.{0,30}required|verify (?:that )?you are human|access denied",s):
                    self.memo[urlsplit(url).hostname]=None
                    raise ValueError("Challenge")
                page=PageParser()
                page.feed(s)
                if page.restricted:raise ValueError("Restricted")
                text="".join(page.data)
                title=" ".join(page.heading)[:170]
                kind="HTML"
                paths=page.links
                if "xml" in typ and "<loc>" in s:paths=re.findall(r"<loc>([^<>]{1,410})</loc>",s)
                for v in paths[:1500]:
                    try:dest=urljoin(url,v).split("#")[0]
                    except ValueError:continue
                    if approved(dest,self.hosts) and TOPIC.search(dest) and dest not in links:links.append(dest)
            else:raise ValueError("Unexpected content")
            text=clean_text(text)
            if len(text)<65 or HOSTILE.search(text+" "+title):raise ValueError("Unusable document")
            return dict(url=url,title=clean_text(title),text=text,method="Public "+kind,
                        job_metadata=page.jobs[:3] if kind=="HTML" else [],
                        retrieved=dt.datetime.now(dt.timezone.utc).isoformat(),published=None,
                        document_hash=hashlib.sha256(buf).hexdigest()),links
        raise ValueError("Redirect limit")
