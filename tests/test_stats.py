"""Invariants of the analytics: all-play/xW, luck, odds, Elo, the champion's Belt, lineups, trophies, rivals."""

import json
import unittest
from collections import defaultdict

import support  # noqa: F401
import yff_rosters as R
import yff_stats as S


class LuckAndPower(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lg = support.stats()

    def test_xw_sums_to_wins_each_week(self):
        for yr in self.lg.years:
            sv = self.lg.season(yr)
            for w in sv.reg_final_weeks:
                ap = sv.allplay_week(w)
                n = len(ap)
                xw = sum((r["w"] + r["t"] / 2) / (n - 1) for r in ap.values())
                wins = 0.0
                for g in sv.by_week[w]:
                    wins += 1.0 if g["ap"] != g["bp"] else 1.0  # one win, or two half-wins for a tie
                self.assertAlmostEqual(xw, wins, places=9, msg=(yr, w))

    def test_luck_sums_to_zero(self):
        for yr in self.lg.years:
            lt = self.lg.season(yr).luck_table()
            self.assertAlmostEqual(sum(r["luck"] for r in lt.values()), 0.0, places=6)
            self.assertAlmostEqual(sum(r["xw"] for r in lt.values()), sum(r["wins"] for r in lt.values()), places=6)

    def test_lucky_and_unlucky_definitions(self):
        sv = self.lg.season(2025)
        lt = sv.luck_table()
        lucky = defaultdict(int)
        for w in sv.reg_final_weeks:
            med = sv.median(w)
            for g in sv.by_week[w]:
                for pid in (g["a"], g["b"]):
                    me, _, op, _, _ = S.side(g, pid)
                    if me > op and me < med:
                        lucky[pid] += 1
        for pid in sv.pids:
            self.assertEqual(lt[pid]["lucky"], lucky[pid])

    def test_power_tiers_and_ranks(self):
        sv = self.lg.season(2026)
        for w, rows in sv.power().items():
            self.assertEqual(sorted(r["rank"] for r in rows.values()), list(range(1, len(rows) + 1)))
            order = sorted(rows.values(), key=lambda r: r["rank"])
            self.assertEqual(order[0]["tier"], 1)
            for a, b in zip(order, order[1:]):
                self.assertGreaterEqual(a["score"], b["score"])
                self.assertIn(b["tier"] - a["tier"], (0, 1))


class Odds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lg = support.stats()

    def check(self, odds, sv, tol=1e-6):
        for p, o in odds.items():
            for k in ("playoff", "bye", "title", "last"):
                self.assertGreaterEqual(o[k], 0.0)
                self.assertLessEqual(o[k], 1.0)
            self.assertAlmostEqual(sum(o["seed_dist"]), o["playoff"], places=6)
        self.assertAlmostEqual(sum(o["playoff"] for o in odds.values()), sv.spots, delta=tol + 0.0)
        self.assertAlmostEqual(sum(o["title"] for o in odds.values()), 1.0, delta=tol)
        self.assertAlmostEqual(sum(o["last"] for o in odds.values()), 1.0, delta=tol)
        self.assertAlmostEqual(sum(o["bye"] for o in odds.values()), sv.byes, delta=tol)

    def test_current_season(self):
        sv = self.lg.season(2026)
        w, odds = sv.odds_now()
        self.assertEqual(w, 13)
        self.check(odds, sv, tol=1e-9)  # clinched/eliminated overrides only touch 1.0/0.0 values
        for p, o in odds.items():
            if o["clinched"]:
                self.assertEqual(o["playoff"], 1.0)
            if o["eliminated"]:
                self.assertEqual(o["playoff"], 0.0)

    def test_history_weeks(self):
        for yr in (2018, 2025, 2026):
            sv = self.lg.season(yr)
            for w, odds in sv.odds_by_week().items():
                self.check(odds, sv, tol=1e-9)

    def test_finished_seasons_are_zero_or_one(self):
        for yr in self.lg.years[:-1]:
            sv = self.lg.season(yr)
            _, odds = sv.odds_now()
            for o in odds.values():
                for k in ("playoff", "bye", "title", "last"):
                    self.assertIn(o[k], (0.0, 1.0))
            self.assertEqual(sum(o["playoff"] for o in odds.values()), sv.spots)
            self.assertEqual(sum(o["title"] for o in odds.values()), 1)
            self.assertEqual(sum(o["bye"] for o in odds.values()), sv.byes)

    def test_repeatable(self):
        sv = self.lg.season(2026)
        a = sv._simulate(10, 500)
        b = sv._simulate(10, 500)
        self.assertEqual(a, b)

    def test_byes_follow_bracket_size(self):
        self.assertEqual((self.lg.season(2018).byes, self.lg.season(2023).byes), (0, 2))
        self.assertEqual(S.bracket_order(8), [1, 8, 4, 5, 2, 7, 3, 6])


class EloAndBelt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lg = support.stats()

    def test_zero_sum_updates(self):
        for g, ra, rb, na, nb in self.lg.elo()["log"]:
            self.assertAlmostEqual((na - ra) + (nb - rb), 0.0, places=9)

    def test_sum_conserved_within_a_season(self):
        e = self.lg.elo()
        for yr in self.lg.years:
            weeks = sorted(k for k in e["after_week"] if k[0] == yr)
            first = e["after_week"][weeks[0]]
            last = e["after_week"][weeks[-1]]
            new = [p for p in last if p not in first]
            self.assertEqual(new, [])
            # each week's updates are zero-sum, so the total only moves when the new season regresses ratings
            self.assertAlmostEqual(sum(first.values()) - sum(last.values()), 0.0, places=6)

    def test_no_weekly_belt_in_elo(self):
        self.assertNotIn("belt", S.elo_report(self.lg))


class ChampionsBelt(unittest.TestCase):
    """The Belt belongs to the reigning champion: one holder per decided title, handed over only when a champion is
    decided."""

    @classmethod
    def setUpClass(cls):
        cls.lg = support.stats()

    def test_one_holder_per_title(self):
        hist = self.lg.belt_history()
        champs = {c["season"]: c["pid"] for c in self.lg.champions() if c["pid"]}
        self.assertEqual({h["season"]: h["pid"] for h in hist}, champs)
        for a, b in zip(hist, hist[1:]):
            self.assertEqual(b["from"], a["pid"])
        self.assertIsNone(hist[0]["from"])

    def test_hands_over_only_when_a_champion_is_decided(self):
        hist = {h["season"]: h for h in self.lg.belt_history()}
        for y in self.lg.years:
            sv = self.lg.season(y)
            prev = max([s for s in hist if s < y], default=None)
            for w in sv.final_weeks:
                b = self.lg.belt_as_of(y, w)
                if y in hist and w >= hist[y]["week"]:
                    self.assertEqual((b["holder"], b["holder_season"], b["decided"]), (hist[y]["pid"], y, True))
                else:
                    self.assertEqual(b["holder"], hist[prev]["pid"] if prev else None, (y, w))
                    self.assertFalse(b["decided"])

    def test_endpoints(self):
        tr = support.api("/api/trophies")["belt"]
        self.assertEqual(tr["holder"], self.lg.belt_as_of()["holder"])
        self.assertEqual([h["season"] for h in tr["history"]], sorted((h["season"] for h in self.lg.belt_history()), reverse=True))
        h = support.api("/api/history")
        self.assertEqual(h["belt"]["holder"], tr["holder"])
        ins = support.api("/api/insights", season=2026)
        self.assertNotIn("belt", ins["teams"][0])
        self.assertEqual(ins["belt"]["holder"], tr["holder"])
        m = S.manager_detail(self.lg, tr["holder"])
        self.assertIn(tr["holder_season"], [b["title"] for b in m["belt_years"]])
        self.assertTrue(m["belt_holder"])
        self.assertFalse(any(b["id"] == "belt" for b in m["badges"]))



class Lineups(unittest.TestCase):
    def test_greedy_trap(self):
        players = [{"key": "a", "name": "A", "pos": "RB,WR", "elig": ["RB", "WR"], "slot": "WR", "pts": 20.0},
                   {"key": "b", "name": "B", "pos": "WR", "elig": ["WR"], "slot": "BN", "pts": 15.0},
                   {"key": "c", "name": "C", "pos": "RB", "elig": ["RB"], "slot": "RB", "pts": 1.0}]
        opt, assign = R.optimal_lineup(players, [("WR", 1), ("RB", 1)])
        self.assertEqual(opt, 35.0)  # filling WR first with A would leave only C for RB (21)
        self.assertTrue(R.is_valid_assignment(assign, [("WR", 1), ("RB", 1)]))

    def test_flex_and_ir(self):
        players = [{"key": "q", "pos": "QB", "elig": ["QB"], "slot": "QB", "pts": 20.0},
                   {"key": "t", "pos": "TE", "elig": ["TE", "W/R/T"], "slot": "BN", "pts": 30.0},
                   {"key": "t2", "pos": "TE", "elig": ["TE"], "slot": "TE", "pts": 5.0},
                   {"key": "i", "pos": "WR", "elig": ["WR"], "slot": "IR", "pts": 40.0}]
        opt, assign = R.optimal_lineup(players, [("QB", 1), ("TE", 1), ("W/R/T", 1)])
        self.assertEqual(opt, 55.0)  # QB 20 + TE 30 + flex TE 5; the IR player can't start
        self.assertNotIn("i", [p["key"] for _, p in assign])

    def test_demo_rosters(self):
        lg = support.ensure_rosters()
        for yr in (2016, 2026):
            sv = lg.season(yr)
            slots = R.starting_slots(lg.season_info[yr]["roster_positions"])
            self.assertIn(("W/R/T", 1), slots)
            self.assertNotIn("BN", dict(slots))
            for w in sv.final_weeks:
                lu = lg.lineups(yr, w)
                self.assertIsNotNone(lu, (yr, w))
                wk = lg.rosters.week(sv.league_key, w)
                for pid, a in lu.items():
                    opt, assign = R.optimal_lineup(wk[sv.team_key[pid]], slots)
                    self.assertGreaterEqual(opt + 1e-9, a["actual"])
                    self.assertTrue(R.is_valid_assignment(assign, slots))
                    self.assertAlmostEqual(a["actual"], sv.score[w][pid], places=2)  # starters = team score


class Trophies(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lg = support.stats()
        cls.tr = S.trophies(cls.lg)

    def test_champions(self):
        fin = {(int(f["season"]), f["rank"]): f["pid"] for f in self.lg.h["finishes"]}
        self.assertEqual(len(self.tr["champions"]), 11)
        for c in self.tr["champions"]:
            self.assertEqual(c["pid"], fin[(c["season"], 1)])
            self.assertEqual(c["runner_up"], fin[(c["season"], 2)])
            sv_ = self.lg.season(c["season"])
            self.assertEqual(c["sacko"], sv_.seed_order(sv_.reg_weeks)[-1] if c["season"] >= self.lg.plate_rules()[0] else None)
            sv = self.lg.season(c["season"])
            self.assertEqual(sv.yahoo_rank[c["toilet_bowl"]], sv.spots + 1)  # demo: the consolation bracket winner  # demo: consolation winner = next place
            st = sv.standings(sv.reg_weeks)
            self.assertEqual(c["scoring_title"], max(sv.pids, key=lambda p: st[p]["pf"]))
        self.assertEqual(sum(r["titles"] for r in self.tr["titles_by_manager"]), 11)

    def test_record_book(self):
        cats = {c["name"]: c for c in self.tr["record_book"]}
        hi = cats["Highest score"]["entries"]
        self.assertEqual(hi[0]["value"], round(max(max(g["ap"], g["bp"]) for g in self.lg.games), 2))
        self.assertLessEqual(len(hi), 10)
        self.assertIn("entries_adjusted", cats["Highest score"])
        e = hi[0]
        avg = self.lg.week_avg(e["season"], e["week"])
        self.assertAlmostEqual(e["index"], round(e["value"] / avg * 100, 1), places=1)

    def test_rivals_rules(self):
        for pid in ("DEMO1", "DEMO5"):
            d = S.manager_detail(self.lg, pid)
            rows = {r["pid"]: r for r in d["h2h"]}
            elig = [r for r in rows.values() if r["meetings"] >= 5]
            nem = d["rivals"]["nemesis"]
            self.assertGreaterEqual(rows[nem["pid"]]["meetings"], 5)
            self.assertEqual(rows[nem["pid"]]["win_pct"], min(r["win_pct"] for r in elig))
            self.assertEqual(rows[d["rivals"]["victim"]["pid"]]["win_pct"], max(r["win_pct"] for r in elig))

    def test_rival_pool(self):
        """The rival: among opponents other than the nemesis and the victim with at least max(5, 60% of the
        most meetings with anyone), the closest series."""
        for pid in self.lg.people:
            d = S.manager_detail(self.lg, pid)
            rv = d["rivals"]["rival"]
            if not rv:
                continue
            rows = {r["pid"]: r for r in d["h2h"]}
            most = max(r["meetings"] for r in rows.values())
            self.assertNotIn(rv["pid"], (d["rivals"]["nemesis"]["pid"], d["rivals"]["victim"]["pid"]))
            pool = [r for r in rows.values() if r["meetings"] >= max(5, 0.6 * most)
                    and r["pid"] not in (d["rivals"]["nemesis"]["pid"], d["rivals"]["victim"]["pid"])]
            if pool:
                self.assertIn(rv["pid"], [r["pid"] for r in pool])
                gap = lambda r: abs(r["record"]["w"] - r["record"]["l"]) / r["meetings"]
                self.assertEqual(gap(rows[rv["pid"]]), min(gap(r) for r in pool))

    def test_consolation_name(self):
        """The toilet_bowl key stays; its display name is 'Consolation bracket winner' wherever a name is written."""
        blob = json.dumps([self.tr, S.managers_list(self.lg)] + [S.manager_detail(self.lg, p) for p in self.lg.people])
        self.assertNotRegex(blob.lower(), "toilet bowl")
        self.assertIn("Consolation bracket winner", blob)

    def test_hall_one_plaque_per_title(self):
        for plaques in (self.tr["hall_of_fame"], self.tr["hall_of_shame"]):
            titles = [h["title"] for h in plaques if not h.get("manual")]
            self.assertEqual(len(titles), len(set(titles)), titles)
            for h in plaques:
                self.assertIsInstance(h["also"], list)
                if h["also"]:
                    self.assertIn(f"One of {len(h['also']) + 1} in league history.", h["text"])

    def test_playoff_history(self):
        ph = self.tr["playoff_history"]
        self.assertEqual(sum(s["titles"] for s in ph["seed_wins"]), 11)
        self.assertEqual(len(ph["brackets"]), 11)


class Insights(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lg = support.stats()

    def test_rank_is_the_standing(self):
        """teams[].rank = the regular-season standing as of the week (wins + ties/2, then points for), finished
        seasons included; final_rank is the playoff finish."""
        for yr, w in ((2026, None), (2026, 6), (2025, None), (2025, 9), (2017, None)):
            ins = S.insights(self.lg, yr, w)
            sv = self.lg.season(yr)
            wk = None if w is None else w
            order = sv.seed_order(min(sv.reg_weeks, wk) if wk else (None if not sv.finished else sv.reg_weeks))
            self.assertEqual([t["pid"] for t in ins["teams"]], order)
            self.assertEqual([t["rank"] for t in ins["teams"]], list(range(1, len(order) + 1)))
            if sv.finished and w is None:
                self.assertEqual({t["pid"]: t["final_rank"] for t in ins["teams"]}, dict(sv.yahoo_rank))

    def test_knocked_out_teams_have_no_title_odds(self):
        sv = self.lg.season(2025)
        first = sv.reg_weeks + 1
        keep = (sv.games, sv.finished, sv.final_weeks)
        try:
            sv.games = [g for g in keep[0] if g["week"] <= first]
            sv.finished, sv.final_weeks = False, [w for w in keep[2] if w <= first]
            S._ODDS_CACHE.clear()
            o = sv.odds_by_week()[first]
            out = sv.knocked_out(first)
        finally:
            sv.games, sv.finished, sv.final_weeks = keep
            S._ODDS_CACHE.clear()
        self.assertTrue(out)
        for p, v in o.items():
            t = S.odds_texts(v)
            self.assertEqual(t["title"] == "0%", v["eliminated"] or p in out, (p, t))
            self.assertIn(t["bye"], ("0%", "100%"))   # the seeds are set
        self.assertEqual(sum(S.odds_texts(v)["bye"] == "100%" for v in o.values()), sv.byes)

    def test_odds_text(self):
        for yr, w in ((2026, None), (2026, 12), (2025, 13), (2025, None)):
            for t in S.insights(self.lg, yr, w)["teams"]:
                o = t["odds"]
                if not o:
                    continue
                for k in ("playoff", "bye", "title", "last"):
                    txt = o["text"][k]
                    self.assertRegex(txt, r"^(<1|>99|\d{1,3})%$")
                    if txt == "100%":
                        self.assertTrue(o["clinched"] or o["plate_clinched"] or self.lg.season(yr).finished)
                    if txt == "0%":
                        self.assertTrue(o["eliminated"] or o["plate_safe"] or self.lg.season(yr).finished)
                if not o["clinched"] and o["playoff"] >= 0.995:
                    self.assertEqual(o["text"]["playoff"], ">99%")


if __name__ == "__main__":
    unittest.main()


class NormTableThreads(unittest.TestCase):
    def test_parallel_first_use_sees_a_whole_table(self):
        import threading
        S._NORM[:] = []
        bad, go = [], threading.Event()

        def use():
            go.wait()
            try:
                t = S.norm_table()
                t[65535]
            except Exception as e:  # noqa: BLE001
                bad.append(e)
        th = [threading.Thread(target=use) for _ in range(8)]
        for t in th:
            t.start()
        go.set()
        for t in th:
            t.join()
        self.assertEqual(bad, [])
        self.assertEqual(len(S.norm_table()), 65536)
