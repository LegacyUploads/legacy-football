"""Compatibility: Python 3.8 syntax, the version number, old caches without the new fields, old endpoints."""

import ast
import glob
import io
import json
import os
import unittest
from contextlib import redirect_stdout

import support
import yff
import yff_app
import yff_demo
import yff_stats
import yff_weekly

NEW_SEASON_FIELDS = ("schema", "start_week", "end_week", "current_week", "playoff_spots", "num_teams", "roster_positions")
NEW_GAME_FIELDS = ("status", "gotw", "proj1", "proj2", "wp1", "wp2")


class Compat(unittest.TestCase):
    def test_python38_syntax(self):
        for path in glob.glob(os.path.join(support.ROOT, "*.py")) + glob.glob(os.path.join(support.ROOT, "tests", "*.py")):
            with open(path, encoding="utf-8") as f:
                ast.parse(f.read(), filename=path, feature_version=(3, 8))

    def test_version_matches_changelog(self):
        """__version__ is the newest version in CHANGELOG.md, so a release always updates both."""
        import re
        with open(os.path.join(support.ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
            newest = re.search(r"^## (\d+\.\d+\.\d+)", f.read(), re.M).group(1)
        self.assertEqual(yff.__version__, newest)

    def test_old_cache_is_not_redownloaded(self):
        """A cache written by 1.3.0 (no schema, no projections/probabilities/settings) keeps working: finished
        seasons are not requested again, and the new fields read as unknown."""
        support.demo_on()
        y = yff.Yahoo({})
        lk = support.LEAGUE
        cache = {}
        key = lk
        while key:
            e = yff.fetch_season(y, key)
            if e["finished"]:
                for k in NEW_SEASON_FIELDS:
                    e.pop(k, None)
                for g in e["games"]:
                    for k in NEW_GAME_FIELDS:
                        g.pop(k, None)
                for t in e["teams"].values():
                    t.pop("seed", None)
                    t.pop("clinched", None)
            cache[key] = e
            key = e["prev"]
        saved = yff.HISTORY_CACHE
        yff.HISTORY_CACHE = os.path.join(yff.CONFIG_DIR, "old_cache_test.json")
        with open(yff.HISTORY_CACHE, "w") as f:
            json.dump(cache, f)
        calls = []
        real = yff.Yahoo.get_raw
        yff.Yahoo.get_raw = lambda self_, p: (calls.append(p), real(self_, p))[1]
        try:
            h = yff.league_history(y, lk)
        finally:
            yff.Yahoo.get_raw = real
            yff.HISTORY_CACHE = saved
        self.assertTrue(all(yff_demo.lkey(2026) in c for c in calls), calls)  # only the current season
        old = [s for s in h["seasons"] if s["season"] == "2018"][0]
        self.assertIsNone(old["current_week"])
        self.assertEqual(old["schema"], 1)
        self.assertEqual(old["playoff_spots"], 4)  # read off the bracket
        g = [g for g in h["games"] if g["season"] == 2018][0]
        self.assertIsNone(g["ap_proj"])
        self.assertIsNone(g["a_wp"])
        self.assertIsNone(g["gotw"])
        lg = yff_stats.LeagueStats(h, lk)
        ins = yff_stats.insights(lg, 2018)
        self.assertEqual(sum(t["odds"]["playoff"] for t in ins["teams"]), 4)
        w = yff_weekly.build_weekly(lg, 2018, 9)
        self.assertTrue(w["facts_check"]["ok"])
        self.assertFalse([a for a in w["awards"] if a["data"] == "P"])
        self.assertTrue(yff_stats.trophies(lg)["champions"])

    def test_existing_endpoints(self):
        support.demo_on()
        st = yff_app.api("/api/status", {})
        self.assertTrue(st["demo"])
        self.assertEqual(st["version"], yff.__version__)
        for rep, extra in (("standings", {}), ("scoreboard", {"week": "3"}), ("roster", {"team": "1", "week": "3"}),
                           ("matchups", {"team": "2"}), ("players", {"status": "FA"}), ("transactions", {}),
                           ("draft", {}), ("teams", {}), ("settings", {}), ("weekly-points", {})):
            out = yff_app.api("/api/report", dict({"league": support.LEAGUE, "report": rep}, **extra))
            self.assertTrue(out["rows"], rep)
        out = yff_app.api("/api/report", {"league": support.LEAGUE, "report": "roster", "team": "1", "week": "3"})
        self.assertIn("slot", out["columns"])
        lg = yff_app.api("/api/leagues", {"season": 2026})
        self.assertEqual(lg["rows"][0]["league_key"], support.LEAGUE)

    def test_cli_history(self):
        support.demo_on()
        buf = io.StringIO()
        with redirect_stdout(buf):
            yff.main(["history", "--league", support.LEAGUE])
        self.assertIn("manager_a", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
