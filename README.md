# Bella&Bona Growth OS

**An AI-assisted growth platform for workplace lunch expansion.**

An independent AI Growth Internship assessment for Bella&Bona by **Muhammad Shaheer Sarfraz**.

[Try the Office Lunch Planner](https://bellabona-lunch-planner.pages.dev/) · [Explore the workflow](docs/workflows.md) · [Run the offline checks](docs/testing.md)

## Why start with the workplace?

An employer with 2,000 staff might have only 40 people in the target office on Tuesday. A factory with a canteen might need meals after it closes. In the first case, check attendance. In the second, check shift coverage.

Growth OS ranks workplaces by evidence of local need. An operator can inspect the sources, prepare bilingual drafts, rehearse a buyer conversation and create ads. Office managers can estimate lunch costs through the public calculator.

## Product preview

![Campaign Overview showing the Nuremberg assessment funnel and the difference between candidates and verified sites](docs/assets/overview.png)

| Lead Intelligence | Outreach Studio |
|---|---|
| ![Five fictional employers with different evidence gaps](docs/assets/leads.png) | ![Fictional employer ready for private draft review](docs/assets/outreach.png) |
| **Voice Studio** | **Creative Studio** |
| ![Scripted role-play and Berlin test calendar](docs/assets/voice.png) | ![German creative brief and saved campaign gallery](docs/assets/creative.png) |

The overview shows aggregate research. Company examples use fictional records. The [calculator preview](docs/planner.md) shows the estimate before the enquiry form.

## The four assessment builds

| Build | Business question | Implementation and observable output | Status |
|---|---|---|---|
| AI Lead Generation Engine | Which offices merit a closer look? | City-specific searches, workplace evidence and visible scores produce a ranked employer list and a top ten. | Saved research reviewed. Fresh discovery needs separate authorization. |
| AI Voice Outreach Assistant | What should we ask, and what did the buyer agree to? | Three emails and three LinkedIn drafts per employer, a voice role-play, a reviewed test appointment and a CRM next step. | Drafts held. Scripted and consented browser simulations only. |
| Creative Advertising Engine | Which lunch problem should an ad address? | A brief becomes static art, a four-card carousel or a silent video. Batch exports include metadata and technical checks. | Local rendering verified. Human approval pending. |
| Interactive Lead Magnet | What would a lunch benefit cost this team? | Daily attendance and subsidy inputs produce an estimate. A successful enquiry creates one internal task. | [Public assessment calculator](https://bellabona-lunch-planner.pages.dev/) for fictional details only. |

## How the work connects

```mermaid
flowchart TD
  A[City and buyer] --> B[Research and discovery]
  B --> C[Validate workplace evidence]
  C --> D[Score and rank]
  D --> E{Human review}
  E -->|Missing evidence| C
  E -->|Eligible| F[Prepare private outreach]
  A -->|Fictional scenario| G[Voice assessment]
  G --> H[Review outcome and test appointment]
  H --> I[CRM follow-up]
  A -->|Apply supported brief| J[Creative campaign]
  J --> K[Office Lunch Planner]
  K -->|Optional form| L[Enquiry capture]
  L --> M[Internal CRM task]
```

Discovery cannot start a call. Approval cannot send a message. Planner enquiries and voice exercises stay separate in the CRM.

## What the assessment demonstrated

| Evidence | Observed result |
|---|---|
| Nuremberg region | 180 candidates, 55 reviewed employer workplaces and 10 prioritized employers |
| Research coverage | 204 of 330 fields populated. Only **one** employer had all six fields. |
| Outreach | 60 German and English message pairs across the ten employers. All sequences remain held. |
| Voice | 11 scripted scenarios. A separately consented English role-play was reviewed previously. |
| Creative | 30 units across ten angles. Ten statics, ten carousels and ten videos await human approval. |
| Geographic preparation | 10,183 distinct German municipality names resolved offline and produced a default research order. A Berlin trial identified three employers. None had a verified local workplace. |
| Final source checks | 1,168 Python tests, 10 Node tests, 86 JavaScript syntax checks and three isolated PostgreSQL exercises passed. See [browser coverage and limitations](docs/testing.md). |

**No employer qualified as a commercial opportunity. No customers were acquired.** A reviewed workplace can still lack a confirmed buyer, suitable meal demand or genuine interest. The score prioritizes research. It does not predict conversion.

## Example operator workflow

1. Select **Nuremberg → Office Manager**. In Lead Intelligence, change the minimum local workforce. Adjust the weights and choose **Recalculate rankings**.
2. Open **Review & verify evidence**. Compare the source and date with the workplace. Record only supported facts. Use **Simulation** for fictional changes.
3. In practice, open **Example Logistics Demo** and transfer it to Outreach Studio. Prepare six messages, compare both languages and review the exact version before approving it privately.
4. In Voice Studio, choose **Scenario Simulator**. Select a free Berlin time, run the exercise and check the full appointment readback and agreement before saving a test booking.
5. In Creative Studio, review the city, buyer and hook, then render the formats. Open the local planner from a creative, use fictional details and follow its receipt to the CRM task.

**Changing the market.** In Discover, enter München or Munich and select **Validate city**. Both identify the same municipality. Open its saved campaign or prepare a core-city order for three employers. Stop at **Approval required**. The offline simulation uses a separate dataset. A validated city does not establish delivery coverage.

## Architecture

```mermaid
flowchart TB
  subgraph Local["Private application"]
    UI[Operator dashboard] --> API[FastAPI]
    API --> AI[Ollama and Qwen]
    API --> DB[(PostgreSQL and protected files)]
    API --> R[Research worker]
    API --> V[Voice review and test calendar]
    API --> C[Creative rendering]
  end
  R -.->|Two approvals| T[Tavily]
  V -.->|Consent and authorization| RT[Retell]
  subgraph Public["Hosted assessment planner"]
    P[Cloudflare Pages] --> E[Verified Supabase intake]
    E --> H[(Enquiry and CRM task)]
  end
  C -.->|Tagged destination| P
  API -.->|Restricted read only| H
```

The [architecture guide](docs/architecture.md) explains the storage boundaries, local planner and optional provider paths.

## Technology stack

| Purpose | Technology | Evidence |
|---|---|---|
| Private application and data | Python, FastAPI, Jinja, JavaScript, PostgreSQL, Docker | Local application and transaction tests |
| Evidence and language | Ollama, Qwen3 4B, Python validation | Local inference, metered Tavily retrieval and offline provider simulations |
| Voice | Retell browser SDK, English Emma profile | Prior consented role-play. Mock sessions in final testing |
| Creative | Playwright, Chromium Canvas, FFmpeg and ffprobe | Local renders and media checks |
| Inbound | Cloudflare Pages, Turnstile, Supabase Edge Functions, Deno and PostgreSQL | Existing public deployment and previously verified hosted receipt |

See [technology and operating requirements](docs/technology-stack.md) for versions and the distinction between deployed services and future work.

## Installation and testing

**Clean checkout.** On Windows with Python 3.12, PowerShell and Node.js installed, run the offline regression suites from the repository root. Installing dependencies may require internet access.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
node --test tests/intake.mjs tests/pipeline.mjs
```

The [setup guide](docs/setup.md) covers the standalone dashboard, Playwright, Chromium, Docker, Deno, PostgreSQL, Ollama, FFmpeg and ffprobe. A checkout excludes operator credentials, saved research, recordings and the private creative kit.

**Prepared demonstration workstation only.** From its outer project directory, the operator starts the integrated application with

```powershell
& .\private\S9\Development\Start-GrowthOS.ps1
```

This command uses a separately provisioned workspace. The repository copy uses a placeholder for the hosted project identity. [Verification notes](docs/testing.md) distinguish offline checks, isolated databases, browser simulations and prior provider evidence.

## Public planner

[Open the Office Lunch Planner](https://bellabona-lunch-planner.pages.dev/). With 120 people on site on Tuesday, 40% participation and €3 per meal, the employer contributes €144 a week or €576 over four weeks. Change the attendance or delivery days to see the estimate update. Use fictional data only. The optional form captures a name, company, work email and headcount for internal review.

## Privacy and operating limits

Research starts only after a Windows operator check and explicit in-app approval of the prepaid allowance. [Lead Intelligence](docs/research.md) keeps unresolved employers in **Research Required**. Verifying a workplace alone does not clear a draft for outreach. Interactive voice testing needs explicit consent. Private recordings and decisions stay in restricted storage. No sender, telephone outreach, external calendar or ad publisher is connected. See [privacy and controls](docs/privacy-and-controls.md).

## What remains open

Local headcount, canteen coverage and buyer authority need more evidence. The final discovery corrections were tested with simulated provider responses. A new live run remains unverified. Commercial use would require an approved deployment, contact permissions, German voice evaluation and real demand validation. Campaign feedback should compare qualified enquiries and cost per qualified company once measurement is authorized.

## Author

**Muhammad Shaheer Sarfraz** · Independent AI Growth Internship assessment developed for Bella&Bona.
