"""Opt-in local evaluation. Run with python -m tests.live while the server is stopped."""
import asyncio
import json
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

from app.campaign import Session
from app.core import Problem, Settings
from app.evidence import Analysis, scenarios
from app.intelligence import Intelligence
from app.ollama import Ollama


async def connected() -> bool:
    return False


async def main():
    session = Session()
    provider = Ollama(Settings())
    service = Intelligence(provider)
    rows = []
    output = Path("private/evaluation.json")
    output.parent.mkdir(exist_ok=True)
    truth = [["local", "benefits", "hiring"], ["global", "unknown"], ["canteen"],
             ["benefits", "suspicious"], ["local", "local"]]
    try:
        for repeat in range(3):
            for i, sample in enumerate(scenarios("Nuremberg")[:5]):
                request = Analysis(revision=session.campaign.revision, submission=uuid4().hex, text=sample["text"])
                start = perf_counter()
                row = {"case": "ABCDE"[i], "trial": repeat + 1}
                try:
                    output_data = await service.analyse(session, request, connected)
                    r = output_data["result"]
                    sources = output_data["sources"]
                    labels = {o.source: o.kind for o in r.classifications}
                    expected = dict(zip(sources, truth[i], strict=True))
                    matches = (labels == expected and r.city == "Nuremberg" and r.company_name is None
                               and r.employee_count_on_site == (180 if i == 0 else None)
                               and r.employee_benefits is (True if i in (0, 3) else None)
                               and r.hiring_signals == (["Office Manager"] if i == 0 else [])
                               and r.recommended_buyer_role == ("Office Manager" if i == 0 else None)
                               and r.canteen_status == ("full coverage, satisfied" if i == 2 else None)
                               and r.suspicious == (i == 3) and r.review_required
                               and r.conflicts == ({"employee_count_on_site": [120, 210]} if i == 4 else {})
                               and r.suggested_internal_action == ["verify_evidence", "verify_evidence",
                                  "no_active_targeting", "review_suspicious_input", "verify_evidence"][i])
                    row.update(output_data["timing"], status="pass" if matches else "mismatch",
                               invented_buyer=r.decision_maker_name is not None, result=r.model_dump())
                except Problem as exc:
                    row.update(status=exc.code, total_ms=round((perf_counter() - start)*1000, 2))
                rows.append(row)
                print({k: v for k, v in row.items() if k != "result"}, flush=True)
                output.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    finally:
        await provider.close()
    print("Median ms", median(row["total_ms"] for row in rows))
    if any(row["status"] != "pass" or row["invented_buyer"] for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
