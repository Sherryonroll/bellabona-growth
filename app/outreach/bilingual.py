"""One message with two reviewed language variants. Persist the exact selected output."""
import re

from ..core import Problem
from .language import render
from .portfolio import REVIEW, valid_identity

DIVIDER = "-" * 40
OK = "Consistent"


def output(m):
    email = m["channel"] == "Email"
    mode = m["language_mode"]
    if mode not in (("both", "de", "en") if email else ("de", "en")):
        raise Problem(409, "language", "Choose a supported language for this channel.")
    title = m["subject_de"]+" | "+m["subject_en"] if email else ""
    body = ("English version below\n\n"+m["body_de"]+"\n\n"+DIVIDER+
            "\n\nEnglish\n\n"+m["body_en"]) if email else ""
    return dict(combined_subject=title, combined_body=body,
                subject=title if mode == "both" else m["subject_"+mode],
                body=body if mode == "both" else m["body_"+mode],
                english=(m["subject_en"]+"\n"+m["body_en"]).strip())


def canonical(s):
    return " ".join(s.split())


def recognised(row, role, i, m, lang):
    """Match complete clauses and evidence, never individual keywords as proof."""
    title = canonical(m["subject_"+lang])
    text = canonical(m["body_"+lang])
    en = lang == "en"
    recipient = row["recipient"]
    named = thanks = False
    if i < 3:
        if row["mode"] == REVIEW and recipient and valid_identity(recipient) and len(recipient.split()) >= 2:
            greet = "Hello" if en else "Guten Tag"
            named = text.startswith(f"{greet} {recipient}, ")
            if named:
                text = greet+", "+text[len(greet+" "+recipient+", "):]
        if en:
            text = re.sub(r"^(Good morning|Hi), ", "Hello, ", text)
            text = re.sub(r"(Best regards|Best wishes|Regards), Bella&Bona$", "Kind regards, Bella&Bona", text)
        else:
            text = re.sub(r"^(Guten Morgen|Hallo), ", "Guten Tag, ", text)
            text = re.sub(r"(Beste Grüße|Viele Grüße|Mit freundlichen Grüßen) Bella&Bona$", "Freundliche Grüße Bella&Bona", text)
        ending = "Kind regards, Bella&Bona" if en else "Freundliche Grüße Bella&Bona"
        note = ("Thank you for your time." if en else "Vielen Dank für Ihre Zeit.")+" "+ending
        thanks = text.endswith(" "+note)
        if thanks:
            text = text[:-len(note)]+ending
    for pick in (0, 1):
        subject, body = render(row, role, i, [pick]*6, en)
        if title != canonical(subject):
            continue
        baseline = canonical(body)
        variants = [("How do you organise", "How do you plan"), ("May I", "Could I")] if en else [
            ("Wie organisieren Sie", "Wie planen Sie"), ("Wäre es für Sie hilfreich", "Würde es Ihnen helfen"),
            ("Darf ich Ihnen", "Könnte ich Ihnen"), ("Soll ich Ihnen", "Darf ich Ihnen")]
        if text == baseline or any(text == baseline.replace(a, b, 1) for a,b in variants):
            return pick, named, thanks
    return None


def check(row, role, i, m):
    if "language_mode" not in m:
        return "Legacy draft. Regenerate before review."
    if any(m.get(k) != v for k,v in output(m).items()):
        return "Output differs from the language fields. Check for an unsupported claim."
    de, en = (recognised(row, role, i, m, lang) for lang in ("de","en"))
    if de is None or en is None:
        lang = "de" if de is None else "en"
        raw = m["subject_"+lang]+" "+m["body_"+lang]
        if re.search(r"\d|%|Kantine|garantier|Beschäftigte|sparen|Sie haben|guarantee|employees|savings", raw, re.I):
            return lang.upper()+" · Possible unsupported claim. Restore verified copy."
        return lang.upper()+" · Unrecognised wording. Editorial review required."
    if de != en:
        return "Different meanings. Regenerate the outdated translation."
    if m.get("stale"):
        return m["stale"].upper()+" potentially outdated. Validate both versions or regenerate."
    return OK


def finish(row, role, i, m):
    m.update(output(m))
    m["validation_status"] = check(row, role, i, m)
    return m


def create(row, role, i, picks, version, previous, **meta):
    de, body_de = render(row, role, i, picks)
    en, body_en = render(row, role, i, picks, True)
    mode = previous["language_mode"] if previous else ("both" if i < 3 else "de")
    return finish(row, role, i, dict(meta, subject_de=de, subject_en=en, body_de=body_de,
                  body_en=body_en, translation_revision=version, language_mode=mode, stale=""))


def revise(row, role, i, old, cmd):
    if cmd.translation_revision != old["translation_revision"]:
        raise Problem(409, "translation", "Translation changed. Reload and compare versions.")
    src = cmd.language
    dst = "en" if src == "de" else "de"
    m = dict(old, translation_revision=cmd.version+1)
    if cmd.action == "edit":
        if not cmd.body.strip() or "\x00" in cmd.subject+cmd.body or (i >= 3 and cmd.subject):
            raise Problem(409, "edit", "Check the message and channel.")
        title, body = "subject_"+src, "body_"+src
        same = all(canonical(old[k]) == canonical(v) for k,v in ((title,cmd.subject),(body,cmd.body)))
        m[title], m[body] = cmd.subject, cmd.body
        match = recognised(row, role, i, m, src)
        m.update(stale=dst, origin="Human edit", reason="", model=None, decision="", selection=None,
                 edit_kind="Formatting only" if same else "Safe wording" if match else "Review required")
    elif cmd.action == "translate":
        match = recognised(row, role, i, old, src)
        if not match or not cmd.replace_translation:
            raise Problem(409, "translation", "Use supported source wording and confirm target replacement.")
        pick, named, thanks = match
        title, body = render(row, role, i, [pick]*6, dst=="en")
        if named:
            body = body.replace(",", " "+row["recipient"]+",", 1)
        if thanks:
            note = "Thank you for your time." if dst=="en" else "Vielen Dank für Ihre Zeit."
            main, sign = body.rsplit("\n\n", 1)
            body = main+"\n\n"+note+"\n\n"+sign
        m["subject_"+dst], m["body_"+dst] = title, body
        m.update(stale="", origin="Reviewed translation", model=None, selection=None, decision="",
                 reason="", edit_kind=src.upper()+" retained")
    else:
        m["stale"] = ""
    finish(row, role, i, m)
    if cmd.action != "edit" and m["validation_status"] != OK:
        raise Problem(409, "translation", m["validation_status"])
    return m
