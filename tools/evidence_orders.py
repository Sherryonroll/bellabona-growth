"""Issue unused, offline-only workspace slots. No employer list or live access."""
import argparse
import hashlib
from pathlib import Path
from uuid import UUID,uuid4

from .lead_demo import require_stage,admin,BASE
from .recovery_stage import ROOT


def prepare(count,recorded=False):
    require_stage()
    if not 1<=count<=24:
        raise ValueError("Choose 1 to 24 offline orders.")
    ws=UUID((BASE/"operator").read_text().strip())
    operations=["replay","evidence-v2"]
    raw=None
    if recorded:
        original=ROOT.parent/"s4-final"
        expected=next(line[:64] for line in (original/"artifacts.sha256").read_text(encoding="utf-8-sig").splitlines()
                      if line[66:].replace("\\","/")=="private/s4-final/pages.json")
        raw=(original/"pages.json").read_bytes()
        if hashlib.sha256(raw).hexdigest()!=expected:
            raise ValueError("Original archive changed.")
        operations.append("archive="+expected)
    with admin() as db:
        for i in range(count):
            run=uuid4()
            if raw:
                path=BASE/"inputs"/str(ws)/(str(run)+".json")
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open("xb") as file:
                    file.write(raw)
            db.execute("""insert into engine_grants(id,workspace,city,persona,provider,operations,ceiling,max_target,expires)
                values(%s,%s,%s,'*',%s,%s,0,60,now()+interval '24 hours')""",
                (run,ws,"Nuremberg" if recorded else "*","retained" if recorded else "fixture",operations))
    print("Offline research slots ready",count,"recorded" if recorded else "synthetic")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--count",type=int,default=3)
    parser.add_argument("--recorded",action="store_true")
    args=parser.parse_args()
    prepare(args.count,args.recorded)
