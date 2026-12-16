"""The demo league must be realistic and internally consistent, because every feature is tested on it."""

import time
import unittest

import support  # noqa: F401  (sets YFF_HOME first)
import yff
import yff_demo as D


class DemoLeague(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = time.time()
        cls.h = support.history()
        cls.load_seconds = time.time() - t

    def test_story(self):
        seasons = [int(s["season"]) for s in self.h["seasons"]]
        self.assertEqual(seasons, list(range(2015, 2027)))
        for s in self.h["seasons"]:
            yr = int(s["season"])
            self.assertEqual(len([f for f in self.h["finishes"] if int(f["season"]) == yr]), 12)
            self.assertEqual(s["finished"], yr < 2026)
        ppl = {p["id"]: p for p in self.h["people"]}
        self.assertEqual(ppl["DEMO2"]["name"], "Mike")  # "Mikey" until 2018
        self.assertEqual(sorted({int(t["season"]) for t in ppl["DEMO10"]["teams"]}), list(range(2015, 2019)))
        self.assertEqual(min(int(t["season"]) for t in ppl["DEMO11"]["teams"]), 2019)
        cur = [s for s in self.h["seasons"] if s["season"] == "2026"][0]
        self.assertEqual(cur["current_week"], 14)
        self.assertTrue(any(g["week"] == 14 and g["status"] == "midevent" for g in self.h["upcoming"]))
        self.assertFalse(any(g["season"] == 2026 and g["week"] >= 14 for g in self.h["games"]))

    def test_identity_colors(self):
        import yff as Y
        ppl = {p["id"]: p for p in self.h["people"]}
        for s in self.h["seasons"]:
            pids = [f["pid"] for f in self.h["finishes"] if f["season"] == s["season"]]
            colors = [ppl[p]["color"] for p in pids]
            self.assertEqual(len(set(colors)), len(colors), s["season"])  # 12 teams: every slot, no repeats
            self.assertEqual(set(colors), set(Y.IDENTITY_COLORS))
        self.assertEqual(ppl["DEMO11"]["color"], ppl["DEMO10"]["color"])  # the replacement inherits the slot
        # earlier people keep their colors as seasons are added
        cache = Y.load_history_cache()
        raw = [v for k, v in cache.items() if not k.startswith("_")]
        early = Y.assemble_history([r for r in raw if int(r["season"]) <= 2017])
        full = Y.assemble_history(raw)
        fc = {p["id"]: p["color"] for p in full["people"]}
        for p in early["people"]:
            self.assertEqual(p["color"], fc[p["id"]])
        # fallback when more people than slots share a season: the least-overlapping slot is shared
        many = [(f"p{i}", [2020]) for i in range(13)]
        slots = Y.assign_colors(many)
        self.assertEqual(len(set(slots.values())), 12)

    def test_fast(self):
        self.assertLess(self.load_seconds, 5.0)

    def test_settings_eras(self):
        y = yff.Yahoo({})
        for yr, spots, end in ((2018, 4, 16), (2023, 6, 17)):
            st = y.get(f"league/{D.lkey(yr)}/settings")["league"]
            self.assertEqual(int(st["settings"]["num_playoff_teams"]), spots)
            self.assertEqual(int(st["end_week"]), end)
            pos = {p["position"]: int(p["count"]) for p in yff.pluck(st["settings"]["roster_positions"], "roster_position")}
            self.assertIn("W/R/T", pos)
            self.assertIn("BN", pos)
            self.assertIn("IR", pos)
        s = {x["season"]: x for x in self.h["seasons"]}
        self.assertEqual((s["2018"]["playoff_spots"], s["2023"]["playoff_spots"]), (4, 6))

    def test_score_is_sum_of_starters(self):
        y = yff.Yahoo({})
        for yr in (2016, 2024, 2026):
            ss = D.season_obj(yr)
            for (tk, w), lineup in ss.week_roster.items():
                starters = sum(ss.player_points(k, w) for slot, k in lineup if slot not in ("BN", "IR"))
                self.assertAlmostEqual(round(starters, 2), ss.score[(tk, w)], places=2)
            # and through the Yahoo-shaped answers the app reads
            t = ss.teams[0]
            fc = y.get(f"team/{t['key']}/roster;week=3/players/stats;type=week;week=3")
            import yff_rosters
            players = yff_rosters.parse_roster(fc)
            total = round(sum(p["pts"] for p in players if p["slot"] not in ("BN", "IR")), 2)
            game = [g for g in ss.games if g["week"] == 3 and t["key"] in (g["a"], g["b"])][0]
            self.assertAlmostEqual(total, game["ap"] if game["a"] == t["key"] else game["bp"], places=2)
            self.assertTrue(all(p["elig"] for p in players))

    def test_projections_wp_gotw(self):
        for yr in (2015, 2026):
            gs = [g for g in self.h["games"] + self.h["upcoming"] if g["season"] == yr]
            for g in gs:
                self.assertIsNotNone(g["ap_proj"])
                self.assertAlmostEqual(g["a_wp"] + g["b_wp"], 1.0, places=2)
            for w in {g["week"] for g in gs}:
                self.assertEqual(sum(1 for g in gs if g["week"] == w and g["gotw"]), 1, (yr, w))

    def test_draft_and_transactions_match_rosters(self):
        y = yff.Yahoo({})
        ss = D.season_obj(2022)
        picks = yff.entities(yff.dig(y.get(f"league/{ss.key}/draftresults"), "league", "draft_results"), "draft_result")
        self.assertEqual(len(picks), 15 * len(ss.teams))
        for t in ss.teams:  # moves start in week 2, so week 1 rosters are exactly the draft
            mine = {p["player_key"] for p in picks if p["team_key"] == t["key"]}
            self.assertEqual(mine, {k for _, k in ss.week_roster[(t["key"], 1)]})
        for tx in ss.tx:
            if tx["type"] == "add/drop":
                on = {k for _, k in ss.week_roster[(tx["team"], tx["week"])]}
                self.assertIn(tx["add"], on)
                self.assertNotIn(tx["drop"], on)
            else:
                self.assertIn(tx["pa"], {k for _, k in ss.week_roster[(tx["b"], tx["week"])]})
                self.assertIn(tx["pb"], {k for _, k in ss.week_roster[(tx["a"], tx["week"])]})
        fc = y.get(f"league/{ss.key}/transactions")
        self.assertEqual(len(yff.entities(yff.dig(fc, "league", "transactions"), "transaction")), len(ss.tx))

    def test_playoff_brackets(self):
        for yr, spots in ((2017, 4), (2024, 6)):
            ss = D.season_obj(yr)
            first = [g for g in ss.games if g["week"] == 15 and g["playoffs"] and not g["consolation"]]
            self.assertEqual(len(first), 2)  # 4 teams: 1v4, 2v3; 6 teams: 3v6, 4v5 (1 and 2 rest)
            teams_in = {k for g in ss.games if g["playoffs"] and not g["consolation"] for k in (g["a"], g["b"])}
            self.assertEqual(len(teams_in), spots)
            self.assertEqual(sorted(ss.rank.values()), list(range(1, 13)))


if __name__ == "__main__":
    unittest.main()
