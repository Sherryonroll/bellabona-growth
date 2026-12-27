import pytest

from app.crm import connection
from tools.package_planner import build, fingerprint, validate, FILES, SOURCE, edge_digest, ENDPOINT, CHECKS


def test_private_tls(monkeypatch):
    address = "postgresql://bb_operator.ksfgaolfkfsrhaswmrra:fixture@aws-1-eu-west-1.pooler.supabase.com:5432/postgres"
    for suffix in ["", "?sslmode=require", "?sslmode=verify-full&sslmode=disable"]:
        monkeypatch.setenv("BB_OPERATOR_URL", address+suffix)
        with pytest.raises(ValueError):
            connection()
    monkeypatch.setenv("BB_OPERATOR_URL", address+"?sslmode=verify-full")
    assert connection()["sslrootcert"]=="system"


def test_public_build_gates():
    # Synthetic operator sign-off for in-memory checks only.
    valid = dict(origin="https://bb-demo.pages.dev",siteKey="0x4"+"A"*20, endpoint=ENDPOINT,
                 source=fingerprint({f:(SOURCE/f).read_bytes() for f in FILES}),
                 edge=edge_digest(),
                 checks=dict.fromkeys(CHECKS,True))
    for k,v in [("origin","http://localhost"),("endpoint","https://invalid.example"),("siteKey",""),
                ("siteKey","1x"+"0"*18),("checks",{}),("edge","old"),("source","old")]:
        with pytest.raises(ValueError):
            build({**valid,k:v})
    for content in [b"localhost",b"postgresql://",b"/static/",b"sb_secret_"]:
        with pytest.raises(ValueError):
            validate({"test":content})
    assert ENDPOINT.encode() in build(valid)["settings.mjs"]
    assert b"<form" not in build()["index.html"]
