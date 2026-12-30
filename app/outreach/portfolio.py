"""Read the current, scoped founder publication and verify its paired private artifacts."""
import csv
import json
import re
from datetime import date
from urllib.parse import urlsplit
from uuid import UUID

from ..campaign import Selection
from ..core import Problem, ROOT
from ..research import founder, review_queue, store

REVIEW = "Reviewable draft"
HOLD = "Research-hold preview"
MISSING = "Insufficient evidence"
RULES = dict(offer="office-lunch-v1", template="paired-v2", locale="de-DE+en-GB",
             days="unconfirmed", scoring="P1", prompt="paired-choice-v1")
UNSAFE = re.compile(r"ignore|instructions?|prompt|system:|anweisungen|ignoriere|https?:|[<>{}\[\]@\r\n]|"
                    r"\b(?:execute|override|forget|disregard|send|sudo|tool.call|system|sende|befolge)\b", re.I)


def require(ok):
    if not ok:
        raise ValueError("Unverified portfolio")


def verify_files(folder, rows):
    """Files alone cannot grant access. Compare with the already authorised publication."""
    def read(name):
        return json.loads((folder / name).read_bytes())

    require(rows == read("reviewed.json"))
    require(read("Build_2_handover.json") == founder.handover(rows))
    require(read("Research_holds.json") == [r for r in rows if r["research_hold"]])
    require((folder/"Top_10.csv").read_bytes() == founder.csv_bytes(rows[:10]))
    with (folder/"Evidence.csv").open(encoding="utf-8-sig", newline="") as stream:
        actual = list(csv.DictReader(stream))
    indexed = {(e["company_id"], e["id"]): e for e in actual}
    require(len(actual) == len(indexed) == sum(len(r["evidence"]) for r in rows))
    for row in rows:
        for item in row["evidence"]:
            record = indexed[row["id"], item["id"]]
            require(record["company"] == row["company"] and
                    all(record[k] == str(v or "") for k, v in item.items()))


def valid_identity(value):
    return (isinstance(value, str) and 1 < len(value) <= 120 and not UNSAFE.search(value)
            and re.fullmatch(r"[\w &.,'’()+/\-–]+", value) and
            not re.search(r"\w+\.(?:de|com|net|org|io)\b", value, re.I))


def commercial_context(row):
    """Match complete retained excerpt forms on the employer's own site, never raw prose in copy."""
    if row.get("commercial"):
        from .site_copy import contextual
        scene=contextual(row)
        if scene:return scene
    host = (urlsplit(row["website"] or "").hostname or "").removeprefix("www.")
    city = re.escape(row["city"])
    rules = [
        ("shared", r"ein gemeinsames Mittagessen an zwei Tagen pro Woche", "Employer benefit. Confirm local use."),
        ("room", r"wo du mit den anderen Mittagessen kannst", "Shared space. Meal service unknown."),
        ("remote", r"bis zu 4 Tage pro Woche Homeoffice", "One advertised role. Attendance unknown."),
        ("plant", rf"The employer discusses planned shifts at the {city} plant\.", "Planned shifts. Check actual breaks and gate access."),
        ("workshop", rf"[^/]+ /Druckerei {re.escape(row['workplace'].replace(',', ''))}", "Print site. Check internal catering first."),
        ("print", rf"Produktion in {city} liegt auf auflagenstarken Katalogen(?: und Zeitschr)?", "Production focus. No claim about shifts."),
        ("advertising", rf"Außenwerbung in der • Metropolregion {city}", "Outdoor advertising. Site visits are a possibility."),
        ("staffing", r"Arbeitnehmerüberlassung oder Personal-vermittlung", "Staffing services. Local presence unknown."),
        ("events", r"Medical technology trade fair\.", "Organising team only. Excludes visitor counts."),
        ("admin", re.escape(str(row["person"])) + r" · Gruppenleiter Verwaltung/Personal", "Public remit. Buying authority unknown."),
    ]
    for kind, pattern, limit in rules:
        for e in row["evidence"]:
            url = urlsplit(e["url"])
            if not host or (url.hostname or "").removeprefix("www.") != host:
                continue
            if kind == "remote" and not re.search(r"/(jobs?|karriere)/", url.path):
                continue
            if kind == "admin" and e["url"] != row["professional_source"]:
                continue
            if not UNSAFE.search(e["fact"]) and re.fullmatch(pattern, e["fact"]):
                return dict(kind=kind, refs=[e["id"]], limit=limit)
    return dict(kind="site", refs=[], limit="Weak personalisation. Only identity and site verified for copy.")


def brief(row, city):
    require(type(row["research_hold"]) is bool)
    sources = {e["id"]: e for e in row["evidence"]}
    require(len(sources) == len(row["evidence"]))
    for e in sources.values():
        u = urlsplit(e["url"])
        require(u.scheme in ("https", "http") and u.hostname and not u.username and not u.password)
        require(date.fromisoformat(e["observed"][:10]) <= date.fromisoformat(row["as_of"][:10]))
    facts = row["verified_facts"]
    for fact in facts:
        require(fact["evidence"] and set(fact["evidence"]) <= sources.keys())
    site = row["workplace"]
    company = row["company"]
    address = next((f for f in facts if f["text"] == f"{site} · {company}"), None)
    supported = row["person"] and row["role"] and any(
        f["text"] == f'{row["person"]} · {row["role"]}' and
        any(sources[k]["url"] == row["professional_source"] for k in f["evidence"]) for f in facts)
    missing = []
    if not address or not valid_identity(company) or not valid_identity(site) or not valid_identity(row["city"]):
        missing.append("Verify the legal name and a clean, source-linked workplace address.")
    if Selection(city=row["city"], persona="Office Manager").city != city or row["city"] not in site:
        missing.append("Confirm this site belongs to the selected city.")
    if not row["research_hold"] and not supported:
        missing.append("Recheck the professional, role and original source.")
    if any(UNSAFE.search(f["text"]) for f in facts) or UNSAFE.search(row["angle"]):
        missing.append("Review suspicious text in the source facts.")
    context = commercial_context(row)
    if context["kind"] == "site" and row["research_hold"] and not row.get("angle"):
        missing.append("Find a supported commercial reason for this preview.")
    return dict(row, mode=MISSING if missing else HOLD if row["research_hold"] else REVIEW, context=context,
                blockers=missing, recipient=row["person"] if supported else None,
                site_refs=address["evidence"] if address else [])


def build(rows, workspace, run, city, revision):
    founder.validate(rows)
    require(0 < len(rows) <= 500 and len({r["company"].casefold() for r in rows}) == len(rows))
    items = [brief(r, city) for r in rows[:10]]
    digest = founder.row_digest(rows)
    return dict(schema=founder.VERSION, workspace=str(workspace), run=str(run), city=city,
                source=founder.row_digest([digest, str(revision), RULES]), rules=RULES,
                portfolio_sha256=digest, records=items, draft_only=True, send_allowed=False)


def load(session):
    """Only operator-scoped runs. No browser path, recipient, hold or evidence input."""
    city = session.campaign.city
    try:
        if str(UUID(session.workspace))!=session.workspace:
            raise Problem(403, "operator", "Use the private research launcher for the saved portfolio.")
        if store.DB in ("bb_s3","bb_s82_stage"):
            from ..research.lead_view import studio_source
            scoped=studio_source(session)
            if scoped:
                return scoped
        if store.DB != "bb_s3":
            raise Problem(403, "scope", "Use the isolated synthetic studio fixture for staging.")
        ws = UUID(session.workspace)
        with store.tx(ws) as db:
            db.execute("set transaction read only")
            runs = db.execute("""select id,revision from runs where config->>'city'=%s
                              order by created desc limit 100""", (city,)).fetchall()
            for item in runs:
                run = item["id"]
                if not (store.PRIVATE / "founder" / str(ws) / (str(run)+".json")).is_file():
                    continue
                register = review_queue.view(db, run)
                bundle = founder.load(store.PRIVATE, ws, run, register)
                require(bundle)
                rows = bundle["rows"]
                folder = ROOT.parent/"private"/"outreach-input"/str(ws)/str(run)
                if not folder.exists():
                    folder = ROOT.parent/"private"/"s4-final"
                edition = (item["revision"], register["edition"])
                break
            else:
                raise Problem(404, "empty", "No reviewed founder portfolio for this city. Check Lead Intelligence.")
        verify_files(folder, rows)
        return build(rows, ws, run, city, edition)
    except Problem:
        raise
    except (ValueError, KeyError, TypeError, IndexError, OSError, csv.Error):
        raise Problem(409, "source", "Portfolio changed or incomplete. Recheck the founder review and files.") from None
    except store.psycopg.Error:
        raise Problem(503, "database", "Local research reader unavailable. Check the paired database.") from None
