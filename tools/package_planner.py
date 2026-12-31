"""Produce a content-addressed, allowlisted Pages upload. Never publishes."""
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "planner"
FILES = set("_headers index.html lunch.svg Manrope-OFL.txt manrope.woff2 mark.svg plan.mjs planner.mjs settings.mjs style.css".split())
ENDPOINT = "https://exampleprojectrefabc.supabase.co/functions/v1/intake"
CHECKS = {"database", "tls", "turnstile", "cors", "logging", "permissions", "retention"}


def require(ok):
    if not ok:
        raise ValueError("Deployment verification failed")


def fingerprint(files):
    return hashlib.sha256(b"".join(k.encode()+b"\0"+files[k]+b"\0" for k in sorted(files))).hexdigest()


def edge_digest():
    ca = ROOT/"supabase/functions/intake/database-ca.mjs"
    require(ca.is_file() and not ca.is_symlink())
    return fingerprint({p.relative_to(ROOT).as_posix():p.read_bytes()
                        for p in (ROOT/"supabase").glob("**/*") if p.is_file()
                        and p.suffix in {".ts",".mjs",".sql",".toml"} and ".temp" not in p.parts})


def validate(files):
    for content in files.values():
        require(not re.search(rb"localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]|https://project\.|"
                              rb"postgres(?:ql)?://|service_role|BB_(?:DATABASE|OPERATOR|TURNSTILE)|"
                              rb"sb_secret_|[123]x0{8}|(?:mock|test)Verifier|growth_session|"
                              rb"/api/v1|/static/|BEGIN .*PRIVATE KEY|eyJ[\w-]{15,}\.[\w-]{15,}|"
                              rb"gh[pousr]_[\w-]{24}|BEGIN CERTIFICATE|sourceMappingURL",content,re.I))


def build(approval=None):
    require({x.name for x in SOURCE.iterdir()} == FILES)
    require(all(x.is_file() and not x.is_symlink() for x in SOURCE.iterdir()))
    files = {f:(SOURCE/f).read_bytes() for f in FILES}
    require(files["plan.mjs"] == (ROOT/"supabase/functions/_shared/plan.mjs").read_bytes())
    headers = files["_headers"].decode()
    if approval is not None:
        # Operator attestation from the separate hosted rehearsal. No secrets here.
        require(set(approval)=={"origin","endpoint","siteKey","checks","source","edge"})
        source = fingerprint(files)
        edge = edge_digest()
        require(approval["source"]==source and approval["edge"]==edge)
        require(approval["endpoint"]==ENDPOINT and approval["checks"]==dict.fromkeys(CHECKS,True)
                and all(v is True for v in approval["checks"].values()))
        origin = approval["origin"]
        require(origin == "https://bellabona-lunch-planner.pages.dev")
        key = approval["siteKey"]
        require(re.fullmatch(r"0x4[A-Za-z0-9_-]{18,42}",key))
        files["settings.mjs"] = (f"export const endpoint = '{ENDPOINT}'\nexport const siteKey = '{key}'\n"
                                 f"if(location.origin !== '{origin}') throw Error('Unexpected origin')\n").encode()
        host = ENDPOINT.split("/functions")[0]
        headers = headers.replace("https://PROJECT.supabase.co",host)
        require(f"connect-src {host};" in headers)
    else:
        del files["settings.mjs"]
        html = files["index.html"].decode()
        html = re.sub(r'<button id="cta".*?</button>', '', html)
        html = re.sub(r'<section id="request".*?</section>', '', html, flags=re.S)
        require("<form" not in html)
        files["index.html"] = html.encode()
        js, sep, _ = files["planner.mjs"].decode().partition("// Submission module")
        require(sep)
        js = re.sub(r"import .*settings\.mjs'.*", "", js)
        js = re.sub(r"  if\(receipt\) \{.*?\n  \}", "", js, flags=re.S)
        files["planner.mjs"] = (js+"language()\n").encode()
        require("fetch(" not in js and "siteKey" not in js)
        headers = re.sub("connect-src .*?; script-src .*?; frame-src .*?\n",
                         "connect-src 'none'; script-src 'self'; frame-src 'none'\n",headers)
        require("connect-src 'none'" in headers)
    files["_headers"] = headers.encode()
    validate(files)
    return files


def main():
    if sys.argv[1:] == ["--review"]:
        print("Source",fingerprint({f:(SOURCE/f).read_bytes() for f in FILES}))
        print("Edge",edge_digest())
        return
    require(sys.argv[1:] in (["--fallback"],["--enabled"]))
    enabled = sys.argv[1]=="--enabled"
    files = build(json.loads((ROOT/"private/fix2/approval.json").read_text()) if enabled else None)
    digest = fingerprint(files)
    folder = ROOT/"output"/(("enabled-" if enabled else "fallback-")+digest[:12])
    if not folder.exists():
        folder.mkdir(parents=True)
        for name, contents in files.items():
            (folder/name).write_bytes(contents)
    require(not folder.is_symlink() and all(p.is_file() and not p.is_symlink() for p in folder.iterdir()))
    require({p.name:p.read_bytes() for p in folder.iterdir()}==files)
    print(folder.relative_to(ROOT), digest)


if __name__=="__main__":
    try:
        main()
    except (ValueError,TypeError,KeyError,OSError):
        raise SystemExit("Build blocked. Check source, approvals and public configuration.") from None
