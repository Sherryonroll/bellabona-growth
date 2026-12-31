# Hosted intake boundaries

[Planner](planner.md) · [Configuration](setup.md) · [Controls](privacy-and-controls.md)

Cloudflare Pages serves the reviewed static planner. The Supabase function checks the expected origin and Turnstile proof, validates fields and recomputes the plan before the database transaction. A restricted operator can inspect hosted assessment records through a separate TLS-verified read-only connection. The local CRM cannot edit those hosted tasks.

The reviewed repository substitutes a non-operational project reference for the hosted project identity. Tests use fictional credentials and exercise strict validation. No real connection string, participant details, provider account settings or deployment approval is included.

A previous authorized hosted check found one fictional receipt and an internal task. The repository review made no hosted submission and used no hosted database. A successful page load alone is insufficient proof of intake. Any later deployment needs separate configuration, identity and certificate review, scoped access tests, abuse protection, retention settings and explicit release approval.
