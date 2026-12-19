"""The lore file from the app: defaults, strict validation, merges that keep other keys, demo/real separation,
demo cache versions, and the purse (money only ever for the current season)."""

import json
import os
import unittest

import support
import yff
import yff_app
import yff_demo
import yff_lore
import yff_rosters
import yff_stats as S
import yff_weekly as W

MONEY_KEYS = {"money", "won", "net", "paid", "purse", "leaders", "cashes"}


def keys_deep(o, out=None):
    out = set() if out is None else out
    if isinstance(o, dict):
        for k, v in o.items():
            out.add(k)
            keys_deep(v, out)
    elif isinstance(o, list):
        for v in o:
            keys_deep(v, out)
    return out


class LoreEndpoints(unittest.TestCase):
    def setUp(self):
        support.demo_on()
        self.path = yff_app.lore_path()
        yff_app.load_lore()
        with open(self.path) as f:
            self.saved = f.read()

    def tearDown(self):
        with open(self.path, "w") as f:
            f.write(self.saved)
        yff_app._LORE.update(path=None, mtime=None)

    def test_effective_lore(self):
        lo = support.api("/api/lore")
        self.assertEqual(lo["sacko_name"], "The Plate")
        self.assertEqual(lo["trophy_name"], "")
        self.assertEqual(lo["plate"]["since"], 2019)
        self.assertIn("I suck at Fantasy Football", lo["plate"]["text"])
        self.assertEqual(lo["plate"]["overrides"], {})
        self.assertEqual(lo["money"]["seasons"], {"2026": {"buy_in": 100, "payouts": [700, 400, 100]}})
        self.assertEqual(lo["seasons"], list(range(2015, 2027)))
        self.assertEqual(lo["teams_by_season"]["2026"], 12)
        self.assertEqual(lo["current_season"], 2026)

    def test_rejects_bad_input(self):
        bad = [{"managers": []}, {"managers": {"nobody": {}}}, {"bios": {}}, {"plate": {"since": 2010}}, {"plate": {"since": "2019"}}, {"plate": {"color": 1}},
               {"plate": {"overrides": {"19": "DEMO1"}}}, {"plate": {"overrides": {"2019": "nobody"}}},
               {"money": {"seasons": {"2026": {"buy_in": -5}}}}, {"money": {"seasons": {"2026": {"buy_in": 100.555}}}},
               {"money": {"seasons": {"2026": {"buy_in": 200000}}}}, {"money": {"seasons": {"2026": {"payouts": [1] * 13}}}},
               {"money": {"seasons": {"2026": {"payouts": ["700"]}}}}, {"money": {"seasons": {"2026": {"buy_in": True}}}},
               {"money": {"seasons": {"26": {"buy_in": 5}}}}, {"money": {"seasons": {"2026": {"pot": 5}}}},
               {"money": {"totals": {}}}, {"sacko_name": "x" * 61}, {"plate": {"text": "y" * 301}}, {}]
        for patch in bad:
            with self.assertRaises(yff.YffError, msg=patch) as cm:
                support.api("/api/lore/save", patch=patch)
            self.assertTrue(str(cm.exception))
        with open(self.path) as f:
            self.assertEqual(f.read(), self.saved)  # nothing written

    def test_merge_keeps_other_keys_and_writes_atomically(self):
        data = json.loads(self.saved)
        data["managers"] = {"DEMO1": {"favorite_team": "MIA", "dont_mention": ["the 2019 trade"]}}
        data["commissioner_notes"] = {"2026-13": "Dues are due."}
        yff_lore.write(self.path, data)
        out = support.api("/api/lore/save", patch={"trophy_name": "The Ring", "money": {"seasons": {"2026": {"payouts": [650, 400, 150]}}},
                                                   "plate": {"overrides": {"2020": "DEMO3"}}})
        self.assertEqual(out["trophy_name"], "The Ring")
        with open(self.path) as f:
            disk = json.load(f)
        self.assertEqual(disk["managers"], data["managers"])
        self.assertEqual(disk["commissioner_notes"], data["commissioner_notes"])
        self.assertEqual(disk["money"]["seasons"]["2026"], {"buy_in": 100, "payouts": [650, 400, 150]})
        self.assertEqual(disk["plate"], {"since": 2019, "overrides": {"2020": "DEMO3"}})
        self.assertFalse(os.path.exists(self.path + ".tmp"))
        self.assertEqual(support.stats().plate_losers()[2020], "DEMO3")  # cached analytics were refreshed
        self.assertEqual(support.api("/api/insights", season=2026)["purse"]["payouts"], [650, 400, 150])
        support.api("/api/lore/save", patch={"money": {"seasons": {"2026": None}}})
        self.assertIsNone(support.api("/api/insights", season=2026)["purse"])

    def test_broken_file_is_never_overwritten(self):
        with open(self.path, "w") as f:
            f.write("{not json")
        with self.assertRaises(yff.YffError):
            support.api("/api/lore/save", patch={"trophy_name": "x"})
        with open(self.path) as f:
            self.assertEqual(f.read(), "{not json")

    def test_demo_and_real_lore_stay_separate(self):
        real = os.path.join(yff.CONFIG_DIR, "league_lore.json")
        self.assertNotEqual(self.path, real)
        self.assertTrue(self.path.endswith("demo_league_lore.json"))
        with open(real, "w") as f:
            json.dump({"sacko_name": "REAL ONLY", "keep": 1}, f)
        try:
            support.api("/api/lore/save", patch={"sacko_name": "Demo Plate"})
            with open(real) as f:
                self.assertEqual(json.load(f), {"sacko_name": "REAL ONLY", "keep": 1})
            self.assertEqual(support.api("/api/lore")["sacko_name"], "Demo Plate")
            yff_app.set_demo(False)
            try:
                self.assertEqual(yff_app.load_lore()["sacko_name"], "REAL ONLY")
            finally:
                yff_app.set_demo(True)
            self.assertEqual(yff_app.load_lore()["sacko_name"], "Demo Plate")
        finally:
            os.remove(real)


class ManagerLore(unittest.TestCase):
    """Per-manager details: nickname, favorite NFL team, running jokes (bits), never-mention list."""
    PIDS = {"DEMO1", "DEMO7"}

    def test_validation(self):
        ok = yff_lore.validate({"managers": {"DEMO1": {"nickname": " The\x07 Commish ", "favorite_team": "MIA",
                                                       "bits": ["Still talks about 2015", "  "], "dont_mention": ["kicker"]}}},
                               [2026], self.PIDS)
        m = ok["managers"]["DEMO1"]
        self.assertEqual(m["nickname"], "The  Commish")          # control characters out
        self.assertEqual(m["bits"], ["Still talks about 2015"])   # blank lines dropped
        for name in ("Dolphins", "Miami Dolphins", "miami", "mia", "Washington Commanders", "WSH", "49ers"):
            self.assertIsNotNone(yff_lore.nfl_team(name), name)
        bad = [{"DEMO99": {"nickname": "x"}},
               {"DEMO1": {"nickname": "x" * 31}},
               {"DEMO1": {"favorite_team": "Ottawa Rough Riders"}},
               {"DEMO1": {"bits": ["a"] * 9}},
               {"DEMO1": {"bits": ["a" * 141]}},
               {"DEMO1": {"dont_mention": ["a"] * 9}},
               {"DEMO1": {"dont_mention": ["a" * 61]}},
               {"DEMO1": {"bits": "not a list"}},
               {"DEMO1": {"shoe_size": 11}}]
        for b in bad:
            with self.assertRaises(yff.YffError, msg=b):
                yff_lore.validate({"managers": b}, [2026], self.PIDS)

    def test_merge_per_manager_keeps_the_rest(self):
        lore = {"managers": {"DEMO1": {"display_name": "Danny", "nickname": "Old", "bits": ["a"]},
                             "DEMO7": {"nickname": "Big Tony"}}, "other": 1}
        clean = yff_lore.validate({"managers": {"DEMO1": {"nickname": "New", "favorite_team": "Bills"}}}, [2026], self.PIDS)
        out = yff_lore.merge(lore, clean)
        self.assertEqual(out["managers"]["DEMO1"], {"display_name": "Danny", "nickname": "New", "bits": ["a"],
                                                    "favorite_team": "Bills"})
        self.assertEqual(out["managers"]["DEMO7"], {"nickname": "Big Tony"})
        self.assertEqual(out["other"], 1)
        out = yff_lore.merge(out, yff_lore.validate({"managers": {"DEMO1": None}}, [2026], self.PIDS))
        self.assertNotIn("DEMO1", out["managers"])  # every field is editable now (the name to show too), so all cleared
        out = yff_lore.merge(out, yff_lore.validate({"managers": {"DEMO7": {"nickname": ""}}}, [2026], self.PIDS))
        self.assertNotIn("DEMO7", out["managers"])

    def test_save_endpoint(self):
        support.demo_on()
        path = yff_app.lore_path()
        yff_app.load_lore()
        with open(path) as f:
            saved = f.read()
        try:
            r = support.api("/api/lore/save", patch={"managers": {"DEMO7": {"bits": ["Owes the league 42 wings"]}}})
            self.assertEqual(r["managers"]["DEMO7"]["bits"], ["Owes the league 42 wings"])
            self.assertEqual(r["managers"]["DEMO7"]["nickname"], "Big Tony")  # the demo's sample stays
            with self.assertRaises(yff.YffError):
                support.api("/api/lore/save", patch={"managers": {"DEMO7": {"favorite_team": "Toronto"}}})
        finally:
            with open(path, "w") as f:
                f.write(saved)
            yff_app.load_lore()


class DemoCaches(unittest.TestCase):
    def test_old_demo_caches_are_rebuilt_real_ones_untouched(self):
        support.demo_on()
        d = yff.CONFIG_DIR
        demo_hist = os.path.join(d, "demo_history_cache.json")
        real_hist = os.path.join(d, "history_cache.json")
        with open(demo_hist, "w") as f:  # what 1.3.0 left behind: no version, old scores
            json.dump({yff_demo.lkey(2018): {"season": "2018", "finished": True, "bogus": True}}, f)
        with open(real_hist, "w") as f:
            json.dump({"461.l.1": {"season": "2025", "finished": True}}, f)
        with open(real_hist) as f:
            real_before = f.read()
        yff_app.set_demo(True)
        with open(demo_hist) as f:
            self.assertEqual(json.load(f), {"_demo_version": yff_demo.DEMO_VERSION})
        h = support.api("/api/history")
        self.assertEqual(len([x for x in h["finishes"] if x["season"] == "2018"]), 12)
        with open(demo_hist) as f:
            self.assertEqual(json.load(f)["_demo_version"], yff_demo.DEMO_VERSION)  # kept while caching seasons
        self.assertFalse(yff_demo.check_history_cache(demo_hist))  # current version: left alone
        with open(real_hist) as f:
            self.assertEqual(f.read(), real_before)
        os.remove(real_hist)

    def test_old_demo_rosters_cache_is_dropped(self):
        support.demo_on()
        path = yff_rosters.cache_path()
        yff_rosters.JOB.wait(60)
        with open(path, "w") as f:
            json.dump({"schema": 1, "leagues": {"x": {"weeks": {"1": {"t": {"players": []}}}}}}, f)
        yff_rosters.CACHE.reset_memory()
        self.assertFalse(yff_rosters.CACHE.has("x", 1, "t"))
        self.assertEqual(yff_rosters.CACHE.data["demo_version"], yff_demo.DEMO_VERSION)
        support.clear_rosters()


class Purse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lg = support.stats()

    def test_no_money_outside_the_current_season(self):
        for o in (support.api("/api/managers"), support.api("/api/manager", pid="DEMO1"), support.api("/api/trophies")):
            self.assertFalse(keys_deep(o) & MONEY_KEYS, keys_deep(o) & MONEY_KEYS)
        self.assertIsNone(support.api("/api/insights", season=2025)["purse"])
        self.assertIsNone(support.api("/api/weekly", season=2025, week=16)["purse"])
        for yr, w in ((2025, 15), (2025, 17), (2024, 16), (2026, 13)):
            r = W.build_weekly(self.lg, yr, w)
            self.assertNotIn("$", json.dumps(W.public({k: v for k, v in r.items() if k != "purse"})))

    def test_current_purse(self):
        p = support.api("/api/insights", season=2026)["purse"]
        self.assertEqual(p, {"season": 2026, "buy_in": 100, "teams": 12, "pot": 1200, "payouts": [700, 400, 100], "results": None})
        self.assertEqual(support.api("/api/weekly", season=2026, week=14)["purse"], p)

    def test_playoffs_and_payday_when_current_season_is_finished(self):
        """With 2025 as the latest season (finished), its playoff recaps talk money and payday says who won what."""
        h = support.history()
        h25 = {k: (v if not isinstance(v, list) else [x for x in v if not isinstance(x, dict) or int(x.get("season", 0)) != 2026]) for k, v in h.items()}
        lore = {"plate": {"since": 2019}, "money": {"seasons": {"2025": {"buy_in": 50, "payouts": [350, 200, 50]}}}}
        lg = S.LeagueStats(h25, yff_demo.lkey(2025), lore)
        self.assertEqual(lg.latest_year(), 2025)
        pu = lg.purse(2025)
        self.assertEqual(pu["pot"], 600)
        ranks = lg.season(2025).yahoo_rank
        self.assertEqual([(r["place"], ranks[r["pid"]], r["amount"]) for r in pu["results"]], [(1, 1, 350), (2, 2, 200), (3, 3, 50)])
        self.assertIsNone(lg.purse(2024))
        last = max(lg.season(2025).final_weeks)
        pay = W.build_weekly(lg, 2025, last)
        self.assertIn("The money:", pay["lede"])
        self.assertIn("$350", pay["lede"])
        self.assertTrue(pay["facts_check"]["ok"], pay["facts_check"]["problems"][:1])
        won = [f for m in pay["managers"] for f in m["facts"] if f["type"] == "purse" and f["kind"] == "won"]
        self.assertEqual(len(won), 3)
        po = W.build_weekly(lg, 2025, 15)
        alive = [m for m in po["managers"] if any(f["type"] == "purse" for f in m["facts"])]
        self.assertTrue(alive)
        for m in alive:
            self.assertEqual(m["result"], "W")
        self.assertTrue(po["facts_check"]["ok"])
        self.assertNotIn("$", json.dumps(W.public(W.build_weekly(lg, 2024, 16))))


if __name__ == "__main__":
    unittest.main()
