"""One serial renderer. Publication is the guarded jobs update, never a partial file."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from time import monotonic, sleep
from threading import Timer

from psycopg.types.json import Jsonb
from ..core import Problem
from ..gpu import lock
from .catalog import RENDER, sources, digest
from .store import Store


def media_names(fmt):
    return {"Video":["film.mp4"], "Carousel":[f"{i}.png" for i in range(1,5)], "Static":["1.png"]}[fmt]


def verify(folder, fmt):
    names = media_names(fmt)
    files = names + ["proof.jpg"] + (["poster.png"] if fmt == "Video" else [])
    hashes = {}
    for name in files:
        path = folder / name
        if path.resolve() != path or not path.is_file() or path.stat().st_size < 5000:
            raise ValueError("Missing or incomplete media")
        data = path.read_bytes()
        if name.endswith(".png") and (data[:8] != b"\x89PNG\r\n\x1a\n" or
                int.from_bytes(data[16:20]) != 1080 or int.from_bytes(data[20:24]) != (1920 if fmt=="Video" else 1080)):
            raise ValueError("Wrong dimensions")
        hashes[name] = digest(data)
    if len(set(hashes.values())) != len(files):
        raise ValueError("Duplicate output")
    return hashes


def environment(store):
    path = Path(os.environ.get("CREATIVE_BIN") or (store.root/"encoder.txt").read_text(encoding="utf-8-sig").strip())
    if not path.is_absolute() or not all((path/f"{x}.exe").is_file() for x in ("ffmpeg","ffprobe")):
        raise OSError("Check configured local encoder")
    keep = ("SYSTEMROOT","WINDIR","TEMP","TMP","USERPROFILE","PATH","LOCALAPPDATA","COMSPEC",
            "PROGRAMFILES","PROGRAMFILES(X86)","PATHEXT","APPDATA","PLAYWRIGHT_BROWSERS_PATH")
    env = {k:os.environ[k] for k in keep if k in os.environ}
    env["CREATIVE_BIN"] = str(path)
    env.setdefault("PLAYWRIGHT_BROWSERS_PATH",str(Path.home()/"AppData/Local/ms-playwright"))
    return env


def claim(store):
    with store.connect() as db:
        # A semi-join may rescan a locking LIMIT subquery for every target row.
        # Freeze the single locked key before updating, even in a small workspace.
        return db.execute("""with next_job as materialized (
              select workspace,batch,slot from jobs where state='queued'
              order by created,batch,slot limit 1 for update skip locked
            )
            update jobs as j set state='running',attempt=j.attempt+1
            from next_job as n
            where (j.workspace,j.batch,j.slot)=(n.workspace,n.batch,n.slot)
              and j.state='queued' returning j.*""").fetchone()


def render(store, row):
    start = monotonic()
    b = row["item"]
    key = row["batch"],row["slot"],row["attempt"]
    error = "Check local artwork, Manrope and the approved renderer version."
    info = None
    try:
        if sources() != b["asset_hashes"]:
            raise ValueError()
        folder = store.directory(row)
        folder.mkdir(parents=True,exist_ok=False)
        error = "Check Chromium, the FFmpeg pair and available disk space."
        env = environment(store)
        metadata = None
        with subprocess.Popen(["node", str(RENDER/"job.cjs"),str(folder)],stdin=subprocess.PIPE,
                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, creationflags=subprocess.CREATE_NO_WINDOW) as child:
            watchdog = Timer(330, child.kill)
            watchdog.start()
            try:
                child.stdin.write(json.dumps(b).encode())
                child.stdin.close()
                for line in child.stdout:
                    event = json.loads(line)
                    if isinstance(event,int):
                        with store.connect() as db:
                            db.execute("""update jobs set progress=%s where batch=%s and slot=%s and attempt=%s
                               and state='running'""",(event,*key))
                    else:
                        metadata = event
                if child.wait(timeout=10) != 0:
                    reason = child.stderr.read()
                    if b"Copy does not fit" in reason:
                        error = "Opening hook or example does not fit. Shorten the line or numbers and render again."
                    elif b"Incorrect video contract" in reason:
                        error = "Video format failed verification. Check H.264, yuv420p, fps and duration."
                    raise ValueError()
            finally:
                watchdog.cancel()
                if child.poll() is None:
                    child.kill()
        error = "Incomplete, duplicate or invalid media. Check the composition before retrying."
        frames=b["seconds"]*30
        if b["format"]=="Video" and (not metadata or metadata[:7] != ["h264","yuv420p",1080,1920,"30/1",str(frames),f"{b['seconds']:.6f}"]):
            raise ValueError()
        hashes = verify(folder,b["format"])
        if sources()!=b["asset_hashes"]:
            raise ValueError()
        info = dict(files=media_names(b["format"]),sha256=hashes,seconds=round(monotonic()-start,3),
                    qa=["Verified local inputs","Opening hook matched","Measured text fit","CTA matched","Internal labels checked","Distinct files","Dimensions"]+
                    ([f"H.264 · {frames} frames · 30 fps","Full decode"] if metadata else ["PNG"]),
                    video=metadata)
        error = None
    except (OSError,ValueError,subprocess.SubprocessError):
        pass
    except Problem as exc:
        if exc.code=="storage":
            raise
        error = exc.message
    with store.connect() as db:
        db.execute("""update jobs set state=%s,info=%s,error=%s,progress=%s
            where batch=%s and slot=%s and attempt=%s and state='running'""",
            ("passed" if info else "failed",Jsonb(info) if info else None,error,
             frames if info and b["format"]=="Video" else 0,*key))


def recover(store):
    with store.connect() as db:
        db.execute("""update jobs set state=case when attempt>=3 then 'failed' else 'queued' end,
                   progress=0,error=case when attempt>=3 then 'Interrupted three times' end where state='running'""")


def work(store, stop=None):
    with store.connect() as lease:
        if not lease.execute("select pg_try_advisory_lock(8032) ok").fetchone()["ok"]:
            return
        lease.commit()
        lease.autocommit = True
        recover(store)
        while stop is None or not stop.is_set():
            lease.execute("select 1")
            with lock("interactive") as idle:
                job = claim(store) if idle else None
            if job:
                render(store, job)
            else:
                sleep(.75)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage",action="store_true")
    try:
        work(Store(parser.parse_args().stage))
    except Problem as exc:
        raise SystemExit(exc.message)
    except KeyboardInterrupt:
        pass
