"""The league's first season: earlier Yahoo seasons are left out of everything, and can be brought back."""

import unittest

import support
import yff
import yff_app


class FirstSeason(unittest.TestCase):
    def tearDown(self):
        yff_app.api("/api/first_season", {"league": support.LEAGUE, "season": None})

    def test_leave_out_and_bring_back(self):
        lk = support.LEAGUE
        info = yff_app.api("/api/first_season", {"league": lk})
        every = info["seasons"]
        self.assertIsNone(info["first"])
        start = every[2]
        out = yff_app.api("/api/first_season", {"league": lk, "season": start})
        self.assertEqual(out["first"], start)
        self.assertEqual(out["seasons"], every)          # the choices still list every season
        h = yff_app.api("/api/history", {"league": lk})
        self.assertEqual(min(int(g["season"]) for g in h["games"]), start)
        self.assertTrue(all(int(t["season"]) >= start for p in h["people"] for t in p["teams"]))
        lg = yff_app.get_stats(lk)
        self.assertEqual(min(lg.years), start)
        tro = yff_app.api("/api/trophies", {"league": lk})
        self.assertTrue(all(int(c["season"]) >= start for c in tro["champions"]))
        back = yff_app.api("/api/first_season", {"league": lk, "season": None})
        self.assertIsNone(back["first"])
        self.assertEqual(min(yff_app.get_stats(lk).years), every[0])

    def test_rejects_a_season_the_league_never_had(self):
        with self.assertRaises(yff.YffError):
            yff_app.api("/api/first_season", {"league": support.LEAGUE, "season": 1999})


if __name__ == "__main__":
    unittest.main()
