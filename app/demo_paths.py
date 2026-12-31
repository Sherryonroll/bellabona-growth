"""On the prepared laptop resolve only named, paired resources. No path overrides."""
from .core import ROOT

_ENABLED = False
_SAVED = False


ATTENDED = False


def enable(*, saved=False, attended=False):
    global _ENABLED, _SAVED, ATTENDED
    checkout = ROOT.parent
    if tuple(checkout.parts[-3:]) != ("private", "S9", "Development") or checkout.resolve() != checkout:
        raise RuntimeError("Run from the dedicated Sprint 9 worktree.")
    _ENABLED, _SAVED, ATTENDED = True, saved, attended


def resource(name):
    if not _ENABLED:
        return ROOT.parent / "private" / name
    outer = ROOT.parents[2]
    if ATTENDED and name in {"bb_s3","bb_s6","retell"}:
        directory = outer / name
    elif _SAVED:
        if name not in {"bb_s3", "bb_s6", "bb_s7", "retell"}:
            raise ValueError("Not a saved voice resource.")
        directory = outer / name
    elif name == "bb_s82_stage":
        directory = outer / "S82-Development" / "private" / name
    elif name in {"bb_s5_stage", "bb_s7_stage", "bb_s8_stage", "fix2"}:
        directory = outer / name
    else:
        raise ValueError("This database is outside the demo.")
    if not directory.is_dir() or directory.resolve() != directory:
        raise RuntimeError("Missing or redirected private demo directory.")
    return directory

