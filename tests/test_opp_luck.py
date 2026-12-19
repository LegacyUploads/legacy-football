"""Opponents' big nights (luck_table stolen / gifted / opp_luck): worked out independently from the final scores,
the same way the Luck Lab page does, and carried into season rows, careers and the manager endpoints."""

import unittest
from collections import defaultdict

import support


def independent(h, year):
    reg = [g for g in h["games"] if int(g["season"]) == year and g["type"] == "regular"]
    tot, cnt = defaultdict(float), defaultdict(int)
    for g in reg:
        for p, v in ((g["a"], g["ap"]), (g["b"], g["bp"])):
            tot[p] += v
            cnt[p] += 1
    out = defaultdict(lambda: [0.0, 0.0])
    for g in reg:
        for me, mp, o, op in ((g["a"], g["ap"], g["b"], g["bp"]), (g["b"], g["bp"], g["a"], g["ap"])):
            if cnt[o] < 2:
                continue
            usual = (tot[o] - op) / (cnt[o] - 1)
            if mp <= op and mp > usual:
                out[me][0] += 1 if mp < op else 0.5
            elif mp >= op and mp < usual:
                out[me][1] += 1 if mp > op else 0.5
    return out


class OpponentLuck(unittest.TestCase):
    def test_matches_scores_for_finished_seasons(self):
        h, lg = support.history(), support.stats()
        checked = 0
        for y in lg.years:
            sv = lg.season(y)
            if not sv.finished:
                continue
            want, lt = independent(h, y), sv.luck_table()
            for pid in sv.pids:
                st, gi = want[pid]
                self.assertEqual((lt[pid]["stolen"], lt[pid]["gifted"]), (st, gi), (y, pid))
                self.assertEqual(lt[pid]["opp_luck"], gi - st)
                checked += 1
        self.assertGreater(checked, 50)
        # it's a real spread, not all zeros
        self.assertTrue(any(lg.season(y).luck_table()[p]["stolen"] for y in lg.years for p in lg.season(y).pids))

    def test_career_and_endpoints(self):
        lg = support.stats()
        pid = next(iter(lg.people))
        s = lg.manager_summary(pid)
        rows = lg.season_rows(pid)
        self.assertEqual(s["stolen"], sum(r["stolen"] for r in rows))
        self.assertEqual(s["opp_luck"], s["gifted"] - s["stolen"])
        k = support.api("/api/manager", pid=pid)["kpis"]
        self.assertEqual((k["stolen"], k["gifted"], k["opp_luck"]), (s["stolen"], s["gifted"], s["opp_luck"]))
        ms = support.api("/api/managers")
        m = next(x for x in (ms["managers"] if isinstance(ms, dict) else ms) if x["pid"] == pid)
        self.assertEqual(m["opp_luck"], s["opp_luck"])


if __name__ == "__main__":
    unittest.main()
