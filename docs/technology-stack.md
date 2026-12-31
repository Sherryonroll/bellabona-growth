# Technology stack

[Architecture](architecture.md) · [Setup](setup.md)

Versions below describe the assessment environment or repository locks. A hosted service name does not imply a verified current subscription or production deployment.

| Component | Technology | Role and verification |
|---|---|---|
| Web application | Python 3.12.6, FastAPI 0.168.5, Starlette 1.11.2, Uvicorn 0.58.0 | Local authenticated routes, sessions and application services |
| Interface | Jinja2 3.1.6, HTML, CSS, JavaScript modules, SVG and Canvas | Server-rendered pages, native controls, illustrations and media rendering |
| Validation | Pydantic 2.14.4, HTTPX 0.28.1, tzdata 2026.6 | Schemas, bounded requests, transport doubles and Berlin scheduling |
| Operator runtime | Windows DPAPI, PowerShell 7.6.9, Node.js 26.15.1, Playwright 1.66.1, Chromium | Protected local state, launcher, browser verification and rendering |
| Local services | Docker Engine 29.6.2, PostgreSQL 17.12, psycopg 3.2.13 | Separate databases, role restrictions, transactions and queues |
| Local AI | Ollama 0.40.26, Qwen3 4B | Constrained evidence interpretation, wording comparisons, translation previews and experimental hook suggestions |
| Research | Python worker, Tkinter operator prompt, HTTPX, Destatis municipal register and BKG regional adaptation | Offline city lookup, attended Tavily search and extraction, local receipt reconciliation and manual site review |
| Voice | Retell client SDK 3.0.5, Willa voice and Tell-1 standard | Hosted English browser role-play previously exercised. Current release tests used doubles and synthetic input |
| Creative production | Chromium Canvas, FFmpeg and ffprobe from the approved 8.1.2 distribution | Local images, four-card sets, silent video and technical checks |
| Planner | Cloudflare Pages, Turnstile, Supabase Edge Functions and PostgreSQL | Hosted assessment site and previously verified fictional intake. Local counterpart uses Deno 2.5.6 and postgres.js 3.4.7 |
| Development | Git, pytest 9.2.0, Node test runner, Supabase CLI 3.8.0 and Wrangler 4.177.0 | Source review, regressions and prior deployment tooling. No release action is part of the test suite |

[Python pins](../requirements.txt) · [Node manifest](../package.json) · [Node lock](../package-lock.json) · [Edge imports](../supabase/functions/intake/index.ts)

The private creative kit includes separately licensed artwork and fonts. The shipped Manrope font retains its [license](../app/static/assets/Manrope-OFL.txt). See [data attribution](research.md) for municipality sources.

## Outside the implementation

Production hosting for the operator dashboard, a sender, phone outreach, calendar invitations, ad publishing and a live performance reporting service are outside the assessment. German voice support and field validation would need separate evaluation.
