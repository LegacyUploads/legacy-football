"""The Plate: last place in the regular-season standings, held until the next regular season is final."""

import json
import unittest

import support  # noqa: F401
import yff_weekly as W


class Plate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lg = support.stats()

    def test_one_per_finished_regular_season(self):
        losers = self.lg.plate_losers()
        since = self.lg.plate_rules()[0]
        self.assertEqual(since, 2019)  # the demo lore, like the real league
        for yr in self.lg.years:
            sv = self.lg.season(yr)
            if yr < since:
                self.assertNotIn(yr, losers)  # no Plate before it started
            elif sv.finished:
                st = sv.standings(sv.reg_weeks)
                key = lambda p: (st[p]["record"]["w"] + st[p]["record"]["t"] / 2, st[p]["pf"])
                self.assertEqual(losers[yr], min(sv.pids, key=key), yr)
            else:
                self.assertNotIn(yr, losers)
                self.assertIsNone(sv.plate_loser())
        self.assertEqual(sorted(losers), [y for y in self.lg.years if self.lg.season(y).finished and y >= since])

    def test_not_yahoo_final_rank(self):
        diff = [y for y, p in self.lg.plate_losers().items() if self.lg.season(y).yahoo_rank[p] != 12]
        self.assertTrue(diff)  # the demo has seasons where the Plate and the last final rank differ

    def test_holder_switches_only_when_regular_season_is_final(self):
        losers = self.lg.plate_losers()
        since = self.lg.plate_rules()[0]
        for yr in self.lg.years[1:]:
            sv = self.lg.season(yr)
            for w in sv.final_weeks:
                h = self.lg.plate_as_of(yr, w)
                self.assertEqual(h["active"], yr >= since)
                if yr < since:
                    self.assertEqual((h["holder"], h["holder_season"], h["decided"]), (None, None, False))
                elif yr == since and (w < sv.reg_weeks or not sv.reg_final(w)):
                    self.assertIsNone(h["holder"])  # nobody has it yet in the first Plate season
                elif w < sv.reg_weeks or not sv.reg_final(w):
                    self.assertEqual((h["holder"], h["holder_season"], h["decided"]), (losers.get(yr - 1), yr - 1, False))
                else:
                    self.assertEqual((h["holder"], h["holder_season"], h["decided"]), (losers[yr], yr, True))
        now = self.lg.plate_as_of()
        self.assertEqual((now["holder"], now["holder_season"], now["decided"], now["active"]), (losers[2025], 2025, False, True))
        self.assertEqual(now["name"], "The Plate")

    def test_last_odds(self):
        for yr in (2020, 2026):
            sv = self.lg.season(yr)
            for w, odds in sv.odds_by_week().items():
                self.assertAlmostEqual(sum(o["last"] for o in odds.values()), 1.0, places=9)
                for p, o in odds.items():
                    if o["plate_clinched"]:
                        self.assertEqual(o["last"], 1.0)
                    if o["plate_safe"]:
                        self.assertEqual(o["last"], 0.0)
                if w >= sv.reg_weeks and sv.reg_final(w):
                    self.assertEqual({p for p, o in odds.items() if o["last"] == 1.0}, {sv.plate_loser()})
        ins = support.api("/api/insights", season=2026)
        self.assertAlmostEqual(sum(t["odds"]["last"] for t in ins["teams"]), 1.0, places=6)
        self.assertEqual([t["pid"] for t in ins["teams"] if t["plate_holder"]], [self.lg.plate_losers()[2025]])
        fin = support.api("/api/insights", season=2024)
        self.assertEqual([t["pid"] for t in fin["teams"] if t["odds"]["last"] == 1.0], [self.lg.plate_losers()[2024]])

    def test_clinched_and_safe_rules(self):
        sv = self.lg.season(2026)
        for w in sv.reg_final_weeks:
            st = sv.standings(w)
            rem = sv.remaining_reg(w)
            wp = {p: st[p]["record"]["w"] + st[p]["record"]["t"] / 2 for p in sv.pids}
            for p, (c, safe) in sv.plate_flags(w).items():
                others = [q for q in sv.pids if q != p]
                self.assertEqual(c, all(wp[q] > wp[p] + rem[p] for q in others))
                self.assertEqual(safe, any(wp[q] + rem[q] < wp[p] for q in others))

    def test_trophies_section(self):
        tr = support.api("/api/trophies")
        pl = tr["plate"]
        for k in ("name", "text", "since", "holder", "holder_season", "decided", "history", "counts", "repeats", "close_calls", "never"):
            self.assertIn(k, pl)
        self.assertEqual(tr["lore"]["sacko_name"], "The Plate")
        losers = self.lg.plate_losers()
        self.assertEqual([h["season"] for h in pl["history"]], sorted(losers, reverse=True))
        for h in pl["history"]:
            self.assertEqual(h["pid"], losers[h["season"]])
            self.assertEqual(h["from"], losers.get(h["season"] - 1))
            self.assertGreaterEqual(h["behind"]["games"], 0)
        self.assertIsNone(pl["history"][-1]["from"])  # the first Plate season: nobody hands it over
        self.assertEqual(pl["history"][-1]["season"], 2019)
        self.assertTrue(pl["active"])
        for c in tr["champions"]:
            self.assertEqual(c["sacko"], losers.get(c["season"]))
        self.assertTrue(pl["repeats"], "the demo should include a back-to-back Plate")
        self.assertTrue(pl["close_calls"], "the demo should include a close call")
        self.assertEqual(sum(c["plates"] for c in pl["counts"]), len(losers))

    def test_history_fields(self):
        h = support.api("/api/history")
        losers = self.lg.plate_losers()
        for s in h["seasons"]:
            self.assertEqual(s["plate"], losers.get(int(s["season"])))
        self.assertEqual(h["plate"]["holder"], losers[2025])
        self.assertFalse(h["plate"]["decided"])

    def test_manager_fields(self):
        losers = self.lg.plate_losers()
        joe = support.api("/api/manager", pid="DEMO6")
        self.assertEqual(joe["plates"], sorted(y for y, p in losers.items() if p == "DEMO6"))
        self.assertEqual(joe["kpis"]["plates"], len(joe["plates"]))
        self.assertEqual(sorted(f["season"] for f in joe["finishes"] if f["last"]), joe["plates"])
        ms = {m["pid"]: m for m in support.api("/api/managers")}
        self.assertEqual(ms["DEMO6"]["plates"], len(joe["plates"]))
        never = [m for m in ms.values() if m["plates"] == 0 and (m["seasons"] or 0) >= 5]
        if never:
            d = support.api("/api/manager", pid=never[0]["pid"])
            self.assertIn("plate_free", [b["id"] for b in d["badges"]])

    def test_weekly_watch_and_ceremony(self):
        for yr in (2017, 2019, 2025, 2026):
            sv = self.lg.season(yr)
            for w in sv.final_weeks:
                r = W.build_weekly(self.lg, yr, w)
                if yr < 2019:
                    self.assertIsNone(r["plate_watch"])
                    self.assertIsNone(r["plate_ceremony"])
                    self.assertFalse(r["plate"]["active"])
                    self.assertFalse([f for m in r["managers"] for f in m["facts"] if f["type"].startswith("plate")])
                    continue
                if w == sv.reg_weeks and sv.reg_final(w):
                    c = r["plate_ceremony"]
                    self.assertIsNotNone(c, (yr, w))
                    self.assertEqual(c["pid"], sv.plate_loser())
                    self.assertTrue(40 <= len(c["text"].split()) <= 80, c["text"])
                    self.assertIsNone(r["plate_watch"])
                else:
                    self.assertIsNone(r["plate_ceremony"], (yr, w))
                if r["plate_watch"]:
                    self.assertLess(w, sv.reg_weeks)
                    self.assertTrue(3 <= len(r["plate_watch"]["teams"]) <= 4)
                if sv.reg_weeks - 4 <= w < sv.reg_weeks and not any(c for c, _ in sv.plate_flags(w).values()):
                    self.assertIsNotNone(r["plate_watch"], (yr, w))
                self.assertTrue(r["facts_check"]["ok"], r["facts_check"]["problems"][:1])
        live = support.api("/api/weekly", season=2026, week=13)
        self.assertIsNotNone(live["plate_watch"])
        self.assertEqual(live["plate"]["holder"], self.lg.plate_losers()[2025])
        rep = [r for r in support.api("/api/trophies")["plate"]["repeats"]][0]
        c = W.build_weekly(self.lg, rep["seasons"][1], 14)["plate_ceremony"]
        self.assertTrue(c["repeat"])
        self.assertEqual(c["pid"], rep["pid"])
        first = W.build_weekly(self.lg, 2019, 14)["plate_ceremony"]
        self.assertTrue(first["first"])
        self.assertIsNone(first["from"])

    def test_plate_holder_fact_at_most_twice(self):
        for yr in (2021, 2026):
            sv = self.lg.season(yr)
            n = 0
            for w in sv.reg_final_weeks:
                r = W.build_weekly(self.lg, yr, w)
                n += sum(1 for m in r["managers"] for f in m["facts"] if f["type"] == "plate_holder")
            self.assertLessEqual(n, 2)

    def test_no_sacko_anywhere(self):
        outs = [support.api("/api/trophies"), support.api("/api/managers"), support.api("/api/history"),
                support.api("/api/insights", season=2025), support.api("/api/manager", pid="DEMO3")]
        for yr, w in ((2025, 14), (2019, 14), (2026, 13), (2026, 14)):
            for tone in W.TONES:
                outs.append(support.api("/api/weekly", season=yr, week=w, tone=tone))
        for o in outs:
            self.assertNotIn("Sacko", json.dumps(o))
        names = {a["name"] for a in W.build_weekly(self.lg, 2025, 3)["awards"]}
        self.assertIn("Plate Material", names)

    def test_lore_overrides(self):
        before = support.stats().plate_losers()
        support.api("/api/lore/save", patch={"sacko_name": "The Bumper", "plate": {"since": 2017, "overrides": {"2019": "DEMO1"}}})
        try:
            lg = support.stats()
            losers = lg.plate_losers()
            self.assertNotIn(2016, losers)
            self.assertIn(2017, losers)
            self.assertEqual(losers[2019], "DEMO1")
            tr = support.api("/api/trophies")
            self.assertEqual(tr["plate"]["name"], "The Bumper")
            self.assertEqual(tr["plate"]["since"], 2017)
            self.assertIn("the Bumper", W.build_weekly(lg, 2019, 14)["plate_ceremony"]["text"])
            ins = support.api("/api/insights", season=2019)
            self.assertEqual([t["pid"] for t in ins["teams"] if t["odds"]["last"] == 1.0], ["DEMO1"])  # odds follow the override
        finally:
            support.api("/api/lore/save", patch={"sacko_name": None, "plate": {"since": 2019, "overrides": None}})
        self.assertEqual(support.stats().plate_losers(), before)


if __name__ == "__main__":
    unittest.main()
