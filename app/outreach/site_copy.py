"""Bilingual, evidence-gated office manager prompts. No prose copied from crawled pages."""
from .portfolio import HOLD
from ..campaign import PERSONAS

# Opening, question, practical idea, decision point, connection, working question, follow-up.
# Generic situations, never keyed to employer, domain, name, or rank.
SCENES={
"admin":(
"Mittagspause am Hauptsitz|Lunch at headquarters",
"für den Hauptsitz von {brand} in {city} interessiert mich der Weg von der Essensauswahl bis zur Übergabe.|I’m curious how lunch choices might reach the table at the {brand} headquarters in {city}.",
"Wer würde einen gemeinsamen Mittagstermin koordinieren, wenn die Verwaltung keine Bestellliste führen soll?|Who would organise a team lunch if the admin team had no order list to maintain?",
"für {brand} könnte jede Person bis zum Vortag ihr Gericht wählen. Die Verwaltung müsste dann nur einen Abholort festlegen.|At {brand}, everyone could choose a dish by the previous day. The admin team would only need to agree on a collection point.",
"wäre eine kurze Skizze der Aufgabenverteilung für Ihren Hauptsitz hilfreich?|Would a short outline of responsibilities at headquarters be useful?",
"Mich interessiert die Organisation von Teamessen am Hauptsitz von {brand}. Darf ich mich mit Ihnen vernetzen?|I’m interested in organising team lunches at the {brand} headquarters. May we connect?",
"Was wäre bei {brand} leichter zu regeln, eine feste Übergabezeit oder ein flexibles Abholfenster?|Which would be easier for {brand}, a fixed handover time or a flexible collection window?",
"Für {brand} könnte ein einziger Abholpunkt reichen. Soll ich den Ablauf aus Sicht der Verwaltung skizzieren?|One collection point may be enough for {brand}. Could I outline the process from the admin team’s perspective?"),
"software":(
"Ein Projekttag in {city}|A project day in {city}",
"bei Projektteams entscheidet oft der Kalender darüber, wer mittags zusammenkommt. Mich interessiert, wie das bei {brand} in {city} aussieht.|Project schedules can shape who meets for lunch. I’m interested in how that works at {brand} in {city}.",
"An welchem Tag lässt sich die Zahl der Kolleginnen und Kollegen im Büro am besten abschätzen?|On which day is office attendance easiest to predict?",
"für {brand} würde ich einen einzigen Projekttag herausgreifen. Wer da ist, könnte vorab sein Essen auswählen und mit dem Team Pause machen.|I’d start with a single project day at {brand}. Those attending could preselect a meal and take a break together.",
"würde ein kurzer Vergleich von zwei möglichen Bürotagen bei Ihrer Planung helfen?|Would a short comparison of two office days help your planning?",
"Wie organisieren Projektteams bei {brand} ihre Pausen? Ich würde mich dazu gerne mit Ihnen vernetzen.|How do project teams at {brand} organise their breaks? I’d like to connect about that.",
"Was wäre für {brand} ein guter Bestellzeitpunkt, wenn ein Termin kurzfristig ins Büro verlegt wird?|What order deadline would suit {brand} if a meeting moved to the office at short notice?",
"Für {brand} würde ich mit einer freiwilligen Abfrage im Projektteam starten. Darf ich Ihnen eine Beispielfrage schicken?|I’d start with a voluntary poll of one project team at {brand}. May I share a sample question?"),
"outdoor":(
"Mittags zurück im Büro?|Back at the office for lunch?",
"bei {brand} in {city} würde ich für die Mittagspause zuerst auf den Standort schauen. In der Außenwerbung können Bürozeit und Außentermine unterschiedlich verteilt sein.|For lunch at {brand} in {city}, I’d start with the office itself. In outdoor advertising, time on site and in the office can vary.",
"Wie viele Personen können an einem typischen Tag verlässlich im Büro mitessen?|How many people could reliably join an office lunch on a typical day?",
"für {brand} ließe sich ein fester Bürotag mit einem Tag mit Außenterminen vergleichen. Für die Kostenplanung zählen dann die tatsächlich bestellten Portionen.|At {brand}, we could compare an office day with a day of site visits. The cost estimate would use the actual portions ordered.",
"soll ich Ihnen die beiden Tage als kleine Beispielrechnung gegenüberstellen?|Could I show both days in a short illustrative calculation?",
"Mich interessiert, wie {brand} Bürozeiten und gemeinsame Pausen verbindet. Können wir uns dazu vernetzen?|I’m interested in how {brand} fits shared breaks into office hours. Could we connect?",
"Wie kurzfristig steht bei {brand} fest, wer mittags wieder im Haus ist?|How far ahead does {brand} know who will be back by lunchtime?",
"Eine Variante für {brand} wäre ein gemeinsamer Termin an einem festen Wochentag. Wäre eine Kalkulation dafür interessant?|A regular weekday lunch could be one option for {brand}. Would an estimate for that be useful?"),
"staffing":(
"Mittagessen für das interne Team|Lunch for the in-house team",
"für {brand} in {city} würde ich die Planung auf die tatsächlich anwesenden Kolleginnen und Kollegen begrenzen.|For {brand} in {city}, I’d base lunch planning on the colleagues actually in the office.",
"Wie groß ist die interne Runde mittags, wenn Einsätze bei Kunden außer Betracht bleiben?|How large is the lunchtime group if we exclude staff working at client sites?",
"für {brand} könnte das interne Team vor einem gemeinsamen Bürotag die Teilnahme bestätigen. Die Essensauswahl bliebe bei jeder einzelnen Person.|The in-house team at {brand} could confirm attendance ahead of a shared office day. Everyone would choose their own meal.",
"wäre ein Rechenbeispiel nur für die interne Mannschaft sinnvoll?|Would an example for just the internal team help?",
"Ich interessiere mich für die Mittagspause des internen Teams bei {brand}. Darf ich mich mit Ihnen vernetzen?|I’m interested in the in-house team’s lunch break at {brand}. May we connect?",
"Wer kann bei {brand} am besten einschätzen, wie viele Personen mittags regelmäßig vor Ort sind?|Who at {brand} knows how many people are usually on site at lunchtime?",
"Für {brand} würde ich zuerst einen Tag mit wenigen Kundeneinsätzen prüfen. Soll ich den Test kurz beschreiben?|For {brand}, I’d first check a day with fewer client assignments. May I outline that trial?"),
"print":(
"Übergabe am Druckstandort|Handover at the printing site",
"bei {brand} interessiert mich die Mittagspause im Druckbetrieb in {city}. Für die Organisation wäre die Übergabe am Werk entscheidend.|I’m looking at lunch for the printing team at {brand} in {city}. Handover at the plant would be key.",
"Wo könnte das Druckteam Essen abholen, ohne dass jemand in die Produktion fahren muss?|Where could the printing team collect meals without anyone driving into production areas?",
"für {brand} würde ich zuerst eine Pause und einen freigegebenen Übergabepunkt prüfen. Die Druckerei könnte dabei getrennt von anderen Betrieben planen.|For {brand}, I’d first check one break and an approved handover point. The printing operation could plan separately from other businesses.",
"wäre eine kurze Abstimmung zu Pausenzeiten und Werkzugang sinnvoll?|Would a brief discussion of break times and gate access help?",
"Ich würde mich gern zur Essensübergabe am Druckstandort von {brand} austauschen. Dürfen wir uns vernetzen?|I’d like to discuss meal handover at the {brand} printing site. May we connect?",
"Gibt es bei {brand} schon ein Angebot für alle Pausenzeiten im Druckbetrieb?|Does {brand} already have an option covering all break times in printing?",
"Bei {brand} würde ich zuerst die Regeln für den Werkzugang klären. Wäre dafür die Betriebsleitung zuständig?|I’d check site access rules first at {brand}. Would plant management be the right team?"),
"contact":(
"Pausen im Kundenservice|Customer service breaks",
"beim Kundenservice von {brand} in {city} ist für mich vor allem die zeitliche Verteilung der Mittagspause interessant.|I’m interested in the timing of lunch breaks for the customer service team at {brand} in {city}.",
"Wie sind die Pausen organisiert, wenn die Erreichbarkeit über Mittag gesichert sein muss?|How are breaks arranged when someone needs to be available over lunch?",
"für {brand} könnte man zwei Abholfenster am selben Ort prüfen. So ließe sich die Teilnahme pro Zeitfenster getrennt planen.|For {brand}, we could look at two collection windows in one place. Participation could then be planned separately for each window.",
"soll ich Ihnen zeigen, wie sich zwei Pausengruppen in einer Testwoche abbilden ließen?|Could I show how a trial week might work for two break groups?",
"Ich würde mich gern über Mittagspausen im Kundenservice bei {brand} austauschen. Können wir uns vernetzen?|I’d like to discuss customer service lunch breaks at {brand}. Could we connect?",
"Wer plant bei {brand} die Besetzung zur Mittagszeit und kennt die möglichen Pausenfenster?|Who plans lunchtime cover at {brand} and knows the possible break windows?",
"Ich würde bei {brand} die Zeiten vor der Menüauswahl klären. Darf ich dafür ein kurzes Beispiel schicken?|I’d confirm timings at {brand} before discussing menus. May I share a short example?"),
"hiring":(
"Die erste Mittagspause im Werk|The first lunch break at the plant",
"in Ihrer Ausschreibung für die Personalsachbearbeitung bei {brand} ist vom Hauptwerk in {city} die Rede. Mich interessiert ein kleiner Teil des Einstiegs.|Your HR vacancy at {brand} mentions the main plant in {city}. I’m interested in one part of onboarding.",
"Wie erfahren neue Kolleginnen und Kollegen am ersten Tag, wo sie mittags essen können?|How do new colleagues find out where to eat lunch on their first day?",
"für {brand} könnte eine kurze Übersicht die vorhandenen Essensmöglichkeiten, Pausenzeiten und Abholorte zusammenführen. Erst danach würde ich prüfen, ob etwas fehlt.|A short guide for {brand} could list current lunch options, break times and collection points. I’d check for gaps only after that.",
"wäre eine Musterseite für die Einarbeitung am Hauptwerk hilfreich?|Would a sample onboarding page for the plant be useful?",
"Ihre HR-Stelle bei {brand} hat mich auf das Thema Mittagspause beim Einstieg gebracht. Darf ich mich mit Ihnen vernetzen?|Your HR vacancy at {brand} made me think of lunch during onboarding. May we connect?",
"Wer ist bei {brand} die erste Anlaufstelle für Fragen zur Verpflegung am Werk?|Who at {brand} is the first point of contact for meals at the plant?",
"Für den Einstieg bei {brand} könnte eine einfache Übersicht reichen. Soll ich Ihnen ein Beispiel zeigen?|A simple guide might be enough for new starters at {brand}. Could I show you an example?"),
"opening":(
"Mittags im neuen Büro|Lunch in the new office",
"seit der Eröffnung des Büros von {brand} in {city} ist einige Zeit vergangen. Jetzt dürfte sich die tägliche Nutzung besser einschätzen lassen.|Some time has passed since {brand} opened its office in {city}. It may now be easier to assess everyday use.",
"Welche Mittagsroutine hat sich seit der Eröffnung entwickelt?|What lunch routine has developed since the opening?",
"für {brand} würde ich zwei normale Bürotage vergleichen. Wie viele Personen sind vor Ort und wie viele würden gemeinsam bestellen?|For {brand}, I’d compare two ordinary office days. How many people are present and how many might order together?",
"darf ich Ihnen ein kurzes Beispiel für eine freiwillige Sammelbestellung im Büro zeigen?|May I show a brief example of an optional group order at the office?",
"Die Büroeröffnung von {brand} in {city} hat mich auf Ihre Mittagspause neugierig gemacht. Darf ich mich vernetzen?|The {brand} office opening in {city} made me curious about lunch there. May we connect?",
"An welchem Tag treffen sich bei {brand} die meisten Teams im neuen Büro?|When are most teams together in the new {brand} office?",
"Falls das Mittagessen bei {brand} bereits geregelt ist, belasse ich es dabei. Wäre sonst eine Übersicht für einen Probetag interessant?|If lunch at {brand} is already covered, I’ll leave it there. Otherwise, would an outline for a trial day help?"),
"shared":(
"Gemeinsam essen und selbst wählen|Dining together with individual choices",
"bei {brand} beschreiben Sie gemeinsame Mittagessen. Mich interessiert, welche Rolle die persönliche Auswahl dabei spielt.|You mention shared lunches at {brand}. I’m interested in the role of individual choice.",
"Wie stimmen Sie bei einem gemeinsamen Mittagessen unterschiedliche Essenswünsche ab?|How do you accommodate different preferences when colleagues eat together?",
"für {brand} könnte die gemeinsame Pause bleiben, wie sie ist. Die Teilnehmenden würden vorab jeweils ein Gericht wählen und sich dann am Tisch treffen.|At {brand}, the shared break could stay as it is. Each person would choose a dish in advance and meet at the table.",
"wäre eine kleine Auswahl für einen zusätzlichen gemeinsamen Termin interessant?|Would a short menu for an additional shared lunch be of interest?",
"Das gemeinsame Mittagessen bei {brand} finde ich spannend. Dürfen wir uns zur Organisation vernetzen?|I’m interested in how {brand} organises shared lunches. May we connect?",
"Was möchten Sie bei {brand} an der gemeinsamen Mittagspause unbedingt beibehalten?|What would you most want to keep about shared lunch at {brand}?",
"Für {brand} käme nur eine Ergänzung infrage, die zum bestehenden Ablauf passt. Soll ich eine Variante skizzieren?|I’d only suggest an option that fits the current routine at {brand}. May I outline one?"),
"incumbent":(
"Abdeckung durch das Betriebsrestaurant|Staff restaurant coverage",
"für {brand} in {city} ist ein eigenes Verpflegungsangebot dokumentiert. Deshalb würde ich zuerst klären, wen es erreicht.|There is already a documented food service at {brand} in {city}. I’d first check who can use it.",
"Deckt das vorhandene Angebot bereits alle relevanten Zeiten im Haus ab?|Does the existing provision already cover every relevant time slot?",
"für {brand} würde ich nur dann eine Ergänzung prüfen, wenn es Zeiten ohne Versorgung gibt. Ein Vergleich von Öffnungszeiten und Pausen könnte das klären.|I’d only look at a supplement for {brand} if any periods are uncovered. Comparing opening hours with breaks could clarify that.",
"sollte das Haus bereits vollständig versorgt sein, belasse ich es dabei. Gibt es überhaupt einen Anlass für ein ergänzendes Angebot?|If the site is fully covered, I’ll leave it there. Is there any reason to consider a supplementary option?",
"Mich interessiert die Reichweite der bestehenden Verpflegung bei {brand}. Darf ich mich mit Ihnen vernetzen?|I’m interested in the coverage of existing food service at {brand}. May we connect?",
"Für welche Teams bei {brand} sind die Öffnungszeiten besonders wichtig?|Which teams at {brand} are most affected by opening hours?",
"Wenn alle Zeiten bei {brand} abgedeckt sind, ist die Frage für mich geklärt. Ist das bereits der Fall?|If every time slot at {brand} is covered, that answers my question. Is that already the case?")
}

def contextual(row):
    """Only sealed, held projections. Validate each signal-specific copy premise."""
    if not row.get("commercial") or row.get("research_hold") is not True:return None
    f=row["fields"]
    strategy=row["strategy"]
    if strategy=="software" and "Verwaltung/Personal" in f["buyer"].get("role",""):
        strategy="admin" if "Hauptsitz" in f["workforce"]["excerpt"] else strategy
    if strategy not in SCENES:return None
    events=row["current"]
    if strategy=="hiring" and not any(v.get("job_title","").startswith("Personalsachbearbeiter") and "Hauptwerk" in v["excerpt"] for v in events):return None
    if strategy=="opening" and not any(v["value"]=="Office opening" for v in events):return None
    if strategy=="shared" and "Shared lunch routine" not in row["meals"]:return None
    if strategy=="incumbent" and row["canteen"]!="Confirmed canteen":return None
    if strategy=="print" and row["industry"].lower()!="printing":return None
    refs=list(dict.fromkeys(e["id"] for e in row["evidence"] if e["label"] not in ("address","website")))
    if not refs:return None
    return dict(kind="site",scene=strategy,refs=refs,limit="Site research only. Confirm responsibilities, participation and meal coverage.")

def selected(row,persona):
    if persona!=PERSONAS[0] or row.get("mode")!=HOLD or not row.get("commercial"):return None
    return SCENES.get(row["context"].get("scene"))

def options(scene):
    return [[scene[i],v] for i,v in enumerate((
        "Wer könnte die Mittagspause in {city} am besten einschätzen?|Who could best advise on the lunch break in {city}?",
        "Eine Möglichkeit für {brand} wäre ein Tag mit freiwilliger Vorbestellung.|One option for {brand} would be a day with voluntary pre-orders.",
        "wäre ein kurzes Gespräch über den Standort in {city} hilfreich?|Would a short conversation about the site in {city} help?",
        "Darf ich mich zur Mittagspause bei {brand} mit Ihnen vernetzen?|May I connect about lunch at {brand}?",
        "Wie würde {brand} den Bedarf für einen einzelnen Tag prüfen?|How would {brand} check demand for one day?",
        "Ich belasse es für {brand} gern dabei. Wäre ein Beispiel für später hilfreich?|I’m happy to leave it there for {brand}. Would an example for later help?"
    ),2)]

def render(scene,row,index,pick,english,brand):
    def tr(s):
        return s.split("|")[int(english)].format(brand=brand,city=row["city"])
    phrase=tr(options(scene)[index][pick])
    if index>=3:return "",phrase
    if index==0:
        body=tr(scene[1])+"\n\n"+phrase+"\n\n"+tr("Bella&Bona bietet vorbestellbare Mittagessen für Teams am Arbeitsplatz an.|Bella&Bona offers pre-ordered lunches for teams at work.")
    elif index==1:
        body=phrase
        if not english and body.startswith("Eine "):body="eine "+body[5:]
        if "?" not in body:body+="\n\n"+tr("Passt dieser Ansatz zu Ihrem Standort in {city}?|Could this approach work at your site in {city}?")
    else:
        body=tr("zum Abschluss noch eine Frage zu {brand}.|One last question about {brand}.")+"\n\n"+phrase
        if not english:
            body=body.replace(".\n\n"+phrase,".\n\n"+phrase[:1].upper()+phrase[1:])
    title=tr((scene[0],"Ein Beispiel für {brand}|An example for {brand}","Mittagessen bei {brand}|Lunch at {brand}")[index])
    return title,(f"Hello,\n\n{body}\n\nKind regards,\nBella&Bona" if english else
                  f"Guten Tag,\n\n{body}\n\nFreundliche Grüße\nBella&Bona")
