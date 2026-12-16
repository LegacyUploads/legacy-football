"""Shared setup for the tests: a temp YFF_HOME, the demo league built in-process, and a checker that
compares endpoint output with the JSON shapes in docs/API.md.

Import this module before anything from the app: it sets YFF_HOME (where keys and caches live) to a
fresh temporary folder, so the tests never touch the real ~/.yff.
"""

import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if "yff" not in sys.modules:
    os.environ["YFF_HOME"] = tempfile.mkdtemp(prefix="yff-test-")

import yff  # noqa: E402,F401  (imported after YFF_HOME is set)
import yff_app  # noqa: E402
import yff_demo  # noqa: E402
import yff_rosters  # noqa: E402

LEAGUE = yff_demo.lkey(yff_demo.CUR_SEASON)
_STATE = {}


def demo_on():
    if not _STATE.get("demo"):
        yff_app.set_demo(True)
        _STATE["demo"] = True


def history():
    demo_on()
    return yff_app.get_history(LEAGUE)


def stats():
    demo_on()
    return yff_app.get_stats(LEAGUE)


def api(path, **body):
    demo_on()
    body.setdefault("league", LEAGUE)
    return yff_app.api(path, body)


def ensure_rosters():
    """Every demo roster saved (downloads whatever is missing; quick in demo mode)."""
    demo_on()
    if not _STATE.get("rosters"):
        yff_rosters.JOB.wait(120)
        yff_rosters.JOB.start(history(), LEAGUE, "all", demo=True)
        yff_rosters.JOB.wait(300)
        _STATE["rosters"] = True
    return stats()


def clear_rosters():
    demo_on()
    yff_rosters.JOB.wait(120)
    path = yff_rosters.cache_path()
    if os.path.exists(path):
        os.remove(path)
    yff_rosters.CACHE.reset_memory()
    _STATE["rosters"] = False


# --------------------------------------------------------------------------- contract shapes from docs/API.md

DYNAMIC_KEYS = {"pid", "<pid>", "1", "top_dog", "2026-13"}


def contract_blocks():
    """The JSON examples in docs/API.md, keyed by section number."""
    with open(os.path.join(ROOT, "docs", "API.md"), encoding="utf-8") as f:
        text = f.read()
    out = {}
    for sec in re.split(r"\n## ", text):
        m = re.match(r"(\d+)\.", sec)
        if not m:
            continue
        blocks = re.findall(r"```json\n(.*?)```", sec, re.S)
        if blocks:
            out[int(m.group(1))] = [json.loads(b.replace("{...}", "{}")) for b in blocks]
    return out


# Sections 4 (list), 6 and 7 give their shapes inline in docs/API.md; transcribed here.
MANAGERS_SHAPE = [{"pid": "pid", "name": "", "color": "", "initials": "", "logo": "", "since": 0, "seasons": 0,
                   "record": {"w": 0, "l": 0, "t": 0}, "win_pct": 0.0, "titles": 0, "playoffs": 0, "pf_per_game": 0.0,
                   "luck": 0.0, "best_finish": 0, "last_team": ""}]
ELO_SHAPE = {"series": {"pid": [{"season": 2015, "week": 1, "elo": 1508.3}]},
             "current": [{"pid": "pid", "elo": 1500.0, "rank": 1}],
             "peaks": [{"pid": "pid", "elo": 1500.0, "season": 2015, "week": 1}],
             "upsets": [{"season": 2015, "week": 1, "winner": "pid", "loser": "pid", "elo_gap": 1.0, "text": ""}],
             "belt": {"holder": "pid", "reigns": [{"pid": "pid", "from": {"season": 1, "week": 1}, "to": {"season": 1, "week": 1},
                                                   "defenses": 0}], "longest": {}, "most_defenses": {}}}
ROSTER_STATUS_SHAPE = {"seasons": [{"season": 2025, "weeks_cached": 14, "weeks_total": 16}], "running": False,
                       "done": 120, "total": 2000, "eta_seconds": 0, "last_error": None}
EXPORT_SHAPE = {"json_path": "", "md_path": ""}


def _kind(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    return type(v).__name__


def shape_problems(expected, actual, path="$"):
    """Every key in the contract example must exist in the output, recursively, with a compatible type.
    Nulls are always allowed (the contract says unknown data is null)."""
    probs = []
    if actual is None or expected is None:
        return probs
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return [f"{path}: expected an object, got {_kind(actual)}"]
        if expected and set(expected) <= DYNAMIC_KEYS:
            sample = next(iter(expected.values()))
            for k, v in list(actual.items())[:5]:
                probs += shape_problems(sample, v, f"{path}.{k}")
            return probs
        for k, v in expected.items():
            if k not in actual:
                probs.append(f"{path}: missing key '{k}'")
            else:
                probs += shape_problems(v, actual[k], f"{path}.{k}")
        return probs
    if isinstance(expected, list):
        if not isinstance(actual, list):
            return [f"{path}: expected a list, got {_kind(actual)}"]
        if expected:
            for i, item in enumerate(actual[:5]):
                probs += shape_problems(expected[0], item, f"{path}[{i}]")
        return probs
    ek, ak = _kind(expected), _kind(actual)
    if ek != ak and not (ek == "str" and ak == "number" and False):
        probs.append(f"{path}: expected {ek}, got {ak} ({actual!r})")
    return probs
