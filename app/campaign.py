from dataclasses import dataclass, field
from secrets import token_hex, token_urlsafe
from time import monotonic
from typing import Literal, get_args
from unicodedata import normalize, category

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .core import Problem

CITIES = ("Nuremberg", "Hamburg", "Munich", "Berlin")
ALIASES = {
    "Nuremberg": ("Nürnberg", "Nuernberg"), "Munich": ("München", "Muenchen"),
    "Cologne": ("Köln", "Koeln"), "Düsseldorf": ("Duesseldorf",),
}
DISPLAY = {name.lower(): canonical for canonical in (*CITIES, *ALIASES, "Leipzig", "Cottbus", "Frankfurt",
                                                      "Dresden", "Stuttgart")
           for name in (canonical, *ALIASES.get(canonical, ()))}
Persona = Literal["Office Manager", "HR / People and Culture", "Workplace Manager",
                  "Finance / CFO", "Managing Director", "Procurement"]
PERSONAS = get_args(Persona)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Selection(Strict):
    city: str = Field(min_length=2, max_length=48)
    persona: Persona

    @field_validator("city", mode="before")
    @classmethod
    def city_name(cls, value: str) -> str:
        if not isinstance(value, str) or len(value) > 160:
            raise ValueError("Invalid city")
        value = normalize("NFC", value.strip())
        if not all(word and word[0].isalpha() and
                   all(c.isalpha() or category(c).startswith("M") for c in word)
                   for word in value.replace("-", " ").split(" ")):
            raise ValueError("Invalid city")
        return DISPLAY.get(value.lower(), value)


class Campaign(Selection):
    revision: str = Field(default_factory=lambda: token_hex(16), pattern="^[a-f0-9]{32}$")
    run: str = Field(default_factory=lambda: token_hex(16))


class Change(Selection):
    revision: str = Field(pattern="^[a-f0-9]{32}$")


@dataclass
class Session:
    workspace: str = field(default_factory=lambda: token_hex(16))
    campaign: Campaign = field(default_factory=lambda: Campaign(city=CITIES[0], persona=PERSONAS[0]))
    csrf: str = field(default_factory=lambda: token_urlsafe(32))
    expires: float = field(default_factory=lambda: monotonic() + 3600)
    seen: set[str] = field(default_factory=set)

    def verify(self, revision: str) -> None:
        if self.campaign.revision != revision or self.expires <= monotonic():
            raise Problem(409, "stale", "Campaign changed or session expired. Reload before continuing.")

    def update(self, selection: Change) -> Campaign:
        self.verify(selection.revision)
        old = self.campaign
        moved = old.city.lower() != selection.city.lower()
        if moved or old.persona != selection.persona:
            self.campaign = Campaign(city=selection.city if moved else old.city, persona=selection.persona,
                                     run=token_hex(16) if moved else old.run)
        return self.campaign
