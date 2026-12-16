"""Invariants of the analytics: all-play/xW, luck, odds, Elo, the Belt, lineups, trophies, rivals."""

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

    def test_belt_changes_only_on_a_loss(self):
        b = self.lg.belt()
        weeks = sorted(b["after"])
        for prev, cur in zip(weeks, weeks[1:]):
            h0, h1 = b["after"][prev], b["after"][cur]
            if h0 == h1:
                continue
            g = [g for g in self.lg.games if (g["season"], g["week"]) == cur and h0 in (g["a"], g["b"])]
            if g:
                me, opp, op, _, _ = S.side(g[0], h0)
                self.assertLess(me, op, f"belt moved without a loss in {cur}")
                self.assertEqual(h1, opp)
            else:  # the holder left the league: the week's top scorer claims it
                self.assertNotIn(h0, self.lg.season(cur[0]).pids)
        self.assertEqual(sum(1 for r in b["reigns"] if r["current"]), 1)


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

    def test_playoff_history(self):
        ph = self.tr["playoff_history"]
        self.assertEqual(sum(s["titles"] for s in ph["seed_wins"]), 11)
        self.assertEqual(len(ph["brackets"]), 11)


if __name__ == "__main__":
    unittest.main()
