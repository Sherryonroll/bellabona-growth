# Research and geography

[Campaign workflow](workflows.md) · [Scoring](commercial.md) · [Privacy](privacy-and-controls.md)

## What a saved count means

An inventory includes candidates whose operating location is still unknown. The Nuremberg edition has 180 candidates, with 52 reviewed employer sites in the city and three in nearby municipalities. Two employers share an address, leaving 54 distinct address strings. The separate Leipzig edition also contains 180 candidates, of which five have accepted local workplaces. The other 175 have no accepted address. No candidates are borrowed from another campaign.

## Resolving a city

[Municipality lookup](../tools/municipalities.py) uses a local [index](../tools/gv100.json) with official keys, region, district and administrative seat postcode. It handles familiar aliases, umlauts and transliterations. A name collision requires additional context. The default preparation sweep covered 10,183 distinct round-tripping municipality names. This count covers order preparation, not address accuracy.

Core-city discovery requires workplace evidence, five postal digits and an explicit terminal locality. Same-name places have a stricter seat-postcode check. Legitimate sites may be missed. The resolver is neither a national postcode map nor a delivery serviceability check. Only the original Nuremberg area has a conservative regional option.

## Evidence lifecycle

The [discovery worker](../tools/discovery951.py) searches by city, sector and a simple German or English workplace term. Workforce and buyer constraints apply during evaluation. The [employer screen](../tools/employer_discovery.py) separates raw results, repeated hits, extracted employers and rejection reasons. The worker reuses reviewed evidence, prioritizes official location, contact and imprint pages, and skips machine files such as `llms.txt`.

**Research Required** retains named employers with unresolved sites, including interrupted reviews. An operator can record a dated company-domain HTTPS source, a complete local address and supporting text confirming a staffed workplace. A registered seat alone is insufficient. A manual decision is stored separately from the original order. No provider search is needed for this step.

Verified sites enter the saved city inventory. Overview, Lead Intelligence and Outreach Studio use the same campaign. New observations use the active scoring weights. Missing evidence stays visible and can block outreach. Neither a score nor a verified site establishes genuine interest. Refresh and missing-field requests remain previews without an independently reviewed source list.

## Data attribution

- © Statistisches Bundesamt (Destatis), 2026. [GV100AD, 31 December 2025](https://www.destatis.de/DE/Themen/Laender-Regionen/Regionales/Gemeindeverzeichnis/Administrativ/Archiv/GV100ADJ/GV100AD_31122025.html). The offline adaptation retains selected fields from municipal records of type 60, excluding unincorporated areas. Syntax and ambiguity rules narrow the selectable set. Keep the attribution with redistributed data.
- © GeoBasis-DE / BKG, VG250 municipal boundaries, dl-de/by-2-0. The [regional rules](../app/research/area_market.py) identify the source service, layer, research origin, rounding and 250 m buffer. The list excludes partially overlapping municipalities. The result is a screening boundary, without road-distance or delivery guarantees.
