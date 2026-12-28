"""One immutable, scoped view for the private shortlist, CSV and Build 2."""
import csv
import hashlib
import io
import json
from uuid import UUID

from .exports import safe

VERSION = "build1.prospects.v1"
COLUMNS = {
    "rank": "Rank", "company": "Company", "score": "P1 score", "stage": "Status",
    "completeness": "Evidence completeness (%)", "workplace": "Workplace address",
    "city": "City", "industry": "Industry", "estimate": "Estimated site workforce",
    "method": "Estimate basis", "confidence": "Workforce confidence", "canteen": "Canteen",
    "meals": "Meal evidence", "person": "Public decision-maker", "role": "Public role",
    "professional_source": "Professional source", "signal": "Signal category",
    "signal_detail": "Signal description", "signal_date": "Event date",
    "rationale": "Commercial rationale", "angle": "Personalization angle", "risk": "Risk",
    "question": "Discovery question", "missing": "Missing information",
    "website": "Website", "sources": "Sources", "id": "Stable company ID",
    "research_hold": "Research hold", "as_of": "Evidence reviewed", "draft_only": "Draft only",
}


def row_digest(records):
    return hashlib.sha256(json.dumps(records, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def validate(rows):
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Check company identities")
    for rank, row in enumerate(rows, 1):
        if (row["rank"] != rank or row["draft_only"] is not True or row["qualified"] is not False
                or not row["evidence"] or row["score"] != sum(row["components"].values())
                or not 0 <= row["score"] <= 100 or not row["workplace"]
                or not row["research_hold"] and not (row["person"] and row["role"]
                    and row["professional_source"] and row["potential"])):
            raise ValueError("Invalid reviewed prospect")
        if not set(COLUMNS).issubset(row):
            raise ValueError("Incomplete export schema")


def csv_bytes(rows):
    validate(rows)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, quoting=csv.QUOTE_ALL)
    writer.writerow(COLUMNS.values())
    for item in rows:
        writer.writerow(safe(" | ".join(item[k]) if isinstance(item[k], list) else item[k])
                        for k in COLUMNS)
    return stream.getvalue().encode("utf-8-sig")


def handover(rows):
    validate(rows)
    selected = rows[:10]
    ready = [r for r in selected if not r["research_hold"]]
    return dict(schema=VERSION, draft_only=True, send_allowed=False, records=selected,
                draft_candidates=[r["id"] for r in ready], shortage=10-len(ready),
                research_holds=[r["id"] for r in selected if r["research_hold"]],
                portfolio_sha256=row_digest(rows))


def json_bytes(rows):
    return json.dumps(handover(rows), ensure_ascii=False, indent=2).encode("utf-8")


def load(folder, workspace, run, assessment):
    if not assessment:
        return None
    path = folder / "founder" / str(UUID(str(workspace))) / (str(UUID(str(run))) + ".json")
    if not path.is_file():
        return None
    try:
        bundle = json.loads(path.read_bytes())
        rows = bundle["rows"]
        if (bundle["schema"] != VERSION or bundle["workspace"] != str(workspace)
                or bundle["run"] != str(run) or row_digest(rows) != bundle["sha256"]
                or row_digest(assessment["records"]) != bundle["register_sha256"]):
            return None
        validate(rows)
        return dict(rows=rows, revision=bundle["sha256"], inventory=bundle["inventory"])
    except (OSError, KeyError, TypeError, ValueError):
        return None
