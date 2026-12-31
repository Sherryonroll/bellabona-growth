from contextlib import asynccontextmanager
from urllib.parse import parse_qs

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException
from starlette.responses import Response

from .access import Access, Boundary, failure
from .campaign import CITIES, PERSONAS, Campaign, Change
from .core import ROOT, Problem, Settings
from .crm import router
from .evidence import Analysis, scenarios
from .intelligence import Intelligence
from .ollama import Ollama


def create_app(settings: Settings | None = None, provider: Ollama | None = None, *, voice=None, booking=None, creative=None, access=None, studio_source=None) -> FastAPI:
    config = settings or Settings()
    model = provider or Ollama(config)
    service = Intelligence(model)
    access = access or Access()
    cities = (*CITIES, "Leipzig") if getattr(access,"unified",False) else CITIES
    templates = Jinja2Templates(directory=ROOT / "templates")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            yield
        finally:
            if studio.hosted:
                for item in studio.reviews.values():
                    if item.monitor:
                        item.monitor.close()
                await studio.adapter.transport.aclose()
            await model.close()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.access = access
    if creative:
        from .creative.api import routes
        access.creative_workspace = creative.workspace.hex
        app.include_router(routes(creative))

    @app.get("/creative")
    async def creative_page(request: Request) -> Response:
        session = request.state.session
        return templates.TemplateResponse(request, "creative.html", {
            "csrf": session.csrf, "enabled": bool(creative and session.workspace == creative.workspace.hex)
        })
    app.include_router(router)
    from .research.api import research
    app.include_router(research)
    from .outreach.api import studio_router
    app.include_router(studio_router(model, studio_source))
    from .voice.studio import Studio, voice_router
    studio = voice or Studio()
    if studio.hosted and studio.origin == "live" and not getattr(access,"unified",False):
        from .booking.routes import Booking
        booking = Booking(practice=False)
    app.state.booking = booking
    if booking:
        access.booking = booking
        app.include_router(booking.router(studio))
    app.include_router(voice_router(templates, studio))
    app.add_middleware(Boundary, settings=config, access=access, voice=studio)
    app.mount("/static", StaticFiles(directory=ROOT / "static"))

    @app.exception_handler(Problem)
    async def problem(request: Request, exc: Problem):
        return failure(request, exc)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        return failure(request, Problem(422, "validation", "Check the fields and input length, then try again."))

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return failure(request, Problem(exc.status_code, "http", "Check the request path and method."))

    @app.post("/session")
    async def login(request: Request) -> Response:
        if request.headers.get("origin") != "null":
            raise Problem(403, "login", "Use the private launch file.")
        token = parse_qs((await request.body()).decode(errors="replace")).get("launch", [""])[0]
        return access.sign_in(token)

    @app.get("/")
    async def dashboard(request: Request) -> Response:
        session = request.state.session
        return templates.TemplateResponse(request, "dashboard.html", {
            "campaign": session.campaign, "csrf": session.csrf, "cities": cities,
            "personas": PERSONAS, "scenarios": scenarios(session.campaign.city), "model": config.ollama_model,
        })

    @app.get("/outreach")
    async def outreach(request: Request) -> Response:
        session = request.state.session
        return templates.TemplateResponse(request, "outreach.html", {
            "csrf": session.csrf, "campaign": session.campaign, "personas": PERSONAS})

    @app.get("/crm")
    async def crm(request: Request) -> Response:
        return templates.TemplateResponse(request, "crm.html", {"csrf": request.state.session.csrf})

    @app.get("/research")
    async def intelligence_workspace(request: Request) -> Response:
        session = request.state.session
        return templates.TemplateResponse(request, "research.html", {
            "csrf": session.csrf, "campaign": session.campaign, "cities": cities, "personas": PERSONAS})

    @app.get("/api/v1/health")
    async def health() -> dict:
        return {"backend": "Available", "environment": "Local", "simulation": True}

    @app.get("/api/v1/health/ollama")
    async def ollama_health() -> dict:
        return await model.health()

    @app.get("/api/v1/campaign")
    async def campaign(request: Request) -> Campaign:
        return request.state.session.campaign

    @app.put("/api/v1/campaign")
    async def change(request: Request, body: Change) -> dict:
        current = (access.campaigns.switch(request.state.session,body) if hasattr(access,"campaigns") and request.state.area=="review"
                   else request.state.session.update(body))
        return {**current.model_dump(), "scenarios": scenarios(current.city)}

    @app.get("/api/v1/intelligence/scenarios")
    async def fixtures(request: Request) -> dict:
        current = request.state.session.campaign
        return {"revision": current.revision, "scenarios": scenarios(current.city)}

    @app.post("/api/v1/intelligence/analyse")
    async def analyse(request: Request, body: Analysis) -> dict:
        return await service.analyse(request.state.session, body, request.is_disconnected)

    return app
