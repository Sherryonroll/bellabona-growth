"""Bilingual copy deck. Buying situations are questions, never employer claims."""
import re

from ..campaign import PERSONAS
from .questions import CONTACT, INVITATION, OPTIONS
from .angles import ANGLES

PLANNER = "https://bellabona-lunch-planner.pages.dev"
# Topic, discovery, follow-up, budget or logistics example, invitation.
STRATEGIES = dict(zip(PERSONAS, [
    ("Mittagspause im Büro|Lunch at the office",
     "Welche Absprachen rund ums Mittagessen würden Sie sich gern sparen?|What coordination around lunch would you like to avoid?",
     "Wer würde die Bestellungen bündeln, wenn die Besetzung täglich wechselt?|Who would collect orders if attendance varied daily?",
     "eine Woche mit wechselnder Anwesenheit|a week with varying attendance",
     "ein Beispiel für einen gemeinsamen Bürotag|an example for a shared office day"),
    ("Mittagessen als Teamangebot|Lunch as a team benefit",
     "Was müsste ein gemeinsames Mittagessen bieten, damit sich unterschiedliche Teams angesprochen fühlen?|What would make a shared lunch appeal to different teams?",
     "Wie würden Sie herausfinden, welche Auswahl sich die Mitarbeitenden wünschen?|How would you learn what choices employees want?",
     "freiwillige Teilnahme am Teamtag|optional participation on team days",
     "eine Idee für einen gemeinsamen Mittagstisch|an idea for a shared lunch"),
    ("Anlieferung zur Mittagspause|Lunchtime deliveries",
     "Wo wäre eine Übergabe möglich, ohne die Abläufe am Empfang zu stören?|Where could a delivery be received without disrupting reception?",
     "Wie viel Zeit wäre zwischen Anlieferung und Pausenbeginn sinnvoll?|How much time would you allow between delivery and the break?",
     "eine Übergabe mit festem Zeitfenster|a handover in a fixed time window",
     "einen möglichen Ablauf für die Übergabe|a possible handover plan"),
    ("Budget für den Mittagstisch|Lunch budget",
     "Wie würden Sie einen Essenszuschuss bei schwankender Teilnahme kalkulieren?|How would you budget for a lunch subsidy if participation varied?",
     "Welche Obergrenze pro Monat wäre für Ihre Planung sinnvoll?|What monthly ceiling would be useful for planning?",
     "Monatsbudget bei wechselnder Teilnahme|monthly budget with varying participation",
     "eine Beispielrechnung zum Monatsbudget|a sample monthly budget"),
    ("Mittagessen als Zusatzleistung|Lunch as an employee benefit",
     "Woran würden Sie erkennen, ob sich ein gemeinsamer Mittagstisch für den Betrieb lohnt?|How would you judge the value of a shared lunch to the business?",
     "Welche Kriterien müssten für einen Versuch im kleinen Rahmen erfüllt sein?|What criteria would you set for a small trial?",
     "einen Test mit einem einzelnen Team|a trial with one team",
     "eine mögliche Entscheidungshilfe|a possible decision aid"),
    ("Anforderungen an die Verpflegung|Catering requirements",
     "Welche Kriterien zählen für Sie bei der Auswahl eines Mittagessensangebots?|What criteria matter when choosing a lunch service?",
     "Wie würden Sie Bestellablauf und Verpackung im Vergleich gewichten?|How would you weigh ordering and packaging in a comparison?",
     "einen Vergleich bei gleicher Bestellmenge|a comparison at the same order volume",
     "eine kurze Übersicht der Bestellschritte|a short overview of the ordering steps"),
], strict=True))

# The same evidence supports different buyer decisions. Never pass a source or a contact to the model.
VALUES = (
    "Bei Bella&Bona bestellen Mitarbeitende selbst. Wir liefern das Mittagessen ins Büro.|With Bella&Bona, employees order individually and we deliver lunch to the office.",
    "Bei Bella&Bona wählt jeder sein Gericht selbst aus. Wer möchte, kann sich dazusetzen und mit dem Team zu Mittag essen.|With Bella&Bona, the team can eat together while each person chooses a dish. Participation could stay optional.",
    "Bella&Bona liefert Mittagessen in Mehrwegverpackungen ins Büro. Vorab würde ich mit Ihnen einen möglichen Übergabeort prüfen.|Bella&Bona delivers office lunches in reusable packaging. I’d first check a possible handover point with you.",
    "Bei Bella&Bona können Sie als Arbeitgeber einen Teil des Essenspreises übernehmen. Für die Budgetplanung zählen der Zuschuss pro Essen und die tatsächliche Teilnahme.|With Bella&Bona you decide whether to subsidise lunch. The amount per meal and actual participation determine the budget.",
    "Mit Bella&Bona könnten Sie einen Mittagstisch zunächst für ein Team prüfen. Die Mitarbeitenden wählen ihre Gerichte selbst aus.|You could consider Bella&Bona for one team first. Employees choose their own dishes.",
    "Bei Bella&Bona bestellen Mitarbeitende einzeln. Wir liefern in Mehrwegverpackungen ins Büro. Beides könnte in Ihren Anbietervergleich einfließen.|With Bella&Bona, people order individually and we deliver in reusable packaging. Both points could inform a supplier comparison.",
)
PRACTICE = (
    "",
    "Als ersten Schritt könnten Sie im Team fragen, was wichtiger ist, die gemeinsame Zeit oder die Auswahl beim Essen. Auch wer sein Essen mitbringt, könnte an der Pause teilnehmen.|You could first ask whether shared time or menu choice matters more. People who bring lunch could still join.",
    "Ich würde den Weg vom Empfang bis zum Pausenraum durchgehen. Wichtig ist, wer die Lieferung annimmt und wann die Gerichte am Tisch sein sollen.|I’d walk through the route from reception to the break room and check who receives the delivery and when people want to eat.",
    "Für die Monatsrechnung bleibt der Zuschuss pro Gericht gleich. Als Beispiel nehmen wir zwei Tage mit unterschiedlicher Beteiligung. So sehen Sie, wie sich ein gut besuchter Bürotag auf das Budget auswirkt.|For a monthly estimate, keep the contribution per meal fixed. Compare two days with different turnout to see how a busy day would affect the budget.",
    "Für einen kleinen Versuch könnten Sie vorher festlegen, woran Sie den Nutzen erkennen würden. Eine Möglichkeit wäre, nach der ersten Woche nach der Bereitschaft zur erneuten Teilnahme zu fragen.|For a small trial you could define success up front, for instance by asking after a week who would join again.",
    "Für einen fairen Vergleich würde ich von derselben Anzahl an Essen ausgehen. Dann ließen sich Bestellweg, Übergabe und Umgang mit der Verpackung einzeln prüfen.|For a fair comparison I’d use the same meal count and then check ordering, handover and packaging.",
)
CONNECT = (
    "Darf ich mich dazu mit Ihnen vernetzen?|May I connect with you about this?",
    "Darf ich mich zum Thema Teamessen mit Ihnen vernetzen?|May I connect with you about team lunches?",
    "Darf ich Sie zur Anlieferung fragen?|May I ask about deliveries?",
    "Vernetzen wir uns zum Thema Essenszuschuss?|May we connect about lunch subsidies?",
    "Vernetzen wir uns zum Thema Benefits?|Could we connect about benefits?",
    "Tauschen wir uns zum Einkauf aus?|Could we exchange ideas about procurement?",
)
# One practical link between the documented setting and what individual ordering could change.
OFFICE = {
    "shared": "Bella&Bona könnte an einem weiteren Tag ergänzend ins Büro liefern. Wer mitessen möchte, bestellt selbst.|Bella&Bona could deliver to the office on an additional day. Anyone interested could order individually.",
    "remote": "Bei Bella&Bona bestellt jeder sein Mittagessen selbst. So könnten Sie gemeinsam Pause machen, ohne vorher eine Sammelbestellung zu organisieren.|With Bella&Bona, everyone orders their own meal. You could still have lunch together without organising a group order.",
    "advertising": "Wer mittags im Büro bleibt, könnte bei Bella&Bona einzeln bestellen. Wir liefern das Essen ins Büro.|With Bella&Bona, anyone staying in for lunch could order their own meal. We deliver to the office.",
    "print": "Bella&Bona liefert Mittagessen ins Büro. Ob das eine sinnvolle Ergänzung wäre, hängt auch von den Pausenzeiten und einem möglichen Catering vor Ort ab.|Bella&Bona delivers office lunches. Whether that could complement any existing catering depends in part on break times.",
    "plant": "Bei Bella&Bona wählen Mitarbeitende ihre Gerichte einzeln aus. Das könnte eine bestehende Verpflegung für einzelne Schichten ergänzen.|With Bella&Bona, each person chooses their own dish. That could complement existing meal options for particular shifts.",
    "workshop": "Bei Bella&Bona wählen Mitarbeitende ihre Gerichte selbst aus. Ob eine Lieferung zur Pause möglich wäre, müssten wir vor Ort klären.|With Bella&Bona, employees choose their own dishes. We’d need to check whether delivery at break time is feasible on site.",
    "room": "Bei Bella&Bona wählt jeder sein Gericht selbst aus. Wir liefern ins Büro, sodass sich das Team zum Essen am selben Tisch treffen kann.|With Bella&Bona, everyone chooses a dish. We deliver to the office so the team can sit down together.",
    "admin": "Bei Bella&Bona bestellen Mitarbeitende selbst. Ein Arbeitgeberzuschuss ist optional.|With Bella&Bona, employees order individually. An employer contribution is optional.",
    "staffing": "Bei Bella&Bona bestellt jeder selbst. Für ein gemeinsames Essen müssten Sie also keine Bestellliste für alle Beschäftigten führen.|With Bella&Bona, everyone orders individually. You wouldn’t need to keep an order list for the entire workforce.",
    "events": "Bella&Bona liefert Mittagessen ins Büro. Das Team könnte sich auch zwischen zwei Besprechungen zum Essen treffen, ohne sich auf ein Menü einigen zu müssen.|Bella&Bona delivers office lunches. The team could eat between meetings without having to agree on a single menu.",
}
# Controlled next steps. No calendar action or delivery promise.
NEXT = (
    "die Organisation vor Ort|on-site coordination",
    "die Teilnahme im Team|team participation",
    "die Übergabe|handover",
    "einen möglichen Zuschuss|a possible subsidy",
    "einen ersten Test|a first trial",
    "die Auswahlkriterien|selection criteria",
)


def short_name(company):
    return re.sub(r"\s+(?:g?GmbH(?: & Co\. KG)?|AG|SE|KG|e\.V\.)$", "", company).strip()


def planner(kind, role):
    return role == 3 or (role == 1 and kind in ("shared", "room", "remote")) or (
        role == 0 and kind in ("remote", "admin", "staffing"))


def choices(row, persona):
    from . import practice
    if row.get("practice_copy") and persona in practice.COPY:
        return practice.variants(persona)
    from . import site_copy
    situation=site_copy.selected(row,persona)
    if situation:return site_copy.options(situation)
    kind = row["context"]["kind"]
    scene = ANGLES[kind]
    practical, invite, discover = OPTIONS[kind]
    role = PERSONAS.index(persona)
    _, first, second, _, cta = STRATEGIES[persona]
    topic, step = NEXT[role].split("|")
    item, english = cta.split("|")
    if role == 1:
        discover = "Wie könnten auch Kollegen mitessen, die selten im Büro sind?|How could colleagues who rarely come to the office join lunch too?"
    elif role == 3:
        discover = "Welche Beteiligung würden Sie für eine erste Rechnung annehmen?|What participation rate would you assume for a first estimate?"
    return [
        [scene.ask, scene.alternate] if role == 0 else [first, second],
        ["", practical if role == 0 else f"Soll ich Ihnen {item} schicken?|May I send you {english}?"],
        [INVITATION[kind], invite] if role == 0 else [
            f"Gern zeige ich Ihnen {item}.|I’d be glad to show you {english}.",
            f"Wollen wir kurz über {topic} sprechen?|Would you like to discuss {step} briefly?"],
        [CONTACT[kind][0], scene.connect] if role == 0 else [
            CONNECT[role], f"Sprechen wir über {topic}?|Could we discuss {step}?"],
        [scene.discover, discover] if role == 0 else [
            f"Wer würde bei Ihnen über {topic} entscheiden?|Who would decide on {step}?",
            discover if role in (1, 3) else f"Was ist Ihnen wichtig, wenn es um {topic} geht?|What matters to you about {step}?"],
        [CONTACT[kind][1], scene.tip] if role == 0 else [
            f"Soll ich Ihnen {item} skizzieren?|May I outline {english} for you?",
            f"Wäre ein Austausch über {topic} hilfreich?|Would a discussion about {step} help?"],
    ]


def render(row, persona, index, picks, english=False):
    from . import practice
    if row.get("practice_copy") and persona in practice.COPY:
        return practice.render(row,persona,index,picks[index],english,short_name(row["company"]))
    from . import site_copy
    situation=site_copy.selected(row,persona)
    if situation:return site_copy.render(situation,row,index,picks[index],english,short_name(row["company"]))
    role = PERSONAS.index(persona)
    kind = row["context"]["kind"]
    scene = ANGLES[kind]
    brand = short_name(row["company"])

    def tr(pair):
        if not pair:
            return ""
        return pair.split("|")[int(english)].format(brand=brand, city=row["city"])

    q = tr(choices(row, persona)[index][picks[index]])
    subject = ""
    if index == 0:
        subject = tr(scene.subject if not role else STRATEGIES[persona][0])
        value = tr(VALUES[role] if role else OFFICE.get(kind, VALUES[0]))
        body = f"{tr(scene.opening)}\n\n{value}\n\n{q}"
    elif index == 1:
        subject = tr(scene.follow if not role else STRATEGIES[persona][3])
        subject = subject[0].upper()+subject[1:]
        idea = tr(PRACTICE[role] if role else scene.example)
        if role and kind == "site":
            idea = tr("Ein Vorschlag für {brand}.|One idea for {brand}.")+" "+idea
        if not english:
            idea = idea[0].lower()+idea[1:]
        if planner(kind, role):
            note = tr("Im Office Lunch Planner können Sie die Teilnahme variieren. Bitte in dieser Bewerbungsdemo nur fiktive Angaben verwenden.|You can vary participation in the Office Lunch Planner. Please use fictional details only in this assessment demo.")
            if not role:
                note = tr("Im Office Lunch Planner können Sie zwei Beispielwochen durchspielen. Bitte nur fiktive Angaben in der Bewerbungsdemo verwenden.|Try two sample weeks in the Office Lunch Planner. Please use fictional details only in this assessment demo.")
            idea += "\n\n"+note+"\n"+PLANNER
        body = (idea+"\n\n"+q).strip()
    elif index == 2:
        subject = tr("Mittagessen bei {brand}|Lunch at {brand}")
        close = tr(scene.close)
        if not english:
            close = close[0].lower()+close[1:]
        body = close+"\n\n"+q
        if not picks[index] and kind in ("shared","room","plant","advertising") and not role:
            body = (q if english else q[0].lower()+q[1:])+"\n\n"+tr(scene.close)
    elif index == 3:
        if role:
            body = tr("Guten Tag,|Hello,")+" "+tr(scene.connect)+" "+q
        elif picks[index]:
            body = tr("Guten Tag,|Hello,")+" "+q
        else:
            body = q
        if not english:
            body = re.sub(r"^Guten Tag, (Mich|Auf|Bei|Die|In) ", lambda m: "Guten Tag, "+m[1].lower()+" ", body)
    elif index == 4:
        body = q
        if kind == "site" and brand not in body:
            body = tr("Eine Frage zu {brand}.|A question about {brand}.")+" "+q
    else:
        body = q
        if role:
            tip = scene.tip
            if kind != "site" and role == 1:
                tip = "Ein gemeinsamer Tisch könnte auch denen offenstehen, die ihr Essen mitbringen.|A shared table could also welcome anyone bringing lunch."
            if kind != "site" and role == 3:
                tip = "Ein Vergleich mit und ohne Zuschuss würde den Arbeitgeberanteil sichtbar machen.|A comparison with and without a subsidy would show the employer’s share."
            body = tr(tip)+" "+q
    if row.get("verified_night_gap") and index in (0, 4):
        body = tr("Wie organisieren Sie bei {brand} das Essen für die Nachtschicht nach Kantinenschluss?|How does {brand} arrange meals for the night shift after the canteen closes?" if index==0 else "Wer koordiniert bei {brand} die Übergabe für das Nachtteam?|Who coordinates the handover for the night team at {brand}?")
        if index == 0:
            body += "\n\n"+tr("Ein möglicher Ansatz wäre eine Übergabe vor Schichtbeginn.|One option could be a handover before the shift.")
    if index < 3:
        if english:
            body = f"Hello,\n\n{body}\n\nKind regards,\nBella&Bona"
        else:
            body = f"Guten Tag,\n\n{body}\n\nFreundliche Grüße\nBella&Bona"
    return subject, body
