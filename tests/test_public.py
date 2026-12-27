from pathlib import Path
import re


def test_independent_public_allowlist():
    root = Path("planner")
    files = set("Manrope-OFL.txt _headers index.html lunch.svg manrope.woff2 mark.svg plan.mjs planner.mjs settings.mjs style.css".split())
    assert {p.name for p in root.iterdir()} == files
    for p in root.iterdir():
        assert not p.is_symlink() and p.is_file()
        assert not re.search(rb"postgres(?:ql)?://|service_role|sb_secret_|BB_DATABASE_URL|"
                             rb"TURNSTILE_SECRET|/api/v1/|/static/|growth_session|"
                             rb"localhost:8765|127\.0\.0\.1:8765|\.map\b(?!(?:\())|"
                             rb"-----BEGIN .*PRIVATE KEY|eyJ[a-zA-Z0-9_-]{20,}\.", p.read_bytes(), re.I)
    assert b"frame-ancestors 'none'" in (root / "_headers").read_bytes()
    assert (root / "plan.mjs").read_bytes() == Path("supabase/functions/_shared/plan.mjs").read_bytes()
