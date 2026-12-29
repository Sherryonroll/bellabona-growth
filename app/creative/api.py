import base64
import csv
from io import BytesIO, StringIO
import json
import subprocess
from uuid import UUID
from zipfile import ZipFile

from fastapi import APIRouter, Request, Depends
from starlette.responses import Response

from ..core import Problem
from ..research.exports import safe
from .catalog import Batch, BUYERS, CITIES, CTA, RENDER, digest, TRANSLATE, STORIES, CUES, editor_brief
from .store import require
from .worker import environment


def checked(store, row, name):
    if row["state"]!="passed" or name not in row["info"]["sha256"]:
        raise Problem(404, "media", "Media unavailable.")
    file = store.directory(row) / name
    require(file.resolve()==file and file.is_file(), "Missing media. Render a fresh version.")
    data = file.read_bytes()
    require(digest(data)==row["info"]["sha256"][name], "Media changed. Render a fresh version.")
    return data


def package(store, rows):
    out = BytesIO()
    manifest, sheet, hashes = [], [], set()
    with ZipFile(out,"w") as archive:
        for row in rows:
            require(row["state"]=="passed", "Wait for all items to pass QA.")
            b,info = row["item"],row["info"]
            paths = {}
            for file in info["files"]:
                path = b["creative_id"]+"/"+file
                media = checked(store,row,file)
                require(digest(media) not in hashes, "Duplicate file in batch.")
                hashes.add(digest(media))
                archive.writestr(path,media)
                paths[path] = digest(media)
            manifest.append(dict(**b, run=str(row["batch"]), created=row["created"].isoformat(),
                                 media=paths,render_seconds=info["seconds"],qa=info["qa"],
                                 video=info["video"],human_decision=row["decision"],export="review only"))
            proof = checked(store,row,"proof.jpg")
            if b["format"] == "Video":
                archive.writestr("storyboards/"+b["creative_id"]+".jpg", proof)
            sheet.append({**b,"decision":row["decision"],"proof":base64.b64encode(proof).decode()})
        for i in range(0,len(sheet),6):
            try:
                contact = subprocess.run(["node", str(RENDER/"sheet.cjs")],env=environment(store),
                          input=json.dumps(sheet[i:i+6]).encode(),capture_output=True,timeout=35,check=True,
                          creationflags=subprocess.CREATE_NO_WINDOW).stdout
            except (OSError,subprocess.SubprocessError):
                raise Problem(503,"sheet","Contact sheet unavailable. Check the browser runtime.") from None
            name = "contact-sheet.jpg" if len(sheet)<=6 else f"contact-sheets/{i//6+1:02d}.jpg"
            archive.writestr(name,contact)
        archive.writestr("manifest.json",json.dumps(manifest,ensure_ascii=False,indent=2))
        csv_data = StringIO()
        writer = csv.writer(csv_data, quoting=csv.QUOTE_ALL)
        writer.writerow(manifest[0].keys())
        for data in manifest:
            writer.writerow([safe(json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else str(v))
                             for v in data.values()])
        archive.writestr("manifest.csv",csv_data.getvalue().encode("utf-8-sig"))
    return out.getvalue()


def routes(store):
    def authorize(request: Request):
        if request.state.session.workspace != store.workspace.hex:
            raise Problem(403,"workspace","Use the Creative Studio operator launcher.")

    api = APIRouter(prefix="/api/v1/creative",dependencies=[Depends(authorize)])

    @api.get("")
    def catalogue():
        return dict(briefs=[editor_brief(b) for b in store.briefs],
                    imported={b.id:{"de-DE":b.hook,"en-GB":b.hook_en} for b in store.briefs},
                    buyers=list(BUYERS),cities=list(CITIES),ctas=CTA,
                    translations=TRANSLATE,stories=STORIES,cues=CUES,runs=store.recent())

    @api.post("")
    def submit(batch: Batch):
        store.submit(batch)
        return {"run":batch.key}

    @api.get("/{batch}")
    def results(batch: UUID):
        return store.jobs(batch)

    @api.get("/{batch}/review.zip")
    def review(batch: UUID):
        return Response(package(store,store.jobs(batch)),media_type="application/zip",
                        headers={"Content-Disposition":f'attachment; filename="review-{batch}.zip"'})

    @api.post("/{batch}/{slot}/retry")
    def retry(batch: UUID,slot: int):
        store.retry(batch,slot)
        return {"queued":True}

    @api.get("/{batch}/{slot}/{file}")
    def media(batch: UUID,slot: int,file: str):
        rows = store.jobs(batch)
        require(0<=slot<len(rows))
        data = checked(store,rows[slot],file)
        mime = {"png":"image/png","mp4":"video/mp4","jpg":"image/jpeg"}[file.split(".")[-1]]
        return Response(data,media_type=mime)
    return api
