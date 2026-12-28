"""Private assessment snapshots. Keep source URLs inert and separate from message content."""
import csv
import io
import json
from datetime import date
from zipfile import ZIP_DEFLATED, ZipFile

from ..research.exports import safe
from .portfolio import HOLD, REVIEW
from .studio import APPROVED
from .workbook import workbook


def csv_file(rows):
    out = io.StringIO(newline="")
    writer = csv.writer(out, quoting=csv.QUOTE_ALL)
    for row in rows:
        writer.writerow([safe(v) for v in row])
    return out.getvalue().encode("utf-8-sig")


def files(data):
    records = data["records"]
    persona = data["campaign"]["persona"]
    sample = "Synthetic demonstration" if data.get("synthetic") else "Private assessment"
    messages = [["Company", "Content type", "Channel", "Step", "Demo day", "Subject", "Body",
                 "Review", "Origin", "Persona", "Model", "Draft ID", "Version", "Usage",
                 "German subject", "English subject", "Combined subject", "German body", "English body",
                 "Complete bilingual email", "Language mode", "Translation revision", "Validation", "Quality"]]
    emails = [["Company", "Research status", "Step", "Day", "Combined subject", "Complete bilingual email", "Review"]]
    locales = {lang:[["Company", "Research status", "Step", "Day", "Subject", "Body", "Review"]] for lang in ("de", "en")}
    linkedin = [["Company", "Research status", "Step", "Day", "German", "English", "Selected", "Review"]]
    strategy = [["Company", "Rank", "Score", "Content type", "Target persona", "Professional", "Public role",
                 "Commercial hypothesis", "Opening question", "Closing invitation", "Proposed value"]]
    evidence = [["Company", "Reviewed fact", "Observed", "Source (text only)", "Source note", "Use"]]
    quality = [["Company", "Content type", "Channel", "Step", "Quality", "Issues", "Review", "Origin",
                "Generation or edit", "Translation", "Reviewed at (UTC)", "Language mode"]]
    limits = [["Company", "Content type", "Missing evidence", "Research question", "Uncertainty", "Site estimate", "Basis"]]
    for r in records:
        prefix = [r["company"], r["mode"]]
        strategy.append([r["company"], r["rank"], r["score"], r["mode"], persona, r["recipient"] or "Unknown",
                         r["role"], r["strategy"]["hypothesis"],
                         r["strategy"]["opportunity"], r["strategy"]["invitation"], r["strategy"]["value"]])
        limits.append(prefix + [", ".join(r["missing"]+r["blockers"]), r["question"], r["risk"],
                                r["estimate"] or "Unknown", r["method"]])
        sources = {e["id"]: e for e in r["evidence"]}
        for key in r["context"]["refs"]:
            e = sources[key]
            evidence.append([r["company"], e["fact"], date.fromisoformat(e["observed"][:10]),
                             e["url"], r["context"]["limit"], "Opening context"])
        for f in r["verified_facts"]:
            for key in f["evidence"]:
                e = sources[key]
                evidence.append([r["company"], f["text"], date.fromisoformat(e["observed"][:10]),
                                 e["url"], e["fact"], "Site check" if f["evidence"]==r["site_refs"] else "Context only"])
        for m, issues in zip(r["messages"], r["issues"], strict=True):
            step = prefix + [m["channel"], m["step"]]
            messages.append(step + [m["day"], m["subject"], m["body"], r["status"], m["origin"], persona,
                                     m["model"], r["draft_id"], r["content_version"], sample + " only. No sending.",
                                     m["subject_de"], m["subject_en"], m["combined_subject"], m["body_de"],
                                     m["body_en"], m["combined_body"], m["language_mode"], m["translation_revision"],
                                     m["validation_status"], "Blocked" if issues else "Passed"])
            lead = prefix+[m["step"], m["day"]]
            if m["channel"] == "Email":
                emails.append(lead+[m["combined_subject"], m["combined_body"], r["status"]])
                for lang, table in locales.items():
                    table.append(lead+[m["subject_"+lang], m["body_"+lang], r["status"]])
            else:
                linkedin.append(lead+[m["body_de"], m["body_en"], m["language_mode"], r["status"]])
            quality.append(step + ["Blocked" if issues else "Passed", " / ".join(issues), r["status"],
                                   m["origin"], m.get("edit_kind", m["reason"]), m["validation_status"],
                                   r["reviewed_at"], m["language_mode"]])
    overview = [["Scope", "Companies", "Email", "LinkedIn", "Decision"]]
    for mode, note in [(REVIEW, "Check the recipient and review all six messages before simulation."),
                       (HOLD, "Assessment only. Keep the research hold and block approval."),
                       ("Insufficient evidence", "Verify the site and supporting sources before drafting.")]:
        subset = [r for r in records if r["mode"] == mode]
        overview.append([mode, len(subset), *[sum(m["channel"] == channel for r in subset for m in r["messages"])
                                               for channel in ("Email","LinkedIn")], note])
    overview += [["Approved for simulation", sum(r["status"]==APPROVED for r in records), None, None,
                  "Approval covers one exact version. No sending or booking."],
                 [data["city"], None, None, None, f"{sample} for {persona}. Timing is hypothetical. No interest verified."]]
    tabs = [("Executive overview", "Bella&Bona outreach assessment", [36,14,12,14,62], overview),
            ("Company strategy", "Messaging by target persona", [35,8,9,24,24,26,26,36,55,40,58], strategy)]
    for name, title, rows in [("Bilingual emails", "One email · German and English", emails),
                              ("German emails", "German versions", locales["de"]),
                              ("English emails", "English versions", locales["en"])]:
        tabs.append((name, title, [30,23,17,9,38,86,22], rows))
    tabs += [("LinkedIn DE and EN", "LinkedIn · one language at a time", [29,23,17,9,48,48,14,24], linkedin),
             ("Evidence", "Sources for personalisation", [34,48,16,60,55,19], evidence),
             ("Quality and approval", "Private simulation decisions", [34,25,15,20,14,46,26,22,32,28,30,40], quality),
             ("Research limitations", "What still needs verification", [34,24,30,50,54,24,44], limits)]
    return {"Outreach_Sequences.xlsx": workbook(tabs),
            "Outreach_Sequences.csv": csv_file(messages),
            "Outreach_Sequences.json": json.dumps(data, ensure_ascii=False, indent=2).encode(),
            "Quality_Review.csv": csv_file(quality),
            "Research_Holds.csv": csv_file([limits[0]]+[line for line,r in zip(limits[1:], records) if r["research_hold"]])}


def package(data):
    out = io.BytesIO()
    with ZipFile(out,"w",ZIP_DEFLATED) as z:
        for name, blob in files(data).items():
            z.writestr(name,blob)
    return out.getvalue()
