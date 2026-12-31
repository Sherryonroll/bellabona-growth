"""Single private FastAPI product. Optional read-only hosted CRM. No live campaign adapters."""
import os
import secrets
from datetime import datetime
from uuid import UUID, uuid4, uuid5

from fastapi import Request
from fastapi.templating import Jinja2Templates
from starlette.responses import FileResponse, Response

from app.access import Access
from app.campaign import Session
from app.core import ROOT, Settings, Problem


def area(path, practice):
    if path in {"/creative", "/api/v1/creative"} or path.startswith("/api/v1/creative/"):
        return "creative"
    if path in ("/voice", "/crm") or path.startswith(("/api/v1/booking/", "/api/v1/crm/")):
        return "booking"
    if practice and (path in ("/outreach", "/api/v1/campaign", "/api/v1/outreach")
                     or path.startswith("/api/v1/outreach/")):
        return "drafts"
    return "review"


def permitted(method, path, scope):
    if method in {"GET", "HEAD"}:
        return not path.startswith("/api/v1/voice")
    if method == "PUT":
        return path == "/api/v1/campaign"
    if method != "POST":
        return False
    if path.startswith("/api/v1/booking/"):
        return path in {"/api/v1/booking/"+op for op in (
            "availability","practice","confirm","status","search",
            "amend/open","amend/preview","amend/approve")}
    return (path in {"/api/v1/targets","/api/v1/simulation/plan","/api/v1/simulation/decision","/api/v1/crm/hosted","/api/v1/crm/move", "/api/v1/crm/search", "/api/v1/intelligence/analyse"}
            or (scope == "drafts" and path in {"/api/v1/outreach","/api/v1/outreach/preview"})
            or (scope == "creative" and (path in {"/api/v1/creative","/api/v1/creative/concepts"} or path.endswith("/retry"))))


class ProductAccess(Access):
    unified = True

    def __init__(self, rehearsal, emma=None):
        self.emma=emma
        self.attended=None
        super().__init__()
        self.rehearsal = rehearsal

    def sign_in(self, token):
        if not secrets.compare_digest(token.encode(), self.pilot.encode()):
            raise Problem(403, "login", "Start Growth OS from PowerShell.")
        response = super().sign_in(token)
        parent = self.sessions[next(reversed(self.sessions))]
        parent.tab = secrets.token_hex(16)
        if hasattr(self,"campaigns"):
            from app.campaign import Campaign
            p=self.campaigns.read(parent.workspace)["active"]
            parent.campaign=Campaign(city=p["city"],persona=p["persona"])
        def child(workspace):
            return Session(workspace=workspace, expires=parent.expires)
        parent.modules = dict(creative=child(self.creative_workspace),
                              booking=child(self.rehearsal), drafts=child(self.rehearsal))
        self.scheduler.bind(parent.modules["booking"])
        if self.emma:
            talk=parent.modules["talk"]=child(self.emma.workspace())
            if self.attended:
                self.attended.bind(talk)
        parent.modules["drafts"].fictional = True
        return response

    def authenticate(self, request, origin):
        # Validate the original cookie, TTL, site, method, media type and origin.
        # Each module has its own CSRF secret. Pick the scope before CSRF validation.
        path = request.scope["path"]
        scope = area(path, request.query_params.get("practice") == "1")
        request.state.talk=path in ("/voice","/crm") and request.query_params.get("talk")=="1"
        allowed=permitted(request.method,path,scope)
        if path.startswith("/api/v1/voice"):
            scope="talk"
            allowed=bool(self.emma) and (
                (request.method=="GET" and path in {"/api/v1/voice","/api/v1/voice/sdk/client.js","/api/v1/voice/sdk/events.js"})
                or (request.method=="POST" and path in {"/api/v1/voice/"+op for op in
                    ("review","sessions","captions","finish","recording","discard","cancel","attempts","resume","retry","results","withdraw-attempt")}))
            if getattr(self.emma, "inline", False):
                if path == "/api/v1/voice/authorize":
                    allowed = request.method == "POST"
                if path == "/api/v1/voice/review":
                    allowed = False
            elif self.emma and self.emma.archive_mode and path in {
                    "/api/v1/voice/"+op for op in ("review","sessions","captions","cancel")}:
                allowed=False
        elif path.startswith("/attended/"):
            scope="talk"
            allowed=bool(self.attended) and request.method=="POST" and path in {
                "/attended/api/v1/booking/"+op for op in ("availability","prepare","confirm","search","status","recording")}
            if self.emma and self.emma.archive_mode and request.method=="POST":
                allowed |= path in {"/attended/api/v1/booking/amend/"+op for op in ("open","audio","preview","approve")}
        elif request.state.talk and self.emma and (path=="/voice" or self.attended):
            scope="talk"
        elif request.state.talk and path=="/crm":
            allowed=False
        if not allowed:
            raise Problem(403, "local", "This operation requires a separate authorized workflow.")
        request.state.area = scope
        super().authenticate(request, origin)

    def session_for(self, request):
        parent = super().session_for(request)
        if not parent:
            return None
        from time import monotonic
        request.state.seconds = max(0,int(parent.expires-monotonic()))
        request.state.tab = parent.tab
        if request.scope["path"] in ("/voice","/planner/","/api/v1/booking/practice") and hasattr(self,"campaigns"):
            from tools.targeting import key
            p=self.campaigns.read(parent.workspace)["active"]
            request.state.market=dict(city=p["city"],persona=p["persona"],practice=p["practice"],
                                       campaign=key([parent.workspace,p["city"],p["practice"]])[:12])
        return parent.modules.get(request.state.area, parent)


def planner_routes(app):
    # Reuse the shipped public form, arithmetic, origin check and local Deno intake.
    # Only the existing operator shell and tab-local preferences are added here.
    base = ROOT.parent / "planner"
    templates = Jinja2Templates(directory=ROOT / "templates")
    page = (base / "index.html").read_text(encoding="utf-8").split("<body>")[1].split("</body>")[0]
    styles = (base / "style.css").read_text(encoding="utf-8").split("\n", 1)[1]
    styles = styles.replace(":root{", ":scope{").replace("body{", ":scope{")

    @app.get("/planner/")
    async def planner(request: Request):
        return templates.TemplateResponse(request, "planner.html", {"content":page})

    @app.get("/planner/{name}")
    async def assets(name: str):
        if name == "shell.css":
            css = ROOT / "static/css"
            sheet = "\n".join((css / f"{s}.css").read_text(encoding="utf-8") for s in ("base","dashboard"))
            return Response("@scope (:root) to (.calculator) {\n"+sheet.replace(":root", ":scope")+"\n}",
                            media_type="text/css")
        if name == "style.css":
            return Response("@scope (.calculator) {\n"+styles+"\n}", media_type="text/css")
        if name not in {"mark.svg", "lunch.svg", "planner.mjs", "plan.mjs", "settings.mjs"}:
            raise Problem(404, "file", "Unknown planner resource.")
        return FileResponse(base / name, media_type="text/javascript" if name.endswith(".mjs") else "image/svg+xml")


def configure(attended=False):
    from app import demo_paths
    demo_paths.enable(attended=attended)
    for key in list(os.environ):
        if key.startswith(("BB_", "RETELL_", "TAVILY_", "OLLAMA_", "CREATIVE_")):
            del os.environ[key]
    os.environ.update(BB_RESEARCH_STAGE="1", BB_RECOVERY_STAGE="1", BB_STUDIO_STAGE="1")


def build(emma=None):
    configure(bool(emma and (emma.hosted or emma.archive_mode)))
    from app import demo_paths
    from app.main import create_app
    from app.research import store
    from app.creative.store import Store
    from app.creative.catalog import read_csv
    from app.creative.worker import work, environment
    from app.booking.routes import Booking
    from app.outreach import portfolio
    from app import crm
    from tools.showcase import prepare_art
    from tests.outreach_fixture import fixture

    if (store.DB, store.PORT) != ("bb_s82_stage", 54329):
        raise RuntimeError("Wrong saved research database")
    store.PRIVATE = demo_paths.resource("bb_s82_stage")
    with store.tx((store.PRIVATE / "operator").read_text().strip()) as db:
        db.execute("select 1 from runs limit 1")
    prepare_art()
    creative = Store(True)
    creative.workspace = uuid5(creative.workspace, "s9-private-rehearsal")
    creative.briefs = read_csv(ROOT.parents[2] / "bb_s8/briefs.csv")
    creative.recent()
    try:
        environment(creative)
    except OSError:
        # The application's signed encoder pair moved during the Dec 31 update.
        # Keep the frozen operator files unchanged and accept only the inspected pair.
        from pathlib import Path
        from hashlib import sha256
        folder=(Path.home()/"AppData/Local/Overwolf/Extensions/ncfplpkmiejjaklknfnkgcpapnhkggmlcppckhcb/321.0.1/obs/bin/64bit")
        pins={"ffmpeg.exe":"5ffba378131d642417de04a2cc2c40caaafdc47ed968bb3071cfadb5dd6f4da7",
              "ffprobe.exe":"3eac0812fea8cac6eba3b00fe9780c1622e2a1fa283ee191a68ea3ca681c4685"}
        if all((folder/f).is_file() and (folder/f).resolve()==folder/f and
               sha256((folder/f).read_bytes()).hexdigest()==h for f,h in pins.items()):
            os.environ["CREATIVE_BIN"]=str(folder)
            environment(creative)
        else:
            creative=None
    local = ROOT.parent / "private" / "rehearsal"
    local.mkdir(parents=True, exist_ok=True)
    operator, epoch = local / "operator", local / "product-start"
    if any(p.resolve()!=p for p in (local, operator, epoch)):
        raise RuntimeError("Redirected rehearsal directory")
    if not operator.exists():
        with operator.open("x") as f:
            f.write(str(uuid4()))
    workspace = str(UUID(operator.read_text().strip()))
    now = crm.execute("select now() as stamp", ())[0]["stamp"]
    if not epoch.exists():
        with epoch.open("x") as f:
            f.write(now.isoformat())

    def load(session):
        if getattr(session, "fictional", False):
            data=dict(fixture(workspace, uuid5(UUID(workspace), "s9a1-fictional-outreach")),local_practice=True)
            for record in data["records"]:
                record["practice_copy"]=True
            return data
        return portfolio.load(session)

    if os.environ.get("GROWTH_ISOLATED_TEST") == "1":
        # Automated reviews get their own synthetic draft history and calendar.
        workspace = str(uuid4())
    access = ProductAccess(workspace,emma)
    app = create_app(Settings(GROWTH_PORT=8787), booking=Booking(stage=True), creative=creative,
                     access=access, studio_source=load, voice=emma)
    app.state.attended=None
    if emma and (emma.hosted or emma.archive_mode):
        from app.voice.history import attach as attach_history
        access.attended=app.state.attended=Booking(stage=True,practice=False,amendments=emma.archive_mode)
        if getattr(emma,"inline",False):
            from tools.inline_emma import attach as permits
            permits(app,emma)
        attach_history(app,emma,access.attended)
        app.include_router(access.attended.router(emma),prefix="/attended")
    # Only the dedicated child receives a test calendar. Changing market cannot rebind it.
    access.scheduler, access.booking = access.booking, None
    probe = Session(workspace=workspace)
    access.scheduler.bind(probe)
    with access.scheduler.store.connect(access.scheduler.scope(probe)) as db:
        db.execute("select 1 from cases limit 1")
    app.state.crm_since = datetime.fromisoformat(epoch.read_text())
    from tools import hosted_view,translation,concepts
    if creative:
        concepts.attach(app,creative)
    translation.attach(app,load)
    hosted_view.attach(app)
    # Only an independently selected sealed worker can make a live handoff available.
    order_id=os.getenv("GROWTH_SEALED_RESEARCH")
    if order_id and not os.getenv("GROWTH_ISOLATED_TEST"):
        try:
            if str(UUID(order_id))==order_id:
                os.environ["BB_CONTROLLED_ORDER"]=order_id
        except ValueError:
            pass
    from tools import campaigns
    campaigns.attach(app,access)
    planner_routes(app)
    from tools.rehearsal_order import attach
    attach(app)
    return app, access.pilot, (lambda stop: work(creative, stop)) if creative else None

