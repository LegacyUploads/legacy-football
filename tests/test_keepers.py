"""Keepers worked out from drafts and end-of-season rosters, with Legacy's rules (yff_keepers)."""

import unittest

import yff_keepers as K


def P(pid, name, pos="RB", slot="RB", pts=10.0, game="400"):
    return {"key": f"{game}.p.{pid}", "name": name, "pos": pos, "slot": slot, "pts": pts}


class FakeRosters:
    def __init__(self):
        self.drafts, self.rosters = {}, {}   # lk -> picks ; lk -> {week: {tk: players}}

    def extra(self, lk, field):
        return self.drafts.get(lk) if field == "draft" else None

    def weeks(self, lk):
        return sorted(self.rosters.get(lk, {}))

    def week(self, lk, w):
        return self.rosters.get(lk, {}).get(w, {})


class FakeLeague:
    def __init__(self, years):
        self.h = {"seasons": [{"season": str(y), "league_key": f"{y}.l.1", "num_teams": 2, "reg_weeks": 13} for y in years],
                  "people": [{"id": m, "teams": [{"season": str(y), "team_key": f"{y}.l.1.t.{i}"} for y in years]}
                             for i, m in ((1, "amy"), (2, "bob"))]}
        self.rosters = FakeRosters()

    def name(self, pid):
        return pid.title()

    def pick(self, y, team, rnd, pid):
        self.rosters.drafts.setdefault(f"{y}.l.1", []).append(
            {"pick": len(self.rosters.drafts.get(f"{y}.l.1", [])) + 1, "round": rnd, "team_key": f"{y}.l.1.t.{team}", "player_key": f"{y}.p.{pid}"})

    def roster(self, y, week, team, players):
        self.rosters.rosters.setdefault(f"{y}.l.1", {}).setdefault(week, {})[f"{y}.l.1.t.{team}"] = players


def league():
    lg = FakeLeague([2020, 2021, 2022, 2023])
    # 2020: Amy drafts Ace (5th) and Top (1st); picks up Waivo late; Bob drafts Bee (3rd)
    lg.pick(2020, 1, 1, 2); lg.pick(2020, 1, 5, 1); lg.pick(2020, 2, 3, 7)
    lg.roster(2020, 1, 1, [P(1, "Ace", pts=12), P(2, "Top", pts=20)])
    lg.roster(2020, 16, 1, [P(1, "Ace"), P(2, "Top"), P(3, "Waivo", "WR", "BN")])
    lg.roster(2020, 16, 2, [P(7, "Bee")])
    # 2021: Amy keeps Ace (5th) and Waivo (undrafted: 10th); Bob drafts Top, Amy's old 1st-rounder: not a keeper
    lg.pick(2021, 2, 1, 2); lg.pick(2021, 1, 5, 1); lg.pick(2021, 1, 10, 3); lg.pick(2021, 2, 3, 7)
    for w in (1, 2):
        lg.roster(2021, w, 1, [P(1, "Ace", pts=15, game="410"), P(3, "Waivo", "WR", "WR", pts=8, game="410")])
    lg.roster(2021, 16, 1, [P(1, "Ace", game="410"), P(3, "Waivo", "WR", game="410")])
    lg.roster(2021, 16, 2, [P(2, "Top", game="410"), P(7, "Bee", game="410")])
    # 2022: Amy keeps Ace again (4th) and Waivo (9th); Bob keeps Top (drafted 1st in 2021: can keep once, in the 1st)
    lg.pick(2022, 1, 4, 1); lg.pick(2022, 1, 9, 3); lg.pick(2022, 2, 1, 2)
    lg.roster(2022, 16, 1, [P(1, "Ace", game="420"), P(3, "Waivo", "WR", game="420")])
    lg.roster(2022, 16, 2, [P(2, "Top", game="420")])
    # 2023: Amy keeps Ace a third time (3rd) and Waivo, using a 7th for an 8th-round cost; Bob tries Top again
    lg.pick(2023, 1, 3, 1); lg.pick(2023, 1, 7, 3); lg.pick(2023, 2, 1, 2)
    lg.roster(2023, 16, 1, [P(1, "Ace", game="430"), P(3, "Waivo", "WR", game="430"), P(9, "Newbie", "TE", game="430")])
    lg.roster(2023, 16, 2, [P(2, "Top", game="430")])
    lg.pick(2023, 1, 12, 9)
    return lg


class YahooMarks(unittest.TestCase):
    """When Yahoo marks keepers on the rosters, those win over the guess: re-drafting your own guy isn't a keep."""

    def test_marks_beat_the_guess(self):
        lg = FakeLeague([2025, 2026])
        lg.pick(2025, 1, 1, 50); lg.pick(2025, 1, 7, 51); lg.pick(2025, 1, 2, 52)
        lg.roster(2025, 17, 1, [P(50, "Chase", "WR"), P(51, "Rice", "WR"), P(52, "Hampton")])
        lg.roster(2025, 17, 2, [])
        lg.pick(2026, 1, 1, 50); lg.pick(2026, 1, 2, 52); lg.pick(2026, 1, 7, 51)   # all three back on the team
        mk = lambda pid, name, kept: dict(P(pid, name, "WR", game="460"), keeper=kept)
        lg.roster(2026, 1, 1, [mk(50, "Chase", False), mk(52, "Hampton", False), mk(51, "Rice", True)])
        lg.roster(2026, 1, 2, [])
        r = K.Keepers(lg, lg.rosters).build()
        s26 = r["seasons"][-1]
        self.assertEqual(s26["source"], "yahoo")
        self.assertEqual([(k["player"], k["round"], k["cost"]) for k in s26["keepers"]], [("Rice", 7, 7)])
        self.assertEqual(r["estimated"], [])

    def test_roster_parse_reads_the_mark(self):
        import yff_rosters as R
        self.assertTrue(R.keeper_flag({"is_keeper": {"status": "1", "cost": "7", "kept": True}}))
        self.assertFalse(R.keeper_flag({"is_keeper": {"status": False, "cost": False, "kept": False}}))
        self.assertIsNone(R.keeper_flag({"name": "x"}))
        self.assertTrue(R.keeper_flag({"is_keeper": "1"}))


class KeeperRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = K.Keepers(league(), league().rosters).build()
        cls.by = {s["season"]: {(k["manager"], k["player"]): k for k in s["keepers"]} for s in cls.r["seasons"]}

    def test_first_year_costs_last_years_round(self):
        k = self.by[2021][("amy", "Ace")]
        self.assertEqual((k["round"], k["cost"], k["year"]), (5, 5, 1))
        self.assertEqual(k["pts"], 30.0)       # 15 a week, two weeks, regular season
        self.assertEqual(k["pts_started"], 30.0)

    def test_undrafted_pickup_costs_a_10th(self):
        k = self.by[2021][("amy", "Waivo")]
        self.assertEqual((k["round"], k["cost"]), (10, 10))

    def test_redrafting_someone_elses_player_is_not_a_keeper(self):
        self.assertNotIn(("bob", "Top"), self.by[2021])

    def test_cost_drops_a_round_each_year(self):
        self.assertEqual((self.by[2022][("amy", "Ace")]["cost"], self.by[2022][("amy", "Ace")]["year"]), (4, 2))
        self.assertEqual((self.by[2023][("amy", "Ace")]["cost"], self.by[2023][("amy", "Ace")]["year"]), (3, 3))
        self.assertEqual(self.by[2022][("amy", "Waivo")]["cost"], 9)

    def test_earlier_round_used_is_noted(self):
        k = self.by[2023][("amy", "Waivo")]
        self.assertEqual((k["round"], k["cost"]), (7, 8))
        self.assertIn("traded pick", k["note"])

    def test_first_rounder_kept_twice_is_flagged(self):
        self.assertEqual(self.by[2022][("bob", "Top")]["cost"], 1)
        self.assertEqual(self.by[2022][("bob", "Top")]["note"], "")
        self.assertIn("1st-rounder", self.by[2023][("bob", "Top")]["note"])

    def test_next_years_options(self):
        o = self.r["options"]
        self.assertEqual((o["for_season"], o["from_season"]), (2024, 2023))
        amy = {p["player"]: p for m in o["managers"] if m["manager"] == "amy" for p in m["players"]}
        self.assertFalse(amy["Ace"]["eligible"])
        self.assertIn("3 years", amy["Ace"]["why"])
        self.assertFalse(amy["Waivo"]["eligible"])           # kept 2021, 2022 and 2023
        self.assertEqual(amy["Waivo"]["years_kept"], 3)
        self.assertEqual(amy["Newbie"]["cost"], 12)    # drafted in the 12th this year
        bob = {p["player"]: p for m in o["managers"] if m["manager"] == "bob" for p in m["players"]}
        self.assertFalse(bob["Top"]["eligible"])
        self.assertIn("1st-rounder", bob["Top"]["why"])

    def test_summaries(self):
        most = {r["player"]: r["times"] for r in self.r["most_kept"]}
        self.assertEqual(most["Ace"], 3)
        self.assertEqual({r["manager"] for r in self.r["by_manager"]}, {"amy", "bob"})
        self.assertEqual(self.r["missing"], [])

    def test_no_data_no_crash(self):
        lg = FakeLeague([2024, 2025])
        r = K.Keepers(lg, lg.rosters).build()
        self.assertEqual(r["seasons"], [])
        self.assertEqual(r["missing"], [2024, 2025])


if __name__ == "__main__":
    unittest.main()
