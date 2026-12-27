"""Frozen separately. Exclude from development and run only after implementation."""
from .cases import Case, site

HOLDOUT = {
    "U": [Case("At our Nuremberg office, 112 employees work on site.", site(112))],
    "V": [Case("Der Standort Nürnberg beschäftigt aktuell 195 Mitarbeitende.", site(195))],
    "W": [Case("Our group employs 2,800 people worldwide. "
               "The Nürnberg office has space for 360 employees.", site(global_count=2800, office_capacity=360))],
    "X": [Case("In Nürnberg arbeiten rund 98 Beschäftigte. Wir suchen eine Office Managerin.",
               site(98, hiring_signals=["Office Manager"], recommended_buyer_role="Office Manager"))],
    "Y": [Case("The company currently employs 86 people in Nürnberg. "
               "We plan to grow to 145 employees next year.", site(86, projected_count=145))],
}
