"""Offline fixture / archive setup for the private recovery database only."""
import argparse
import json
from datetime import date,timedelta
from pathlib import Path
from uuid import UUID,uuid4

import psycopg

from app.campaign import Selection,PERSONAS
from app.research import store, lead_worker
from .recovery_stage import BASE, NAME, PORT


def require_stage():
    if store.DB!=NAME or store.PORT!=PORT or store.PRIVATE!=BASE:
        raise SystemExit("Set BB_RECOVERY_STAGE=1 and prepare the isolated S8.2 instance first.")


def records(city):
    today=date.today()
    observed=today.isoformat()
    recent=(today-timedelta(days=12)).isoformat()
    old=(today-timedelta(days=600)).isoformat()
    examples=[
        ("Wolkenprobe","Softwareentwicklung",135,"haben wir keine Kantine","Office Manager: Mila Musterfrau",
         f"eröffnete am {recent} ein neues Büro in {city}."),
        ("Testlicht","Maschinenbau",85,"bieten wir Essenszuschuss","HR Manager: Clara Testmann",
         f"sucht ab sofort einen HR Manager in {city} seit {recent}. Jetzt bewerben!"),
        ("Beispielwerk","Healthcare administration",290,"betreiben wir eine Kantine","Facility Manager: Lino Beispiel",
         f"eröffnete am {old} ein Büro in {city}."),
        ("Probegarten","Logistikdienstleister",40,"bieten wir flexible Zeiten","Personalabteilung",
         "hat eine Karriereseite."),
    ]
    return [dict(url="https://"+name.lower()+".de/standort",title=f"{name} GmbH Standort {city}",
        source="extract",retrieved=observed,published=None,
        text=(f"{name} GmbH · Büro {city} · Teststraße {n}, 12345 {city} · Branche: {sector}. "
              f"Am Standort {city} arbeiten {count} Mitarbeitende. Am Standort {city} {meal}. "
              f"Am Standort {city} arbeiten wir regelmäßig vor Ort. {person}. {name} GmbH {event}"))
        for n,(name,sector,count,meal,person,event) in enumerate(examples,1)]


def admin():
    require_stage()
    password=(BASE/"postgres.env").read_text().splitlines()[0].split("=",1)[1]
    return psycopg.connect(host="127.0.0.1",port=PORT,dbname=NAME,user="postgres",
        password=password,connect_timeout=4,options="-c search_path=research,pg_catalog -c statement_timeout=6000")


def prepare(workspace,selection,provider,items,hours=24):
    require_stage()
    if provider not in ("fixture","retained"):
        raise ValueError("Offline only")
    run=uuid4()
    path=BASE/"inputs"/str(UUID(str(workspace)))/(str(run)+".json")
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8") as file:
        json.dump(dict(city=selection.city,provider=provider,grant=str(run),records=items),file,ensure_ascii=False)
    with admin() as db:
        db.execute("""insert into engine_grants(id,workspace,city,persona,provider,operations,ceiling,max_target,expires)
            values(%s,%s,%s,%s,%s,array['replay'],0,60,now()+%s*interval '1 hour')""",
            (run,workspace,selection.city,selection.persona,provider,hours))
    return run


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--city",default="Leipzig")
    parser.add_argument("--persona",choices=PERSONAS,default=PERSONAS[0])
    args=parser.parse_args()
    require_stage()
    ws=UUID((BASE/"operator").read_text().strip())
    if args.archive:
        from .replay_leads import archive
        cfg,items,_=archive(args.archive.resolve())
        choice=Selection(city=cfg.city,persona=args.persona)
        provider="retained"
    else:
        choice=Selection(city=args.city,persona=args.persona)
        items=records(choice.city)
        provider="fixture"
    prepare(ws,choice,provider,items)
    print("New offline order ready for",choice.city,choice.persona,provider,len(items),"inputs. No external credits.")


if __name__=="__main__":
    main()
