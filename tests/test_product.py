"""Private product checks, no storage, provider, or browser required."""
from time import monotonic
from uuid import uuid4

import pytest
from starlette.requests import Request

from app.core import Problem
from tools.unified import ProductAccess, area, permitted

ORIGIN = "http://127.0.0.1:8787"


@pytest.mark.parametrize("path", ["research/engine", "research/order", "voice/sessions",
                                 "voice/saved", "booking/recording", "booking/withdraw",
                                 "booking/amend/audio", "research/run/control"])
def test_product_blocks_external_and_historical_commands(path):
    for practice in (True, False):
        url = "/api/v1/" + path
        assert not permitted("POST", url, area(url, practice))


def test_scoped_actions():
    assert area("/api/v1/campaign", False) == "review"
    assert area("/api/v1/campaign", True) == "drafts"
    assert area("/api/v1/booking/confirm", True) == "booking"
    assert area("/api/v1/creative", True) == "creative"
    assert area("/api/v1/research", True) == "review"
    assert not permitted("POST", "/api/v1/outreach", "review")
    assert permitted("POST", "/api/v1/outreach", "drafts")
    assert not permitted("DELETE", "/api/v1/creative", "creative")


def test_product_cookie_and_csrf_scopes(tmp_path, monkeypatch):
    from app.research import store
    from app.booking.routes import Booking
    monkeypatch.setattr(store, "PRIVATE", tmp_path)
    (tmp_path/"operator").write_text(str(uuid4()))
    access = ProductAccess(str(uuid4()))
    access.scheduler = Booking(stage=True)
    access.creative_workspace = uuid4().hex
    with pytest.raises(Problem):
        access.sign_in(access.launch)
    access.sign_in(access.pilot)
    key, parent = next(iter(access.sessions.items()))
    drafts = parent.modules["drafts"]
    booking = parent.modules["booking"]
    assert drafts.workspace == booking.workspace != parent.workspace
    assert booking.campaign.run != drafts.campaign.run
    assert len({s.csrf for s in [parent, *parent.modules.values()]}) == 4

    def sign(path, token, cookie=key, origin=ORIGIN):
        request = Request({"type":"http", "path":path, "method":"POST", "query_string":b"practice=1",
                           "headers":[(b"origin",origin.encode()), (b"x-csrf-token",token.encode()),
                                      (b"cookie",("growth_session="+cookie).encode()),
                                      (b"content-type",b"application/json")]})
        access.authenticate(request, ORIGIN)
        return request.state.session

    assert sign("/api/v1/outreach", drafts.csrf) is drafts
    assert sign("/api/v1/booking/confirm", booking.csrf) is booking
    assert sign("/api/v1/booking/amend/approve",booking.csrf) is booking
    with pytest.raises(Problem):
        sign("/api/v1/booking/amend/approve",drafts.csrf)
    for secret in (parent.csrf, booking.csrf):
        with pytest.raises(Problem):
            sign("/api/v1/outreach", secret)
    with pytest.raises(Problem):
        sign("/api/v1/outreach", drafts.csrf, origin="http://localhost:8787")
    access.sign_in(access.pilot)
    with pytest.raises(Problem):
        sign("/api/v1/outreach", drafts.csrf, cookie=next(reversed(access.sessions)))
    drafts.expires = monotonic()-1
    with pytest.raises(Problem):
        sign("/api/v1/outreach", drafts.csrf)

