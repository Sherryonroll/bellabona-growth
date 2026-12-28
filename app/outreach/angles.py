"""Reviewed German and English components by workplace situation, independent of employer IDs."""
from typing import NamedTuple


class Angle(NamedTuple):
    subject: str
    opening: str
    ask: str
    alternate: str
    follow: str
    example: str
    close: str
    connect: str
    discover: str
    tip: str


ANGLES = {
    "shared": Angle(
        "Weitere gemeinsame Mittagessen|Another team lunch",
        "auf Ihrer Website erwähnen Sie ein gemeinsames Mittagessen an zwei Tagen pro Woche. Mich interessiert, wie das für Ihr Team in {city} aussieht.|Your website mentions a shared lunch two days a week. I was curious how that works for your team in {city}.",
        "Was macht Ihr Team an den übrigen Tagen zum Mittagessen?|How does the team handle lunch on other days?",
        "Wie ist das Mittagessen an den übrigen Bürotagen in {city} organisiert?|How is lunch organised on other office days in {city}?",
        "Ein zusätzlicher Tag zur freien Wahl|One extra day by choice",
        "Für einen weiteren Mittagstermin könnten Sie zunächst im Team nach einem passenden Tag fragen. Die beiden bisherigen Termine könnten bleiben. Wer am zusätzlichen Tag mitessen möchte, könnte selbst bestellen.|For an extra lunch, you could start by asking which day suits the team. The two regular lunches could stay as they are. Anyone joining on the extra day could order individually.",
        "Die beiden gemeinsamen Essen können so bleiben, wie sie sind. Mehr braucht es vielleicht gar nicht.|Your two team lunches could stay as they are. They may already be all you need.",
        "Sie erwähnen zwei gemeinsame Mittagessen pro Woche. Mich interessiert, wie Sie die Tage dafür auswählen.|You mention two shared lunches a week. I’m curious how you choose the days.",
        "Wie wichtig ist es Ihrem Team, auch spontan zum Essen dazukommen zu können?|How much does your team value being able to join lunch spontaneously?",
        "Für einen zusätzlichen Mittagstisch würde ich zuerst nach einem passenden Wochentag fragen. Die bisherigen Termine könnten bleiben.|For an extra lunch, I’d first ask which day suits people. The existing dates could stay in place."),
    "remote": Angle(
        "Mittagessen an gemeinsamen Bürotagen|Lunch on shared office days",
        "in einer Ihrer Stellenanzeigen nennen Sie bis zu vier Tage Homeoffice pro Woche. Mich interessiert, wie Sie in {city} einen gemeinsamen Bürotag planen würden.|One of your job postings mentions up to four days a week working from home. I was curious how you might plan a team day in {city}.",
        "Wie organisieren Sie das Mittagessen, wenn erst kurzfristig feststeht, wer ins Büro kommt?|How do you plan lunch when you only find out at short notice who’ll be in the office?",
        "Wäre es für Sie hilfreich, wenn an Bürotagen jeder sein Essen selbst auswählt?|Would it help if everyone chose their own lunch on office days?",
        "Ein Bürotag ohne Sammelliste|Lunch without a group order",
        "Für einen gemeinsamen Bürotag könnten Sie einfach eine Uhrzeit für die Pause vorschlagen. Wer mitessen möchte, wählt selbst ein Gericht. So müssten Sie vorab keine Essenswünsche fürs ganze Team sammeln.|For a shared office day you could suggest a lunch time. Anyone joining chooses a dish, so you wouldn’t have to collect everyone’s preferences.",
        "Falls Sie fürs Mittagessen an Präsenztagen schon eine gute Lösung haben, belasse ich es gern dabei.|If you already have lunch sorted on office days, I’ll leave it there.",
        "in Ihrer Anzeige erwähnen Sie Homeoffice. Mich interessiert das gemeinsame Mittagessen an Bürotagen.|Your ad mentions remote work. I’m interested in shared lunches on office days.",
        "Wissen Sie schon beim Planen eines Teamtreffens, wer zum Mittagessen bleibt?|Do you already know who will stay for lunch when you plan a team meeting?",
        "Bei wechselnder Anwesenheit würde ich die Einladung zur Pause von der Essensbestellung trennen.|When attendance varies, I’d separate the invitation to lunch from the food order."),
    "advertising": Angle(
        "Mittagspause zwischen Büro und Außentermin|Lunch between office work and visits",
        "bei Ihrer Arbeit in der Außenwerbung rund um {city} könnten Termine vor Ort in die Mittagszeit fallen. Für das Team im Büro wäre dann vielleicht eine eigene Lösung sinnvoll.|In outdoor advertising around {city}, a site visit could run into lunchtime. A separate arrangement might suit the people staying in the office.",
        "Wie planen Sie die Mittagspause, wenn ein Teil des Teams unterwegs ist?|How do you plan lunch if some colleagues are out?",
        "Lohnt sich ein fester Mittagstermin für die Kolleginnen und Kollegen, die im Büro bleiben?|Would a fixed lunch time suit the people staying in the office?",
        "Ein Bürotag mit Außenterminen|Lunch around site visits",
        "An einem Tag mit Außenterminen könnten Sie einen Tisch für alle reservieren, die mittags sicher im Büro sind. Jeder bestellt für sich. Wer unterwegs bleibt, muss sich für das Essen gar nicht erst abmelden.|On a day with site visits, you could set a table for those who know they’ll be in for lunch. Each person orders separately. Anyone staying out wouldn’t need to cancel.",
        "Passt die heutige Lösung für beide Tage, brauchen Sie nichts zu ändern.|If your current arrangement works for both, there’s no need to change it.",
        "bei der Außenwerbung interessiert mich, wie Sie Mittagspausen rund um mögliche Vor-Ort-Termine planen.|I’m curious how you plan lunch around possible site visits in outdoor advertising.",
        "Falls ein Termin draußen länger dauert, wie flexibel lässt sich der gemeinsame Mittagstisch planen?|If a site visit ran late, how flexible could lunch be?",
        "Ein gemeinsames Essen könnte an einem Tag mit interner Besprechung besser passen als an einem Tag voller Außentermine.|Lunch together might work better on a day with an internal meeting than on one full of site visits."),
    "print": Angle(
        "Pausenzeiten im Katalogdruck|Break times in catalogue printing",
        "Sie beschreiben den Druck großer Katalogauflagen in {city}. Bei der Essensplanung würde ich zuerst klären, wann die Teams in der Produktion und im Büro jeweils Pause machen können.|You describe high-volume catalogue printing in {city}. I’d first check when production and office teams can take lunch.",
        "Passt ein gemeinsamer Mittagstermin zu den Abläufen in der Druckerei?|Would one lunch time fit the printing schedule?",
        "Welche Rolle spielt der Produktionsplan bei der Organisation des Mittagessens?|How does the production schedule affect lunch arrangements?",
        "Bestehendes Catering mit einplanen|Working alongside existing catering",
        "Falls es bereits Catering gibt, würde ich dessen Zeiten als Ausgangspunkt nehmen. Nur wenn eine Abteilung ein anderes Pausenfenster braucht, wäre eine zusätzliche Bestellung für diese Gruppe überhaupt ein Thema.|If catering is already in place, I’d start with its schedule. An extra order would only make sense if a department needed a different break time.",
        "Deckt Ihre Verpflegung alle Pausen im Druckbetrieb ab, hat sich meine Frage erledigt.|If the existing service covers all printing breaks, that answers my question.",
        "Mich interessiert, wie sich bei großen Druckauflagen Zeit für eine gemeinsame Pause findet.|I’m curious how teams find time to eat together on large print runs.",
        "Welche Abteilung sollte bei der Planung der Essensausgabe in einer Druckerei als Erste mitreden?|Which department should be involved first in planning lunch collection in a print shop?",
        "Für den Übergabeort würde ich zuerst den Weg von den Druckmaschinen zum Pausenraum prüfen.|I’d check the walk from the presses to the break room before choosing a collection point."),
    "plant": Angle(
        "Mittagessen bei geplanten Schichten|Lunch around shifts",
        "in Ihrem Bericht zum Werk in {city} beschreiben Sie geplante Schichten. Je nach Arbeitszeit könnte ein anderes Mittagessen infrage kommen als für die Kollegen im Büro.|Your report on the {city} plant mentions planned shifts. Depending on working hours, a different lunch arrangement might suit production and office staff.",
        "Für welche Pausenzeiten wäre eine zusätzliche Auswahl überhaupt interessant?|Which breaks, if any, would benefit from a wider choice of meals?",
        "Wäre ein Vergleich der Pausenzeiten von Produktion und Büro sinnvoll?|Would it help to compare break times in production and the office?",
        "Eine Schicht als Beispiel|Lunch for one shift",
        "Für eine einzelne Schicht könnten Sie die Pausen mit den Zeiten eines möglichen Essensangebots abgleichen. Nur wenn eine Ergänzung sinnvoll wäre, müssten wir klären, ob und wo eine Übergabe am Werk erlaubt ist.|For one shift, you could compare breaks with any existing meal service. Only if an extra option made sense would we need to check whether and where the plant permits deliveries.",
        "Sollte die Verpflegung für die geplanten Schichten bereits geklärt sein, belasse ich es gern dabei.|If meals for the planned shifts are already covered, I’ll leave it there.",
        "Ihre Schichtplanung im Werk wirft für mich eine praktische Frage zum Essen am Arbeitsplatz auf.|Your plant’s shift planning raises a practical question about meals at work.",
        "Was zählt bei einer kurzen Werkpause mehr, der Weg zur Ausgabe oder die Wartezeit dort?|For a short break, which matters more, walking to the collection point or waiting there?",
        "Ich würde die Wege für eine einzelne Schicht prüfen, bevor man über eine Lösung fürs ganze Werk spricht.|I’d check the route for a single shift before discussing a plant-wide arrangement."),
    "workshop": Angle(
        "Essen für das Team der Druckerei|Lunch for the print team",
        "in Ihrer Standortübersicht führen Sie eine Druckerei in {city} auf. Wenn das Team dort gemeinsam Pause macht, könnte die Auswahl der Gerichte schon vor der Pause erledigt sein.|Your directory lists a print shop in {city}. If the team takes a break together, everyone could choose a meal before the break starts.",
        "Wer plant die Mittagspause für das Team der Druckerei?|Who plans the break for the print team?",
        "Wäre die Betriebsleitung die richtige Anlaufstelle für eine Frage zur Essensausgabe?|Would site management be the right contact for a question about meal collection?",
        "Eine Übergabe vor der Mittagspause|A handover before the break",
        "Für die Druckerei könnte man den Ablauf rückwärts planen. Zuerst steht die gewünschte Pausenzeit fest. Dann lässt sich klären, wann jemand die Gerichte entgegennehmen könnte und ob eine Lieferung dazu passt.|For the print shop, you could work back from the break time to check when someone could receive meals and whether delivery would fit.",
        "Falls die Druckerei schon gut versorgt ist, hat sich meine Frage erledigt.|If the print shop already has lunch covered, feel free to leave it there.",
        "Ihre Standortübersicht hat mich auf die Druckerei aufmerksam gemacht. Mich interessiert die Pausenplanung dort.|I noticed the print shop on your locations page and wondered about lunch planning there.",
        "Wie viel Vorlauf wäre zwischen der Übergabe des Essens und der Pause in der Druckerei sinnvoll?|How much time should there be between handover and the print shop’s lunch break?",
        "Schon die Frage, wer das Essen annehmen kann, könnte bei der Planung für die Druckerei weiterhelfen.|Knowing who can receive meals could help with planning for the print shop."),
    "room": Angle(
        "Zusammen essen, einzeln bestellen|Eating together, ordering separately",
        "in Ihren Karriere-FAQs beschreiben Sie einen Ort, an dem man zusammen zu Mittag essen kann. Für das Team in {city} könnte ein gemeinsamer Mittagstisch auch an einzelnen Bürotagen passen.|Your careers FAQ describes a place where people can have lunch together. A shared lunch on occasional office days might work for the team in {city}.",
        "Wie organisieren Sie das Mittagessen, wenn sich mehrere Teams im Büro treffen?|How do you organise lunch when several teams meet at the office?",
        "Wäre ein gemeinsamer Mittagstermin mit freier Gerichtswahl interessant?|Would a shared lunch time with individual menu choices be useful?",
        "Ein Tisch für unterschiedliche Essenswünsche|One table, different tastes",
        "Stellen Sie sich eine Besprechung vor, die kurz vor der Mittagspause endet. Das Team könnte im Anschluss zusammen essen, auch wenn jeder etwas anderes bestellt hat. Eine gemeinsame Menüentscheidung wäre dafür nicht nötig.|Imagine a meeting finishing just before lunch. Everyone could eat together even with separate orders. There would be no need to agree on a single menu.",
        "Ist Ihr Team für die gemeinsame Pause bereits gut versorgt, ist keine Rückmeldung nötig.|If lunch is already sorted for your team, there’s no need to reply.",
        "In Ihren FAQs geht es auch ums gemeinsame Mittagessen. Mich interessiert, wie Sie das an einzelnen Bürotagen organisieren.|Your FAQ mentions shared lunches. I’m curious how you arrange that on office days.",
        "Hilft bei hybrider Arbeit ein fester Mittagstermin, damit sich die Kollegen im Büro treffen?|When people split their time between home and the office, does a regular lunch help them meet up?",
        "Ein offener Mittagstermin könnte auch für diejenigen passen, die ihr Essen lieber selbst mitbringen.|An open lunch invitation could also suit colleagues who prefer bringing their own food."),
    "admin": Angle(
        "Wer koordiniert das Mittagessen?|Who coordinates lunch?",
        "auf Ihrer Teamseite sind Verwaltung und Personal in einer Leitungsfunktion zusammengefasst. Beim Thema Mittagessen treffen beide Aufgaben aufeinander, etwa wenn es um die Bestellung und einen möglichen Zuschuss geht.|Your team page lists a combined administration and HR lead. Ordering and a possible subsidy are two lunch questions that could bring these functions together.",
        "Wer wäre für einen ersten Vorschlag für das Büro in {city} zuständig?|Who would consider an initial proposal for the {city} office?",
        "Wäre ein Beispiel für die Aufgabenteilung zwischen Verwaltung und Personal hilfreich?|Would an example of how administration and HR could share the work be useful?",
        "Bestellung und Zuschuss getrennt planen|Planning orders and subsidies separately",
        "Die Verwaltung könnte zunächst den Bestellweg prüfen. Ob sich der Arbeitgeber finanziell beteiligt, lässt sich separat klären. Für ein erstes Beispiel reicht ein Bürotag mit Einzelbestellungen.|The administration team could look at how ordering works first. An employer contribution is a separate decision. One office day with individual orders would be enough for an example.",
        "Falls die Zuständigkeiten fürs Mittagessen längst geklärt sind und alles gut läuft, lasse ich das Thema ruhen.|If lunch responsibilities are already clear and things work well, I’ll leave it there.",
        "Auf Ihrer Teamseite stehen Verwaltung und Personal zusammen. Genau diese Schnittstelle interessiert mich beim Mittagessen.|Your team page brings administration and HR together. I’m curious how they approach lunch.",
        "Würden Sie zuerst den Bestellaufwand oder die Höhe eines möglichen Zuschusses prüfen?|Would you first look at ordering effort or the size of a possible subsidy?",
        "Ein kurzer Ablaufplan könnte zeigen, welche Entscheidungen beim Team bleiben und welche die Verwaltung übernimmt.|A short outline could show which decisions sit with the team and which with administration."),
    "staffing": Angle(
        "Mittagessen für das Team vor Ort|Lunch for the team on site",
        "Sie bieten Personalvermittlung und Arbeitnehmerüberlassung an. Für die Planung eines Mittagessens in {city} würde ich deshalb nur die Menschen einbeziehen, die zur Pause tatsächlich in Ihrem Büro sind.|You offer recruitment and temporary staffing. For lunch in {city}, I’d count only those actually in your office at lunchtime.",
        "Wie würden Sie an Tagen mit Kundenterminen abschätzen, wer im Büro mitisst?|How would you estimate lunch numbers if some people were on client assignments?",
        "Für welche Bürotage könnten Sie die Teilnahme am ehesten einschätzen?|For which office days would participation be easiest to estimate?",
        "Mit der Bürobesetzung rechnen|Planning around who’s in the office",
        "Ein Beispiel wäre ein Tag mit internen Gesprächen und parallelen Kundenterminen. Für den Mittagstisch würde eine kurze Abfrage im Büro reichen. Beschäftigte an anderen Einsatzorten blieben bei dieser Rechnung außen vor.|Imagine internal meetings and client appointments on the same day. A quick check in the office would give an estimate without counting people working elsewhere.",
        "Wenn Sie für die Kolleginnen und Kollegen im Büro bereits gut planen können, lassen wir es gern dabei.|If you already have a good arrangement for the office team, let’s leave it there.",
        "Bei der Personalvermittlung interessiert mich, wie das interne Team seine Mittagspause plant.|I’m curious how an in-house recruitment team plans lunch.",
        "Gibt es Tage, an denen auch Kolleginnen und Kollegen aus möglichen Außeneinsätzen im Büro zusammenkommen?|Are there days when people who might be on assignment also come into the office?",
        "Für eine erste Schätzung würde ich die Teilnahme im Büro an zwei verschiedenen Tagen vergleichen.|I’d compare office participation on two different days for a first estimate."),
    "events": Angle(
        "Mittagspause zwischen den Messeterminen|Lunch between trade fairs",
        "Ihre Fachmesse für Medizintechnik hat mich auf das Organisationsteam in {city} aufmerksam gemacht. Mich interessiert die Mittagspause im Büro zwischen den Veranstaltungen.|Your medical technology fair made me curious about the organising team in {city}. I’m interested in office lunches between events.",
        "Wie plant Ihr Team an solchen Bürotagen das Mittagessen?|How does your team arrange lunch on those office days?",
        "Käme ein gemeinsamer Mittagstisch außerhalb der Messetage für Sie infrage?|Would a team lunch outside event days be of interest?",
        "Mittagessen in der Vorbereitungswoche|Lunch during preparations",
        "Angenommen, in der Woche vor einer Messe bleibt zwischen zwei Besprechungen wenig Zeit. Das Organisationsteam könnte vorab Gerichte auswählen und gemeinsam Pause machen. Dafür käme es auf die Zahl der anwesenden Teammitglieder an.|If time were tight between meetings before a fair, the organising team could choose dishes in advance and eat together. The number of team members present would matter.",
        "Wenn die Verpflegung für Ihr Organisationsteam auch außerhalb der Messezeiten geregelt ist, hat sich meine Frage erledigt.|If your organising team is also covered outside event periods, that answers my question.",
        "Die Medizintechnikmesse hat mich auf das Team hinter der Veranstaltung neugierig gemacht.|The medical technology fair made me curious about the people organising it.",
        "Wann findet Ihr Organisationsteam eher Zeit für eine gemeinsame Pause, vor einer Messe oder in der Nachbereitung?|When does the organising team have more time for lunch together, before a fair or during follow-up?",
        "Für eine erste Planung würde ich eine gewöhnliche Bürowoche wählen und den Veranstaltungsbetrieb ausklammern.|I’d use an ordinary office week as a starting point and leave event operations out."),
    "site": Angle(
        "Ein Mittagstisch bei {brand}|Lunch at {brand}",
        "für das Büro von {brand} in {city} würde ich gern klären, ob gemeinsames Essen überhaupt ein Thema ist.|I’d like to check whether a shared lunch is of interest for the {brand} office in {city}.",
        "Wie organisieren Sie die Pause an einem typischen Bürotag?|How do you organise lunch on a typical office day?",
        "An welchem Wochentag wäre ein gemeinsames Essen denkbar?|Which weekday might suit a shared lunch?",
        "Ein Bürotag als Beispiel|One office day as an example",
        "Für {brand} könnten wir zunächst ein gemeinsames Essen an einem einzelnen Bürotag planen. Wer teilnehmen möchte, könnte selbst ein Gericht auswählen.|For {brand}, we could start with an optional lunch on one office day. Anyone interested could choose a dish.",
        "Wenn die Verpflegung bei {brand} schon passt, lasse ich es gern dabei.|If lunch at {brand} already works, I’ll leave it there.",
        "Mich interessiert die Mittagspause bei {brand}.|I’m curious about lunch at {brand}.",
        "Was ist Ihrem Team bei {brand} beim gemeinsamen Essen besonders wichtig?|What matters to your team at {brand} when eating together?",
        "Für {brand} wäre ein einzelner Bürotag ein möglicher Anfang.|One office day might be a starting point for {brand}."),
}
