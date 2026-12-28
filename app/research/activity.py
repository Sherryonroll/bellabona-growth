"""Versioned first-party business activity rules, separate from sector mentions."""
import re
from .discovery import norm

TAXONOMY={
 "Software & IT":r"(?:entwick\w+|develop\w*|vertreiben|build)\s+(?:\w+\s+){0,3}software\w*|IT[- ](?:service provider|Dienstleister|Beratung)|(?:provide|offer) IT services",
 "Medical technology":r"(?:manufacture|produce|develop)\w* medical devices|(?:Hersteller|Anbieter) von Medizin(?:produkten|technik)",
 "Homecare":r"Homecare-Unternehmen|home care provider",
 "Engineering":r"engineering (?:consultancy|services provider)|Ingenieurbüro für|Ingenieurdienstleister",
 "Manufacturing":r"(?:Hersteller von|produzieren|fertigen) (?:Industrie)?(?:Maschinen|Anlagen|Bauteile)|manufacture industrial",
 "Finance & insurance":r"Erstversicherer|Versicherungsunternehmen|Finanzdienstleister|insurance provider",
 "Workplace design":r"(?:planen|gestalten) (?:und realisieren )?(?:moderne |Ihre )?(?:Bürowelten|Arbeitswelten|Büroflächen)|office furniture manufacturer",
 "Professional services":r"Personalvermittlung|Personaldienstleister|placement of (?:IT |engineering )?specialists|conveys specialised .{0,30}freelancers|Unternehmensberatung für",
 "Pharmaceuticals":r"pharmazeutischer Hersteller|pharmaceutical manufacturer|entwickeln Arzneimittel",
 "Media":r"Medienhaus|publishing company|verlegen (?:Bücher|Zeitschriften)",
}


def classify(line,profile,row):
    if re.search(r"(?i)unsere kunden|our clients|unser kunde|zum beispiel|former|früher|für unseren kunden|nicht |kein |if we|supplier|our customer|auf der suche|job description|erstmals geplant",line):
        return
    if re.search(r"/(?:blog|referenz|projekte|portfolio|datenschutz|privacy|kunden)/",row["url"],re.I):
        return
    identity=profile.get("legal") or profile["id"].split(".")[0]
    own=norm(identity) in norm(line) or norm(profile["id"].split(".")[0]) in norm(line)
    first=bool(re.search(r"\b(?:wir|we)\s+(?:sind|bieten|entwickeln|vertreiben|fertigen|planen|gestalten|produzieren|are|provide|offer|manufacture|develop|build|produce)\b",line,re.I))
    if not first and not (own and re.search(r"\b(?:ist|is|sind|are|entwickelt|produziert|bietet|entwickeln|entwickelte|develops)\b",line,re.I)):
        return
    for category,pattern in TAXONOMY.items():
        m=re.search(pattern,line,re.I)
        if m:
            yield category,m[0]
