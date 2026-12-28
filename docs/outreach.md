# Outreach Studio operator guide

S5 is a private assessment. No sending, account connections, phone calls, calendar or hosted CRM access. Do not upload the ZIP or the launcher. Keep the research worker off.

## Start in PowerShell

Use the repository root and the paired Docker Desktop volume. Check the service first.

```powershell
docker --context desktop-linux compose -p bb-s2-safe ps -a db
```

If stopped, start the existing service with `docker --context desktop-linux compose -p bb-s2-safe up -d --no-recreate db`. Expect a healthy local database on 127.0.0.1:54322. If the paired database or local files are missing, restore the pair before continuing. Never reset the volume.

```powershell
$env:BB_RESEARCH_STAGE = '0'
$env:BB_STUDIO_STAGE = '0'
$env:BB_OUTREACH_MODEL = 'qwen3:4b'
$env:GROWTH_PORT = '8768'
.\.venv\Scripts\python.exe -B -m tools.outreach_db
.\.venv\Scripts\python.exe -B -m app
```

Expect `bb_s5 studio ready` and the loopback console. In an isolated private browser window open the local file `private/open-research-8768.html` through Ctrl+O. Select **Outreach Studio** or visit http://127.0.0.1:8768/outreach after sign-in. The ordinary launcher is intentionally insufficient. The private launcher is a temporary sign-in proof. Close the window and press Ctrl+C in PowerShell after use.

## Two-minute founder walkthrough

Rehearse on a fresh synthetic fixture. Start it with the staging commands below and open `private/s5/browser.html` in an isolated profile. In Outreach Studio select **Reviewed offline templates** and **Generate missing**. Wait for 60 messages and return to Overview. This preparation happens before the recording. Only the synthetic fixture should be used for showing private screens outside the assessment.

| Time | Show | English narration |
|---|---|---|
| 0–12 s | Open Outreach Studio and select the first company | “These ten companies are a saved simulation. The Studio has sixty drafts. Twelve can go to review. Eight companies still need research.” |
| 12–25 s | Open Evidence and expand Supporting sources | “This job listing allows remote work for one role. That gives us a reason to ask about shared office days. We still don’t know actual attendance.” |
| 25–42 s | Choose Local AI assisted and Regenerate sequence. Confirm and read Current step. | “I’ll generate one sequence now. The local model evaluates two opening questions in both orders. When those choices disagree, we use the reviewed template.” |
| 42–57 s | Preview both languages. Scroll to the divider. Select LinkedIn and switch to English. | “Here’s one email with German first and English below. I can copy the whole email. LinkedIn stays in one language, and I can switch between the two.” |
| 57–73 s | Return to Email. Switch the buyer to Finance and inspect the new question and practical step. | “Let’s say a founder wants to speak to Finance. The evidence stays the same, but now we ask how participation affects a possible lunch subsidy. The planner uses fictional inputs only.” |
| 73–94 s | Return to Introduction. Review all six and approve the checked synthetic version. Compose in German, change the greeting to “Guten Morgen,” and save. | “This approval is only for the simulation. Even a small edit clears it. English is now marked for review, so I can check the pair or regenerate just the translation.” |
| 94–108 s | Regenerate English, confirm replacement and check Preview. Review all six and approve the checked version. | “My German edit stays in place. Both versions have passed the same checks. The new decision covers this exact text and recipient. Nothing is sent.” |
| 108–120 s | Saved replay, Office Manager, third company, Review all six, close and Private export | “Back in the saved portfolio, this company is still on hold. I can inspect the drafts, but approval is blocked. The export keeps those previews separate.” |

Use the actual outcome label. If the role is already saved, say “I’m opening the saved Finance version.” On a tie say “The model didn’t give us a stable choice, so the template supplied this opening.” On an accepted selection say “The model selected this opening question.” The other steps are reviewed components. Read the six messages before approving and allow extra time for any changed wording. The real private portfolio has no approvals.

An isolated synthetic browser run took **4.384 s** from opening the Studio through ZIP download. This included 1.311 s for Office generation and 1.329 s for the Finance branch. Each made two local requests and used a deterministic alternative. An earlier run took 8.813 s. These exclude setup, narration and human reading. Two minutes is a script target, not a measured human rehearsal.

## Working with languages

- **Preview** shows the selected subject and body. **Copy complete email** copies the subject, a blank line and the saved plain-text body. The separate copy buttons use one language each. The preview represents the 40-character plain-text divider visually. Pasting outside the private assessment is prohibited.
- **Compose** edits one language at a time. Save before switching. A save clears approval and marks the other text potentially outdated. Use **Validate pair** to retain two matching versions or confirm **Regenerate English** or **Regenerate German** to replace the target from an accepted source. A conflicting save requires reloading. Versions keep prior edits. A translation operation does not use external inference.
- Email defaults to **German + English**. LinkedIn defaults to German. The mode applies to all three steps of the selected channel at the selected company and buyer. A mode change creates a new version. Both language variants must pass even if one is hidden. Each connection request is limited to 200 characters per language.
- **Evidence** shows the premise, source, buyer focus, uncertainty, selected value and next step. The short commercial explanation is an editorial interpretation. On mobile, use **Generation options** to change the method. **Saved replay** reads a prior version and never starts inference. Choose a generation method before requesting a missing sequence.

## Redaktionsleitfaden für die deutsche Ansprache

- Schreiben Sie für eine Person mit wenig Zeit. Nehmen Sie einen konkreten Anlass aus einer bestätigten Quelle. Bevorzugen Sie vorhandene Mahlzeiten und Zuschüsse, dann Anwesenheit, belegte Veränderungen und Arbeitsabläufe. Verwenden Sie Größenangaben nur mit Standort, Zeitraum und erkennbarem Nutzen. Eine Adresse dient der Prüfung. Ohne besseren Anlass bleibt die Personalisierung schwach.
- Trennen Sie Beobachtung und Vermutung. Eine Stellenanzeige belegt die Bedingungen dieser Stelle. Fragen Sie nach der Anwesenheit. Leiten Sie daraus keine Schichtlücke, Unzufriedenheit oder aktuelle Einstellung ab. Nennen Sie bei älteren Quellen den Zeitraum oder verzichten Sie auf die Aussage.
- Verwenden Sie die Sie-Form und „Guten Tag,“. Bei eindeutig belegtem Namen ist als manuelle Variante „Guten Tag Vorname Nachname,“ möglich. Raten Sie keine Anrede. Vermeiden Sie Rechtsform, Straßenangabe, leere Komplimente, Superlative und künstliche Dringlichkeit.
- Beginnen Sie mit einem konkreten Anlass und einer Frage. Zeigen Sie in der zweiten E-Mail einen Ablauf, etwa die getrennte Planung von Sitzplätzen und Einzelbestellungen. Respektieren Sie beim Abschluss bestehende Angebote. Eine kurze Demo oder Verkostung bleibt eine Einladung. Versprechen Sie weder Lieferzeiten noch Einsparungen.
- Fragen Sie im Office Management nach der Organisation, im Personalbereich nach freiwilliger Teilnahme und im Finanzbereich nach den Annahmen für eine mögliche Bezuschussung. Halten Sie die Kontaktanfrage auf LinkedIn kurz. Stellen Sie danach eine andere Frage als per E-Mail und bieten Sie zum Schluss einen kleinen nächsten Schritt an.
- Lesen Sie den Text ohne Namen und Ortsangaben. Würde die Einleitung für einen fachfremden Betrieb genauso gut passen, suchen Sie in den freigegebenen Belegen nach einem besseren Anlass. Prüfen Sie auch die englische Vorschau. Markieren Sie verbleibende Unsicherheit und respektieren Sie jede Recherchesperre.

The runtime applies the supported subset through source matching, reviewed bilingual components, a bounded question prompt and server checks. Unrecognised benefit, move or hiring evidence needs separate review before its wording can be used. The role and context determine what choices are available. Qwen showed a strong first-position preference. Do not equate its selection with independent research, a factual check or editorial approval.

## Boundaries and recovery

- **Saved replay** reads the latest saved branch for the selected persona. It needs both local databases and matching source files, but no model. **Reviewed offline templates** generates a new deterministic version and is the default. **Local AI assisted** checks a first-email question twice in opposite orders. Ties, order changes, timeouts and invalid responses show a fallback reason. The other steps do not need a model.
- The model can select a German opening question from a reviewed pair. Only the persona, approved topic, generic situation and question choices enter the local model. Code inserts workplace or company references and attaches reviewed recipients separately. An unknown form of address stays neutral. The CTA, template and offer are versioned server-side. The planner link is a fixed assessment demo for fictional inputs only.
- Research holds stay binding. S5 permits private assessment previews on a linked workplace fact, never approval. Insufficient evidence blocks generation. A site fact cannot establish attendance, meal need or authority. Imported URLs remain inert. The strategy and objections are interpretations.
- Approval is for the whole sequence. Each edit, regeneration or decision appends a version. Review history shows up to 30 events for the company and current evidence revision. A source change supersedes the prior copy. Decisions are retained for audit. Current approval additionally requires the same session campaign revision, exact content, recipient, persona, source and offer. Missing or changed evidence blocks import until re-reviewed.
- The copy checker accepts reviewed variants, whitespace, the verified full-name option, listed greeting and sign-off edits, a short thanks and selected question rewrites. The wording “Wie planen Sie” can replace “Wie organisieren Sie” in an approved email. Free text is retained for review but unrecognised wording blocks approval, even if accurate. The exact duplicate check does not measure stylistic similarity. Reuse of common product and disclosure language is intentional.
- **Generate missing** works sequentially in the browser, one company per committed transaction. Pause between companies. After an interruption or ambiguous response, import again and resume missing sequences. A conflicting save returns a conflict. Compare versions before editing again. No background scheduler runs. Keep other local inference jobs idle during the demo.
- The operator can change city through Overview. The latest published founder run in that city supplies data. For another assessed run provide the reviewed JSON, handover, holds, top-ten CSV and evidence CSV in the same format under the private outreach input directory scoped by workspace and run. The S4 folder is the fallback only when its files exactly match the authorised publication. New cities need their own publication. No fresh search is started.
- Private ZIP contents include the nine-sheet workbook, bilingual sequence CSV, quality CSV, hold CSV and `build2.outreach.v2` JSON. The JSON includes the run and campaign, source revision, reviewed rows, evidence, strategies, provenance, decisions and `send_allowed=false`. Selected output remains in subject and body. The paired fields retain both languages and the combined email separately. Older single-language records remain in storage under the old rules and must be regenerated for the new review. The schema grants no action capability. Keep exports in an ignored private directory.
- The dedicated editor can only select and append events scoped by workspace and run. This single-operator assessment does not establish independent reviewer identities. Local model choices are `qwen3:4b` and `qwen3:8b`. Neither changes the research or evidence-lab default.

## Reproduce the checks

```powershell
.\.venv\Scripts\python.exe -B -m pytest -q
node --test tests/intake.mjs
.\.venv\Scripts\python.exe -B -m tools.outreach_db --stage
.\.venv\Scripts\python.exe -B -m tests.outreach_db
.\.venv\Scripts\python.exe -B -m tests.outreach_fixture
```

From another terminal run `node tests/outreach.cjs`. The fixture uses 127.0.0.1:8775, a fresh synthetic scope and a separate staging editor. Stop the fixture with Ctrl+C. The private captures contain fictional identities. Run `.\.venv\Scripts\python.exe -B -m tools.outreach_compare` only for an intentional four-request synthetic local model comparison. It replaces the private comparison report.
