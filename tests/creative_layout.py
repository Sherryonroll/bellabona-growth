"""Offline composition proofs for both languages. These are never campaign files."""
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

from app.creative.catalog import Batch, LANGS, RENDER, prepare, read_csv


def run():
    originals=read_csv(Path("private/bb_s8/briefs.csv"))
    failed=[]
    for lang in LANGS:
        for item in prepare(originals,Batch(key=uuid4(),campaign=True,language=lang)):
            if sys.argv[1:] and item["id"][4:6] not in sys.argv[1:]:
                continue
            folder=Path("private/creative/S8-Final-Polish-work/layout")/lang/item["id"]/item["revision"]
            folder.mkdir(parents=True,exist_ok=True)
            test=subprocess.run(["node",str(RENDER/"job.cjs"),str(folder),"proof"],
                                input=json.dumps(item).encode(),capture_output=True,timeout=40)
            if test.returncode:
                failed.append(item["id"])
                print(lang,item["id"],test.stderr.decode(errors="replace")[:320],flush=True)
        print(lang,"layout sweep complete",flush=True)
    assert not failed,failed


if __name__=="__main__":
    run()
