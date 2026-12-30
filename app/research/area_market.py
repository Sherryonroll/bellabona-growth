"""Versioned research presets. No inference of delivery availability."""
import re
from .discovery import cities

# © GeoBasis-DE / BKG, VG250 municipal boundaries, dl-de/by-2-0.
# https://sgx.geodatenzentrum.de/wfs_vg250, layer vg250:vg250_gem.
# Adaptation: maximum vertex distance (km, rounded up) from research origin
# E 650550 N 5479750 in EPSG:25832. A 250 m buffer covers map generalisation.
# Partially overlapping municipalities stay out until finer evidence is available.
MARKETS={
    "Nuremberg":("Nürnberg",r"904\d\d",{
        "Fürth":(14.23,r"907\d\d"),"Erlangen":(24.10,r"910[5-9]\d"),
        "Schwabach":(18.13,"91126"),"Stein":(12.97,"90547"),"Zirndorf":(15.21,"90513"),
        "Oberasbach":(11.19,"90522"),"Feucht":(17.46,"90537"),
        "Schwaig bei Nürnberg":(11.59,"90571"),"Röthenbach an der Pegnitz":(17.37,"90552"),
        "Lauf an der Pegnitz":(20.32,"91207"),"Heroldsberg":(14.96,"90562"),
        "Cadolzburg":(21.66,"90556"),"Eckental":(22.5,"90542"),
        "Schwarzenbruck":(21.41,"90592")}),
    "Leipzig":("Leipzig",r"04[123]\d\d",{})
}
ALIASES={"Schwaig b. Nürnberg":"Schwaig bei Nürnberg","Schwaig b.Nürnberg":"Schwaig bei Nürnberg",
         "Röthenbach a.d.Pegnitz":"Röthenbach an der Pegnitz","Lauf a.d.Pegnitz":"Lauf an der Pegnitz"}
def assessment(phase):
    return "Leipzig" if phase=="E" else "Nuremberg"


def market(city,radius):
    return {k:v for k,v in MARKETS.get(city,(city,None,{}))[2].items() if v[0]+.25<=radius}


def core(city):
    return MARKETS.get(city,(city,))[0]


def places(cfg):
    names={q:core(cfg.city) for q in cities(cfg.city)}
    names.update({k:k for k in cfg.municipalities})
    names.update({k:v for k,v in ALIASES.items() if v in cfg.municipalities})
    return names


def place(text,cfg):
    for k,v in sorted(places(cfg).items(),key=lambda i:-len(i[0])):
        if re.search(r"(?<![\w-])"+re.escape(k)+r"(?![\w-])",text,re.I):
            return v
    return ""


def allowed(city,postal,cfg):
    if city==core(cfg.city):
        pat=MARKETS.get(cfg.city,(cfg.city,r"\d{5}"))[1]
    elif city in cfg.municipalities and city in market(cfg.city,cfg.radius):
        pat=market(cfg.city,cfg.radius)[city][1]
    else:
        return False
    return bool(re.fullmatch(pat,postal))


def scope(cfg):
    return (core(cfg.city)+" · "+str(cfg.radius)+" km · "+", ".join(cfg.municipalities)
            if cfg.municipalities else core(cfg.city)+" · city limits")
