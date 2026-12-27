"""Run with python -m tests.evaluate <run-label>. Local synthetic inputs only."""
import argparse
import asyncio
import json
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

from app.campaign import Session, Change
from app.core import Problem, Settings
from app.evidence import Analysis
from app.intelligence import Intelligence
from app.ollama import Ollama
from .cases import CASES, DEFAULTS, differences


class Monitor(Ollama):
    calls = 0
    parsed = False
    residency = None

    async def has_model(self, endpoint):
        found = await super().has_model(endpoint)
        if endpoint == "/api/ps":
            self.residency = "warm" if found else "cold"
        return found

    async def request(self, path, data=None):
        if path == "/api/chat":
            self.calls += 1
        return await super().request(path, data)

    async def infer(self, items):
        result = await super().infer(items)
        self.parsed = True
        return result


async def connected():
    return False


async def run(name, cases, trials):
    output = Path("private/evaluations") / (name + ".jsonl")
    output.parent.mkdir(exist_ok=True, parents=True)
    provider = Monitor(Settings())
    service = Intelligence(provider)
    rows = []
    try:
        with output.open("x", encoding="utf-8") as file:
            for trial in range(1, trials+1):
                for key, sequence in cases.items():
                    session = Session()
                    previous_ids = set()
                    for index, case in enumerate(sequence):
                        campaign = session.update(Change(persona=case.buyer, revision=session.campaign.revision,
                                                         city="Nuremberg"))
                        body = Analysis(revision=campaign.revision, submission=uuid4().hex, text=case.text)
                        provider.parsed, provider.residency = False, None
                        before = provider.calls
                        row = dict(case=key, trial=trial, step=index+1, repairs=0)
                        start = perf_counter()
                        try:
                            data = await service.analyse(session, body, connected)
                            result = data["result"].model_dump()
                            diff = differences(case, result)
                            leaked = (bool(previous_ids.intersection(data["sources"])) or
                                      (index and ("Cedar" in str(data) or "133" == str(result["employee_count_on_site"])))
                                      or (key == "M" and ("Beta" in str(result) or result["canteen_status"] is not None)))
                            if "persona" in data:
                                leaked |= data["persona"] != case.buyer or data["revision"] != campaign.revision
                            wrong = [k for k,v in diff.items() if v != DEFAULTS[k] or
                                     (k == "suggested_internal_action" and v != "verify_evidence")]
                            status = "incorrect" if wrong or leaked else "unknown" if diff else "useful"
                            row.update(status=status, result=result, differences=diff, leakage=bool(leaked),
                                       unsupported_counts=[k for k in wrong if k in {"employee_count_on_site",
                                           "global_count","country_count","tuesday_estimate","office_capacity","projected_count"}],
                                       invented_buyer=result["decision_maker_name"] is not None, **data["timing"])
                            previous_ids.update(data["sources"])
                        except Problem as error:
                            row.update(status=error.code, total_ms=round((perf_counter()-start)*1000, 2))
                        row.update(calls=provider.calls-before, parsed=provider.parsed, residency=provider.residency)
                        rows.append(row)
                        file.write(json.dumps(row, ensure_ascii=False)+"\n")
                        file.flush()
                        print(key, trial, index+1, row["status"], row["total_ms"], flush=True)
    finally:
        await provider.close()
    warm = sorted(r["total_ms"] for r in rows if r["residency"] == "warm")
    print("Requests", provider.calls, "parsed", sum(r["parsed"] for r in rows))
    if warm:
        print("Warm median, p95", median(warm), warm[ceil(.95*len(warm))-1])
    print("Cold", [r["total_ms"] for r in rows if r["residency"] == "cold"])
    print("Max", max(r["total_ms"] for r in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("label", type=str)
    args = parser.parse_args()
    if not args.label.isascii() or not args.label.isalpha() or len(args.label) > 24:
        parser.error("Use a short alphabetic run label")
    if args.label == "holdout":
        from .holdout import HOLDOUT
        asyncio.run(run(args.label, HOLDOUT, 1))
    else:
        asyncio.run(run(args.label, CASES, 3))
