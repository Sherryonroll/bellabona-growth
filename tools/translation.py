"""Preview a fixed translation or a private unapproved suggestion for a saved synthetic message."""
import asyncio
from secrets import token_hex
from fastapi import Request
from app.outreach import bilingual,studio
from app.local_copy import draft
from app.outreach.practice import private_copy


def attach(app,load):
    lock=asyncio.Lock()

    @app.post("/api/v1/outreach/preview")
    async def preview(request:Request,body:studio.Command):
        s=request.state.session
        studio.need(getattr(s,"fictional",False) and body.action=="translate" and body.step is not None)
        studio.need(not lock.locked(),"Translation in progress. Try again shortly.")
        async with lock:
            s.verify(body.revision)
            p=await asyncio.to_thread(load,s)
            view=await asyncio.to_thread(studio.read,p,s)
            row=studio.company_record(view,body.company)
            studio.need(p["source"]==body.source and row["version"]==body.version and row["messages"])
            m=row["messages"][body.step]
            src=body.language
            dst="de" if src=="en" else "en"
            studio.need(m["stale"]!=src and m["translation_revision"]==body.translation_revision)
            if bilingual.recognised(row,s.campaign.persona,body.step,m,src):
                result=bilingual.revise(row,s.campaign.persona,body.step,m,body.model_copy(update={"replace_translation":True}))
                return dict(subject=result["subject_"+dst],body=result["body_"+dst],method="Reviewed pair")
            text=dict(subject=m["subject_"+src],body=m["body_"+src])
            private_copy(**text,row=row,records=p["records"])
            result,stats=await draft("Translate the entire subject and message faithfully to "+
                ("German using formal Sie" if dst=="de" else "English")+
                ". Translate original_title into subject and original_message into body. "+
                ("A nonempty translated email subject is required. " if text["subject"] else "Subject must be empty. ")+
                "Preserve paragraphs, question marks, names, Bella&Bona and the full company name exactly. No additions.",
                dict(original_title=text["subject"],original_message=text["body"]),dict(subject=180,body=1800))
            private_copy(**result,row=row,records=p["records"])
            brand=row["company"].split()[0]
            studio.need(all((term in text["body"])==(term in result["body"]) for term in (brand,"Bella&Bona"))
                        and bool(text["subject"])==bool(result["subject"]) and text["body"]!=result["body"]
                        and text["body"].count("?")==result["body"].count("?"),
                        "Translation changed names, questions or structure. Retry or edit manually.")
            s.verify(body.revision)
            token=token_hex(16)
            s.translation=(token,body.company,body.version,body.revision,body.step,src,result)
            return dict(**result,proposal=token,method=f"Private Qwen translation · {stats['model']} · {stats['ms']} ms · verify meaning before use")

