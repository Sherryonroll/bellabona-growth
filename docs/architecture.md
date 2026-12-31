# Architecture

[Overview](../README.md) · [Technology](technology-stack.md) · [Operating controls](privacy-and-controls.md)

The private product runs on one Windows workstation. A separate static calculator and intake service handle public assessment enquiries. The calculator can show an estimate even when the private application is offline.

## Local application

```mermaid
flowchart TD
  A[PowerShell launcher] --> B[Node and Playwright]
  B --> C[Authenticated Chromium tab]
  B --> D[FastAPI on loopback]
  C --> D
  D --> E[Workspace and session checks]
  E --> F[Campaigns and lead review]
  F --> G[(Read-only publication)]
  F --> H[(Protected order and decision files)]
  F --> I[Overview and private drafts]
  E --> J[Local language analysis]
  J --> K[Ollama]
  E --> L[Voice and calendar]
  E --> M[Creative job queue]
  M --> N[Chromium Canvas and FFmpeg]
  L --> O[(Scoped PostgreSQL databases)]
  M --> O
  C --> P[Local planner]
  P --> Q[Deno intake]
  Q --> O
```

[The launcher](../tools/growth.cjs) exchanges a one-time launch value for a private session and opens one dashboard tab. [The application assembly](../tools/unified.py) assigns separate scopes to the parent research session, practice drafts, creative work, simulated bookings and attended review. The sidebar navigates real pages on the same origin. The public calculator never receives the operator session.

| State | Owner and persistence |
|---|---|
| Saved research and historical drafts | The paired PostgreSQL service on port 54329. Original evidence and export editions remain unchanged. |
| Working campaign | [Campaigns](../tools/campaigns.py) serializes profile updates and checks the session revision and saved version. Windows-protected files retain profiles, orders, decisions and campaign sequences. |
| Accepted observations | [Workplace inventory](../tools/city_records.py) reads sealed progress files for the current workspace and market. Name or domain plus normalized workplace address links repeated observations. Different employers can share a building. |
| Booking, practice and creative | Separate restricted databases on port 54322. A creative worker claims queued jobs. Test appointments use scoped transactions. |
| Local intake | A loopback handler on port 54321 writes fictional enquiries and tasks to the local planner database. |
| Hosted intake | A restricted writer saves the public assessment form. A separately configured operator can search read-only over verified TLS. There is no background synchronization. |

## Research and approval

```mermaid
flowchart LR
  A[Free city check] --> B[Order preview]
  B -.-> C[Operator seal]
  C -.-> D[In-app confirmation]
  D -.-> E[Metered discovery]
  E --> F{Workplace verified?}
  F -->|Yes| G[City inventory]
  F -->|Unresolved| H[Research Required]
  H -->|Documented human verification| G
  G --> I[Scoring and evidence holds]
  I --> J[Private draft review]
```

The [order specification](../tools/order95.py) records the market, buyer, search terms, employer count and time limit. [Operator review](../tools/research_review.py) checks the source fingerprint and reconciles prior receipts before the two approval steps. The [attended worker](../tools/discovery951.py) reserves each request before dispatch and checkpoints the outcome. The dashboard refreshes progress automatically. A separate historical PostgreSQL grant queue cannot authorize these orders. Offline simulation uses synthetic input and consumes no provider credits.

## What AI does

The local model interprets supplied evidence, compares wording, proposes translations and suggests campaign questions. Schema checks and source references restrict what can be displayed. The campaign sequence generator uses reviewed bilingual variants. Code controls prices, eligibility, suppression, approval, scheduling and transactions. The model has no authority to contact a prospect or write a booking.

## Voice and acquisition

A scripted fixture or a consenting participant supplies a fictional conversation. Only the separately authorized browser exercise uses a hosted agent. A human checks the outcome and the Berlin appointment before the [booking store](../app/booking/storage.py) rechecks availability and saves the decision.

A [creative brief](../app/creative/catalog.py) identifies the city, audience, format and revision. The renderer emits media and a tagged destination. The local operator can follow a tagged link into a fictional calculation. In the public deployment, Cloudflare Pages serves the calculator and Turnstile gates the [Supabase handler](../supabase/functions/intake/handler.mjs). Server-side recalculation and the request key protect intake from altered totals and duplicate saves.
