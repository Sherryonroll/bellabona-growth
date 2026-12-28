"""Synthetic-only data and isolated local browser test entry point."""
from uuid import uuid4

from app.outreach import portfolio
from app.research.founder import COLUMNS

WORKSPACE, RUN = uuid4(), uuid4()


def sample(i):
    row = dict.fromkeys(COLUMNS)
    names = ("Lindenbogen", "Kupferwerk", "Musterbogen", "Werkhalle", "Birkenwald",
             "Flussufer", "Buchfink", "Blaustern", "Testgarten", "Beispielhaus")
    company = names[i-1]+" Demo GmbH"
    site = f"Musterweg {i}, 90000 Nürnberg"
    url = f"https://example.invalid/{i}"
    identity = f"synthetic-{i}"
    facts = [dict(text=site+" · "+company, evidence=[identity])]
    if i < 3:
        facts.append(dict(text="Alex Beispiel · Leitung Personal", evidence=[identity]))
    row.update(id=identity, rank=i, company=company, workplace=site, city="Nürnberg", score=80-i,
               components={"total":80-i}, draft_only=True, research_hold=i>2, potential=i<3,
               qualified=False, industry="Design services", estimate="Unknown", confidence="Unknown",
               missing=["Canteen status"] if i<3 else ["Local workforce", "Public professional"],
               rationale="Verified office address. Team attendance and lunch coverage remain open.",
               person="Alex Beispiel" if i<3 else None, role="Leitung Personal" if i<3 else None,
               professional_source=url if i<3 else None, as_of="2026-12-28", verified_facts=facts,
               angle="Hybrid work" if i%2 else "Field work", completeness=83 if i<3 else 67,
               hypothesis="Team days could offer a shared lunch opportunity.",
               question="Which days bring people together?", possible_objections=["Existing canteen", "Budget"],
               value_proposition="Individual ordering", risk="Attendance uncertain",
               evidence=[dict(id=identity,url=url,observed="2026-12-28",label="Synthetic site record",
                              fact="Fictional employer fixture",ref="Demo")])
    return row


def fixture(workspace=WORKSPACE, run=RUN):
    rows = [sample(i) for i in range(1,11)]
    rows[0]["website"] = "https://example.invalid/"
    rows[0]["evidence"].append(dict(id="synthetic-job", url="https://example.invalid/jobs/demo",
                                    observed=rows[0]["as_of"], label="Synthetic job description",
                                    fact="bis zu 4 Tage pro Woche Homeoffice", ref="Demo"))
    p = portfolio.build(rows, workspace, run, "Nuremberg", "fixture")
    p["synthetic"] = True
    return p


if __name__ == "__main__":
    import os
    from unittest.mock import patch

    import uvicorn

    from app.core import ROOT, Settings
    from app.main import create_app

    os.environ["BB_STUDIO_STAGE"] = "1"
    config = Settings(GROWTH_PORT=8775)
    app = create_app(config)
    launch = ROOT.parent/"private/s5/browser.html"
    launch.parent.mkdir(exist_ok=True, parents=True)
    server = uvicorn.Config(app,host="127.0.0.1",port=8775,proxy_headers=False,access_log=False)
    sock = server.bind_socket()
    launch.write_text(f'<form action="{config.origin}/session" method="post">'
                      f'<input type="hidden" name="launch" value="{app.state.access.launch}"></form>'
                      '<script>document.forms[0].submit()</script>')
    try:
        with patch.object(portfolio, "load", lambda session: fixture(session.workspace)):
            uvicorn.Server(server).run(sockets=[sock])
    except KeyboardInterrupt:
        pass
    finally:
        launch.unlink(missing_ok=True)
        sock.close()
