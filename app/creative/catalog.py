"""No copy or media supplied by a browser selects a path, markup or network target."""
import csv
import hashlib
import json
import re
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from ..core import Problem, ROOT

BUYERS = {
    "Finance Manager": ("Finance / CFO", "Finanzteam"),
    "HR Manager": ("HR / People and Culture", "Personalteam"),
    "Office Manager": ("Office Manager", "Office Management"),
    "Facilities Manager": ("Workplace Manager", "Facility Management"),
    "Managing Director": ("Managing Director", "Geschäftsführung"),
}
TREATMENTS = (("The budget lever", "Static"), ("Accidental lunch coordinator", "Carousel"),
              ("The sandwich resigns", "Video"))
PLACEMENTS = {"Video": "Meta Reels", "Static": "LinkedIn feed", "Carousel": "LinkedIn feed"}
CTA = ("Lunchbudget berechnen", "Büro-Lunch planen", "Teamlunch planen", "Portionen planen", "Bedarf prüfen")
CITIES = {"Nürnberg": "nue", "Hamburg": "ham", "Berlin": "ber", "München": "muc",
          "Köln": "cgn", "Leipzig": "lej", "Dresden": "drs", "Stuttgart": "str", "Frankfurt": "fra"}
RENDER = Path(__file__).parent / "render"
STORIES = {
    "The sandwich resigns":"resignation", "The team chat summons":"chat",
    "Accidental lunch coordinator":"orders", "The Tuesday office":"desks",
    "Different tastes":"tastes", "The budget lever":"budget", "Return trip of a bowl":"return",
    "The lunch expedition":"expedition", "After the canteen closes":"shift", "A seat on day one":"seat"
}
CTA += ("Gemeinsame Pause planen",)
TRANSLATE = dict(zip(CTA,("Calculate lunch budget","Plan office lunch","Plan team lunch",
                         "Plan portions","Check demand","Plan a shared break")))
LANGS = ("de-DE","en-GB")
ART = ROOT.parent / "private/creative/full-assets"
PINNED = {
    "lunch-A.png":"cbe2e7a34aeb899bdf227a9e3819e339ac1cf4eb5611c400e92fa7b25d7b1a4c",
    "lunch-B.png":"d3335c31a841f3a6299185c17a8c5daf5da011229fd438435af6d1fea9529ac5",
    "BarlowCondensed_700Bold.ttf":"53550669f93c07de6221e051905462f862066459eb50148268b5628104a58a30",
    "barlow-OFL.txt":"186d750eb496a4c17a76385f82be6aea2ac1cf2de074a811d63786cf374ea73f"
}
ASSETS = [RENDER / f for f in ("ink.js","posters.js","actors.js","film.js","stories.js",
    "layout.js","campaign.js","engine.cjs","job.cjs")] + [
    ROOT / "static/assets/manrope.woff2", ROOT / "static/assets/Manrope-OFL.txt",
    ROOT.parent / "planner/plan.mjs", *(ART/f for f in PINNED)]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    try:
        if any(f.resolve() != f or not f.stat().st_size for f in ASSETS):
            raise OSError()
        hashes = {f.name: digest(f.read_bytes()) for f in ASSETS}
        if not PINNED.items() <= hashes.items():
            raise OSError()
        return hashes
    except OSError:
        raise Problem(409, "assets", "Missing or changed artwork, font or planner asset.") from None


class Brief(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Z]{3}-[0-9]{2}-[SCV]$")
    city: str
    persona: str
    angle: str
    hook: str = Field(min_length=1, max_length=240)
    format: str
    placement: str
    cta: str
    language: str = "de-DE"
    story: str = "auto"
    variation: int = Field(default=0,ge=0,le=2,strict=True)
    food_only: bool = False
    people: int = Field(default=120,ge=1,le=9999,strict=True)
    rate: int = Field(default=40,ge=1,le=90,strict=True)
    cents: int = Field(default=300,ge=0,le=790,strict=True)
    hook_en: str = ""
    seconds: int = 0


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: UUID
    items: list[Brief] = Field(default_factory=list,max_length=3)
    selection: list[str] = Field(default_factory=list,max_length=30)
    campaign: bool = False
    language: str = "de-DE"
    city: str = "Nürnberg"
    food_only: bool = False


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = [Brief(id=r["brief_id"], city=r["city"], persona=r["persona"], angle=r["angle"],
                      hook=r["hook_de"], hook_en=r.get("hook_en",""), seconds=int(r.get("seconds") or 0),
                      format=r["format"], placement=r["primary_placement"], cta=r["cta_de"])
                for r in csv.DictReader(stream)]
    if (len(rows)!=30 or len({b.id for b in rows})!=30 or len({b.angle for b in rows})!=10 or
            len({(b.angle,b.format) for b in rows})!=30):
        raise ValueError("Expected 30 unique local briefs across ten angles.")
    for b in rows:
        if (b.persona not in BUYERS or b.city not in CITIES or b.placement != PLACEMENTS[b.format]
                or b.cta not in CTA or b.id[-1]!=b.format[0]):
            raise ValueError("Invalid source data")
    selected = [b for pair in TREATMENTS for b in rows if (b.angle, b.format) == pair]
    return selected + [b for b in rows if b not in selected]


def example(b):
    # Mirror the planner's daily half-up rounding. The renderer independently
    # verifies all five values against planner/plan.mjs before drawing.
    def meals(rate):
        return (b.people*rate+50)//100
    day=meals(b.rate)*b.cents
    high=meals(b.rate+10)*b.cents*4
    return dict(meals=meals(b.rate),day=day,four=day*4,high=high,delta=high-day*4)


def original(ref,language,city):
    hook = ref.hook if language=="de-DE" else ref.hook_en
    return hook.replace("Nürnberg",city).replace("Nuremberg",city)


def localized(ref,language,city,inputs=None):
    b=inputs or ref
    en=language=="en-GB"
    if ref.id=="NUE-03-S":
        return "Who made me the lunch coordinator?" if en else "Wer hat mich zum Bestellservice gemacht?"
    if ref.id=="NUE-06-S":
        n=example(b)["meals"]
        if en:
            return f"{n} {'meal' if n==1 else 'meals'}. How much will you contribute?"
        return f"{n} Essen. Wie viel gebt ihr dazu?"
    if ref.id=="NUE-06-V":
        def amount(cents):
            whole,rest=divmod(cents,100)
            value=f"{whole:,}"+(f".{rest:02}" if rest else "")
            return "€"+value if en else value.translate(str.maketrans(",.",".,"))+" €"
        unit,total=amount(b.cents),amount(example(b)["four"])
        return (f"How does {unit} turn into {total}?" if en else
                f"Wie werden aus {unit} plötzlich {total}?")
    return original(ref,language,city)


def editor_brief(ref):
    return ref.model_copy(update={"hook":localized(ref,"de-DE",ref.city),
                                  "hook_en":localized(ref,"en-GB",ref.city)})


CUES = [
        ("spreadsheet|tabelle|liste|bestell|coordinator|order list","orders"),
        ("chat|ping|nachricht","chat"),("kündig|quit|resign|pausenbrot","resignation"),
        ("budget|zuschuss|beitrag|cost|kostet|subsid","budget"),
        ("desk map|tuesday|dienstag|anwesend","desks"),("shift|schicht|kantine|canteen","shift"),
        ("meerweg|mehrweg|return|reuse","return"),("hike|hiking|wander|expedition","expedition"),
        ("first day|ersten tag|chair|seat|stuhl","seat"),("spicy|scharf|taste|geschmack","tastes")]


def suggest(text):
    for pattern,story in CUES:
        if re.search(pattern,text,re.I):
            return story
    return "table"


def check_copy(b, preset):
    h=b.hook
    if (not h.strip() or re.search(r'[<>{}\[\]\\@=]|https?:|www\.|[\x00-\x1f\u200b-\u200f\u202a-\u202e]',h,re.I)
            or not re.fullmatch(r"[a-zA-ZÀ-žẞ0-9 ,:;?!.’'«»“”„…€%&()–—+/-]+",h)):
        raise Problem(422,"copy","Opening hook · Use plain text without markup, links or formulas.")
    if any(c.casefold() in h.casefold() and city!=b.city for city in CITIES
           for c in ([city,"Nuernberg","Nuremberg"] if city=="Nürnberg" else [city])):
        raise Problem(422,"copy","Opening hook · Remove the previous city or change City.")
    if re.search(
            r"perfekt|liefer|kostenlos|garant|sparen|spart|günstig|gratis|besten|kunde|steuer|immer|"
            r"täglich|verfügbar|bewert|empfehl|preis|zufrieden|nachhalt|klimaneutral|regional|rabatt|bereits|"
            r"testimon|rated|stars?\b|sterne|review|best[ -]|cheaper|discount|deliver|guarantee|available|"
            r"save[sd]?\b|saving|customer|client|endorse|recommend|trusted|used by|in use|nutzen|vertrau|"
            r"we love|wir lieben|unser[e]? firma|unsere mitarbeiter|our (company|employees)|result|"
            r"highly|greatest|incredible|amazing|excellent|love[sd]? bella|swear by|beliebt|begeistert|"
            r"weltklasse|spitze|versprech|zufrieden|schwör|liebt? bella|grateful|approved|loved by|"
            r"always|free (?:delivery|meals?|lunch)|every day|serves|serving|hundreds|thousands|"
            r"nummer eins|erhältlich|marktführer|überall|jeden tag|führend|hervorragend|bei uns|"
            r"our team loves|says?\b|said\b|we (?:use|order|choose)|[a-z] loves\b|double[ds]|sales|"
            r"guaranteed|number one|[a-z] (?:uses|chose|orders from)|best experience|highly rated|"
            r"affiliated|our staff|unser team|mein arbeitgeber|setzt auf|setzt ein|berichtet|sagt\b|"
            r"wir (?:bestellen|verwenden|sind fans)|\b[a-z0-9-]+\.[a-z]{2,}\b|"
            r"works at|employees at|partner|[„“”«»]|[—–]\s*[A-Z]|inc\.|gmbh|[a-z]://",h,re.I) or (not preset and re.search(r"\d|[%€]|bella\s*(?:&|and|und)?\s*bona",h,re.I)):
        raise Problem(422,"copy","Opening hook · Hold for claim review. Remove proof, affiliation, pricing or supply claims.")
    limit = {"Static":115,"Carousel":112,"Video":100}[b.format]
    if len(h)>limit or max(map(len,h.split()))>40:
        raise Problem(422,"copy",f"Opening hook · Shorten for {b.format} (up to {limit} characters). Break long words.")


def resolve(originals,batch):
    index={x.id:x for x in originals}
    if sum(map(bool,(batch.campaign,batch.selection,batch.items)))!=1 or batch.language not in LANGS:
        raise Problem(422,"batch","Choose one input mode and one batch language.")
    items=batch.items
    if not items:
        ids = sorted(index) if batch.campaign else batch.selection
        if any(i not in index for i in ids):
            raise Problem(422,"batch","Unknown source brief.")
        items=[index[i].model_copy(update=dict(language=batch.language,city=batch.city,
               hook=localized(index[i],batch.language,batch.city),food_only=batch.food_only)) for i in ids]
    if len({(x.id,x.format) for x in items})!=len(items) or len({(x.city,x.language) for x in items})!=1:
        raise Problem(422,"batch","Select distinct outputs for one language and city.")
    return items


def prepare(originals, batch):
    index={x.id:x for x in originals}
    assets=sources()
    result=[]
    for b in resolve(originals,batch):
        ref=index.get(b.id)
        target=next((x for x in originals if (x.angle,x.format)==(b.angle,b.format)),None)
        if not ref or not target or b.angle!=ref.angle or b.placement not in (
                ["Meta Reels"] if b.format=="Video" else ["LinkedIn feed","Meta feed"]):
            raise Problem(422,"unsupported","Check the angle, format and compatible placement.")
        if b.city not in CITIES or b.persona not in BUYERS or b.cta not in CTA or b.language not in LANGS:
            raise Problem(422,"brief","Check city, audience, ad language and planning CTA.")
        preset=b.hook==localized(ref,b.language,b.city,b)
        imported=b.hook==original(ref,b.language,b.city)
        check_copy(b,preset)
        story=b.story if b.story!="auto" else STORIES.get(b.angle,"table") if preset or imported else suggest(b.hook)
        if story not in (*STORIES.values(),"table"):
            raise Problem(422,"story","Choose a supported story.")
        numerical=re.search(r"\d|zehn|ten percentage",b.hook,re.I)
        if numerical and (story!="budget" or (ref.id not in {"NUE-06-S","NUE-06-C","NUE-06-V"}
                and (b.people,b.rate,b.cents)!=(120,40,300))):
            raise Problem(422,"copy","Opening hook · Keep the budget story or replace the numerical example.")
        mapped,audience=BUYERS[b.persona]
        en=b.language=="en-GB"
        video=next((x for x in originals if x.angle==b.angle and x.format=="Video"),None)
        duration=(16 if story=="resignation" else (video.seconds or 12) if video else 12) if b.format=="Video" else 0
        if duration and not 8<=duration<=20:
            raise Problem(422,"duration","Check source duration.")
        photos=(story=="resignation" and b.format=="Video" and not b.variation or story in ("tastes","table"))
        people=story=="resignation" and b.format=="Video" and not b.food_only and not b.variation
        data={**b.model_dump(exclude={"hook_en"}), "seconds":duration, "story":story,
              "story_choice":b.story,"example":example(b) if story=="budget" else None, "original_persona":ref.persona,"mapped_persona":mapped,
              "source_brief":ref.model_dump(),"source_revision":digest(ref.model_dump_json().encode()),
              "audience":b.persona if en else audience,"cta_key":b.cta,
              "cta":TRANSLATE[b.cta] if en else b.cta,"asset_hashes":assets,
              "asset_sources":["Original local Canvas illustrations and motion", "Manrope and Barlow Condensed, OFL 1.1",
                               "Office Lunch Planner calculation contract"]+
                               (["Private supplied AI stills · lunch-A.png and lunch-B.png"] if photos else []),
              "disclosure":("AI-generated fictional diners and illustrative meals. No real affiliation." if people else
                            "AI-generated illustrative food crops only." if photos else "Original illustration."),
              "scope":"Private assessment concept · fictional",
              "variant":not preset or b.city!=ref.city or b.persona!=ref.persona or b.format!=ref.format or
                        b.variation!=0 or b.food_only or b.cta!=ref.cta or b.language!="de-DE" or
                        b.story!="auto" or b.placement!=ref.placement or (b.people,b.rate,b.cents)!=(120,40,300)}
        data["copy_version"]="s8-polish-1"
        rev=digest(json.dumps(data,sort_keys=True).encode())[:12]
        code=CITIES[b.city]
        unit=code.upper()+target.id[3:]
        channel="meta" if b.placement.startswith("Meta") else "linkedin"
        data.update(revision=rev,creative_id=unit,destination="https://bellabona-lunch-planner.pages.dev/"
                    f"?utm_source={channel}&utm_medium=paid_social&utm_campaign={code}_s8_{rev}"
                    f"&utm_content={unit}_{rev}")
        result.append(data)
    if len({b["creative_id"] for b in result})!=len(result):
        raise Problem(422,"batch","The same angle and format appears twice.")
    return result
