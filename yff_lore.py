"""
yff_lore.py - the optional league lore file: defaults, the owner's edits from the app, and checks.

The file is ~/.yff/league_lore.json (demo mode: ~/.yff/demo_league_lore.json). It holds what Yahoo doesn't
know: the Plate's name and rules, prize money, bios, manual Hall of Fame plaques. The app may only change
sacko_name, trophy_name, plate (since, text, overrides), money (seasons) and managers (per manager: nickname,
favorite_team, bits, dont_mention); every other key in the file is kept exactly as it was. Standard library only.
"""

import json
import os
import re

import yff

DEFAULT_PLATE_NAME = "The Plate"
EDITABLE = ("sacko_name", "trophy_name", "plate", "money", "managers", "co_champions")
MAX_NAME, MAX_TEXT, MAX_AMOUNT, MAX_PAYOUTS = 60, 300, 100000, 12
MAX_NICK, MAX_TEAM, MAX_BITS, MAX_BIT, MAX_DONT, MAX_DONT_LEN = 30, 30, 8, 140, 8, 60
MANAGER_FIELDS = ("display_name", "nickname", "favorite_team", "bits", "dont_mention")
_YEAR = re.compile(r"^\d{4}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

# NFL teams: (abbreviation, city, nickname, other abbreviations Yahoo or people use)
NFL_TEAMS = [("ARI", "Arizona", "Cardinals", ()), ("ATL", "Atlanta", "Falcons", ()), ("BAL", "Baltimore", "Ravens", ()),
             ("BUF", "Buffalo", "Bills", ()), ("CAR", "Carolina", "Panthers", ()), ("CHI", "Chicago", "Bears", ()),
             ("CIN", "Cincinnati", "Bengals", ()), ("CLE", "Cleveland", "Browns", ()), ("DAL", "Dallas", "Cowboys", ()),
             ("DEN", "Denver", "Broncos", ()), ("DET", "Detroit", "Lions", ()), ("GB", "Green Bay", "Packers", ("GNB",)),
             ("HOU", "Houston", "Texans", ()), ("IND", "Indianapolis", "Colts", ()), ("JAX", "Jacksonville", "Jaguars", ("JAC",)),
             ("KC", "Kansas City", "Chiefs", ("KAN",)), ("LV", "Las Vegas", "Raiders", ("LVR", "OAK")),
             ("LAC", "Los Angeles", "Chargers", ("SD",)), ("LAR", "Los Angeles", "Rams", ("LA", "STL")),
             ("MIA", "Miami", "Dolphins", ()), ("MIN", "Minnesota", "Vikings", ()), ("NE", "New England", "Patriots", ("NWE",)),
             ("NO", "New Orleans", "Saints", ("NOR",)), ("NYG", "New York", "Giants", ()), ("NYJ", "New York", "Jets", ()),
             ("PHI", "Philadelphia", "Eagles", ()), ("PIT", "Pittsburgh", "Steelers", ()), ("SF", "San Francisco", "49ers", ("SFO",)),
             ("SEA", "Seattle", "Seahawks", ()), ("TB", "Tampa Bay", "Buccaneers", ("TAM",)), ("TEN", "Tennessee", "Titans", ()),
             ("WAS", "Washington", "Commanders", ("WSH",))]


def nfl_team(text):
    """(abbreviation, display name, {abbreviations}) for an NFL team name, nickname or abbreviation; None if unknown."""
    t = re.sub(r"\s+", " ", str(text or "")).strip().lower()
    if not t:
        return None
    for abbr, city, nick, other in NFL_TEAMS:
        names = {abbr.lower(), nick.lower(), f"{city} {nick}".lower()} | {o.lower() for o in other}
        if city not in ("New York", "Los Angeles"):
            names.add(city.lower())
        if t in names:
            return abbr, nick, {abbr} | set(other)
    return None


def clean_text(v):
    """Owner-written text: control characters out, spaces trimmed."""
    return _CONTROL.sub(" ", str(v)).strip()


def read(path, strict=False):
    """The lore dict from a file (empty when missing). A broken file reads as empty and is reported; with
    strict=True it is an error instead (so a save never overwrites a file it couldn't read)."""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("the file must hold a JSON object")
    except (OSError, ValueError) as e:
        if strict:
            yff.die(f"{path} couldn't be read ({e}); fix or remove it before saving from the app")
        print(f"Couldn't read {path}: {e}")
        return {}
    return data


def write(path, data):
    """Atomic write: a temp file next to it, then swapped in."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def effective(lore, seasons, teams_by_season, plate_text):
    """The lore with every default filled in, for the app's form."""
    out = json.loads(json.dumps(lore or {}))
    out["sacko_name"] = out.get("sacko_name") or DEFAULT_PLATE_NAME
    out["co_champions"] = dict(out.get("co_champions") or {})
    out["trophy_name"] = out.get("trophy_name") or ""
    pl = dict(out.get("plate") or {})
    pl["since"] = pl.get("since") if pl.get("since") is not None else (min(seasons) if seasons else None)
    pl["text"] = pl.get("text") or plate_text
    pl["overrides"] = dict(pl.get("overrides") or {})
    out["plate"] = pl
    out["money"] = {"seasons": dict(((out.get("money") or {}).get("seasons")) or {})}
    out["seasons"] = sorted(seasons)
    out["teams_by_season"] = {str(k): v for k, v in sorted(teams_by_season.items())}
    return out


def _amount(v, where):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        yff.die(f"{where} must be a number")
    if not 0 <= v <= MAX_AMOUNT:
        yff.die(f"{where} must be between 0 and {MAX_AMOUNT:,}")
    if abs(round(v, 2) - v) > 1e-9:
        yff.die(f"{where} can have at most 2 decimals")
    return round(float(v), 2) if not float(v).is_integer() else int(v)


def _text(v, where, limit):
    if v is None:
        return None
    if not isinstance(v, str):
        yff.die(f"{where} must be text")
    v = v.strip()
    if len(v) > limit:
        yff.die(f"{where} can be at most {limit} characters")
    return v


def _lines(v, where, most, limit):
    if v is None:
        return None
    if not isinstance(v, list) or any(not isinstance(x, str) for x in v):
        yff.die(f"{where} must be a list of short text lines")
    out = [clean_text(x) for x in v]
    out = [x for x in out if x]
    if len(out) > most:
        yff.die(f"{where} can have at most {most} lines")
    for x in out:
        if len(x) > limit:
            yff.die(f"{where}: each line can be at most {limit} characters")
    return out


def _manager(v, where):
    if v is None:
        return None
    if not isinstance(v, dict):
        yff.die(f"{where} must be an object with display_name, nickname, favorite_team, bits and/or dont_mention")
    bad = [k for k in v if k not in MANAGER_FIELDS]
    if bad:
        yff.die(f"{where} can only have {', '.join(MANAGER_FIELDS)} (not {', '.join(sorted(bad))})")
    out = {}
    if "display_name" in v:
        out["display_name"] = _text(clean_text(v["display_name"]) if isinstance(v["display_name"], str) else v["display_name"],
                                    f"{where}.display_name", MAX_NICK)
    if "nickname" in v:
        n = _text(clean_text(v["nickname"]) if isinstance(v["nickname"], str) else v["nickname"], f"{where}.nickname", MAX_NICK)
        out["nickname"] = n
    if "favorite_team" in v:
        t = _text(clean_text(v["favorite_team"]) if isinstance(v["favorite_team"], str) else v["favorite_team"],
                  f"{where}.favorite_team", MAX_TEAM)
        if t and not nfl_team(t):
            yff.die(f"{where}.favorite_team: {t!r} isn't an NFL team (use a name like Dolphins or an abbreviation like MIA)")
        out["favorite_team"] = t
    if "bits" in v:
        out["bits"] = _lines(v["bits"], f"{where}.bits", MAX_BITS, MAX_BIT)
    if "dont_mention" in v:
        out["dont_mention"] = _lines(v["dont_mention"], f"{where}.dont_mention", MAX_DONT, MAX_DONT_LEN)
    return out


def _year_key(k, where):
    if not isinstance(k, str) or not _YEAR.match(k):
        yff.die(f"{where}: season keys must be 4-digit years like \"2026\" (got {k!r})")
    return k


def validate(patch, seasons, pids, league=None):  # noqa: C901 (one check per editable key)
    """Check a /api/lore/save patch strictly; returns a cleaned copy or raises YffError (plain English).
    `league` (yff_stats.LeagueStats) is needed to check co_champions: finished seasons, who played, the champion."""
    if not isinstance(patch, dict) or not patch:
        yff.die("nothing to save: send {\"patch\": {...}}")
    bad = [k for k in patch if k not in EDITABLE]
    if bad:
        yff.die(f"can't change {', '.join(sorted(bad))} here; only {', '.join(EDITABLE)} can be edited")
    out = {}
    for k in ("sacko_name", "trophy_name"):
        if k in patch:
            out[k] = _text(patch[k], k, MAX_NAME)
    if "plate" in patch:
        pl = patch["plate"]
        if pl is None:
            out["plate"] = None
        else:
            if not isinstance(pl, dict):
                yff.die("plate must be an object with since, text and/or overrides")
            bad = [k for k in pl if k not in ("since", "text", "overrides")]
            if bad:
                yff.die(f"plate can only have since, text and overrides (not {', '.join(sorted(bad))})")
            cp = {}
            if "since" in pl:
                v = pl["since"]
                if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v not in seasons):
                    yff.die(f"plate.since must be one of the league's seasons ({min(seasons)}-{max(seasons)}) or null"
                            if seasons else "plate.since must be a season or null")
                cp["since"] = v
            if "text" in pl:
                cp["text"] = _text(pl["text"], "plate.text", MAX_TEXT)
            if "overrides" in pl:
                ov = pl["overrides"]
                if ov is not None and not isinstance(ov, dict):
                    yff.die("plate.overrides must be an object like {\"2019\": \"<manager id>\"}")
                cov = {}
                for k, v in (ov or {}).items():
                    _year_key(k, "plate.overrides")
                    if v is not None and v not in pids:
                        yff.die(f"plate.overrides[{k}]: unknown manager {v!r}")
                    cov[k] = v
                cp["overrides"] = cov if ov is not None else None
            out["plate"] = cp
    if "money" in patch:
        m = patch["money"]
        if m is None:
            out["money"] = None
        else:
            if not isinstance(m, dict) or [k for k in m if k != "seasons"]:
                yff.die("money must be an object like {\"seasons\": {\"2026\": {\"buy_in\": 100, \"payouts\": [700, 400, 100]}}}")
            ss = m.get("seasons")
            if not isinstance(ss, dict):
                yff.die("money.seasons must be an object keyed by season")
            cs = {}
            for k, v in ss.items():
                _year_key(k, "money.seasons")
                if v is None:
                    cs[k] = None
                    continue
                if not isinstance(v, dict) or [x for x in v if x not in ("buy_in", "payouts")]:
                    yff.die(f"money.seasons[{k}] can only have buy_in and payouts")
                e = {}
                if "buy_in" in v:
                    e["buy_in"] = _amount(v["buy_in"], f"money.seasons[{k}].buy_in")
                if "payouts" in v:
                    p = v["payouts"]
                    if not isinstance(p, list):
                        yff.die(f"money.seasons[{k}].payouts must be a list of amounts, 1st place first")
                    if len(p) > MAX_PAYOUTS:
                        yff.die(f"money.seasons[{k}].payouts can have at most {MAX_PAYOUTS} places")
                    e["payouts"] = [_amount(x, f"money.seasons[{k}].payouts[{i}]") for i, x in enumerate(p)]
                cs[k] = e
            out["money"] = {"seasons": cs}
    if "co_champions" in patch:
        cc = patch["co_champions"]
        if not isinstance(cc, dict):
            yff.die("co_champions must be an object like {\"2019\": \"<manager id>\"}")
        out["co_champions"] = {}
        for k, v in cc.items():
            _year_key(k, "co_champions")
            if v is None:
                out["co_champions"][k] = None
                continue
            if league is None or int(k) not in league.years:
                yff.die(f"co_champions[{k}]: {k} isn't one of the league's seasons")
            sv = league.season(int(k))
            if not sv.finished:
                yff.die(f"co_champions[{k}]: the {k} season isn't finished, so its title isn't decided yet")
            if v not in pids or v not in sv.pids:
                yff.die(f"co_champions[{k}]: {v!r} didn't have a team in {k}")
            champ = next((p for p, r in sv.yahoo_rank.items() if r == 1), None)
            if v == champ:
                yff.die(f"co_champions[{k}]: that manager is already the {k} champion; pick the other champion")
            out["co_champions"][k] = v
    if "managers" in patch:
        ms = patch["managers"]
        if not isinstance(ms, dict):
            yff.die("managers must be an object keyed by manager id")
        cm = {}
        for pid, v in ms.items():
            if pid not in pids:
                yff.die(f"managers: unknown manager {pid!r}")
            cm[pid] = _manager(v, f"managers[{pid}]")
        out["managers"] = cm
    return out


def merge(lore, clean):
    """Apply a validated patch. Only the editable keys change; null removes a value (back to the default);
    overrides and money seasons are merged per season (null removes that season)."""
    out = json.loads(json.dumps(lore or {}))
    for k in ("sacko_name", "trophy_name"):
        if k in clean:
            if clean[k] in (None, ""):
                out.pop(k, None)
            else:
                out[k] = clean[k]
    if "plate" in clean:
        if clean["plate"] is None:
            out.pop("plate", None)
        else:
            pl = dict(out.get("plate") or {})
            for k in ("since", "text"):
                if k in clean["plate"]:
                    if clean["plate"][k] in (None, ""):
                        pl.pop(k, None)
                    else:
                        pl[k] = clean["plate"][k]
            if "overrides" in clean["plate"]:
                if clean["plate"]["overrides"] is None:
                    pl.pop("overrides", None)
                else:
                    ov = dict(pl.get("overrides") or {})
                    for k, v in clean["plate"]["overrides"].items():
                        if v is None:
                            ov.pop(k, None)
                        else:
                            ov[k] = v
                    pl["overrides"] = ov
            out["plate"] = pl
    if "money" in clean:
        if clean["money"] is None:
            out.pop("money", None)
        else:
            m = dict(out.get("money") or {})
            ss = dict(m.get("seasons") or {})
            for k, v in clean["money"]["seasons"].items():
                if v is None:
                    ss.pop(k, None)
                else:
                    e = dict(ss.get(k) or {})
                    e.update(v)
                    ss[k] = e
            m["seasons"] = ss
            out["money"] = m
    if "co_champions" in clean:
        cc = dict(out.get("co_champions") or {})
        for k, v in clean["co_champions"].items():
            if v is None:
                cc.pop(k, None)
            else:
                cc[k] = v
        if cc:
            out["co_champions"] = cc
        else:
            out.pop("co_champions", None)
    if "managers" in clean:
        ms = dict(out.get("managers") or {})
        for pid, v in clean["managers"].items():
            if v is None:  # clear the editable fields; anything else stored for that manager stays
                e = {k: x for k, x in dict(ms.get(pid) or {}).items() if k not in MANAGER_FIELDS}
            else:
                e = dict(ms.get(pid) or {})
                for k, x in v.items():
                    if x in (None, "", []):
                        e.pop(k, None)
                    else:
                        e[k] = x
            if e:
                ms[pid] = e
            else:
                ms.pop(pid, None)
        out["managers"] = ms
    return out
