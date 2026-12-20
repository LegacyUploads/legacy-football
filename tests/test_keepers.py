"""Keepers from Yahoo's own marks, checked against Legacy's rules; nothing guessed (yff_keepers)."""

import unittest

import yff_keepers as K


def P(pid, name, pos="RB", slot="RB", pts=10.0, game="400", keeper=None):
    p = {"key": f"{game}.p.{pid}", "name": name, "pos": pos, "slot": slot, "pts": pts}
    if keeper is not None:
        p["keeper"] = keeper
    return p


class FakeRosters:
    def __init__(self):
        self.drafts, self.rosters = {}, {}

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
        d = self.rosters.drafts.setdefault(f"{y}.l.1", [])
        d.append({"pick": len(d) + 1, "round": rnd, "team_key": f"{y}.l.1.t.{team}", "player_key": f"{y}.p.{pid}"})

    def roster(self, y, week, team, players):
        self.rosters.rosters.setdefault(f"{y}.l.1", {}).setdefault(week, {})[f"{y}.l.1.t.{team}"] = players


def league():
    lg = FakeLeague([2021, 2022, 2023, 2024, 2025])
    # 2021 (before keepers): Amy drafts Ace in the 5th and Top in the 1st; Waivo is a pickup
    lg.pick(2021, 1, 5, 1); lg.pick(2021, 1, 1, 2); lg.pick(2021, 2, 3, 7)
    lg.roster(2021, 1, 1, [P(1, "Ace"), P(2, "Top")]); lg.roster(2021, 1, 2, [P(7, "Bee")])
    # 2022 (first keeper season): Amy keeps Ace (5th) and Top (1st); Bob keeps Waivo (undrafted: 10th) and Bee (3rd)
    lg.pick(2022, 1, 1, 2); lg.pick(2022, 1, 5, 1); lg.pick(2022, 2, 10, 3); lg.pick(2022, 2, 3, 7); lg.pick(2022, 1, 2, 8)
    for w in (1, 2):
        lg.roster(2022, w, 1, [P(1, "Ace", pts=15, keeper=True), P(2, "Top", pts=20, keeper=True), P(8, "Chase", "WR", keeper=False)])
        lg.roster(2022, w, 2, [P(3, "Waivo", "WR", "BN", pts=8, keeper=True), P(7, "Bee", keeper=True)])
    # 2023: Amy keeps Ace (4th) and Top again (a 1st-rounder twice: a problem); Bob keeps Waivo in an 11th (later than his 9th)
    lg.pick(2023, 1, 4, 1); lg.pick(2023, 1, 1, 2); lg.pick(2023, 2, 11, 3)
    lg.roster(2023, 1, 1, [P(1, "Ace", keeper=True), P(2, "Top", keeper=True)])
    lg.roster(2023, 1, 2, [P(3, "Waivo", "WR", keeper=True)])
    # 2024: Amy keeps Ace a third year (3rd) using a 2nd (fine: earlier); Bob's marks say nobody
    lg.pick(2024, 1, 2, 1)
    lg.roster(2024, 1, 1, [P(1, "Ace", keeper=True), P(9, "Newbie", "TE", keeper=False)])
    lg.roster(2024, 1, 2, [P(3, "Waivo", "WR", keeper=False)])
    lg.roster(2024, 16, 1, [P(1, "Ace"), P(9, "Newbie", "TE")]); lg.roster(2024, 16, 2, [P(3, "Waivo", "WR")])
    lg.pick(2024, 1, 12, 9)
    # 2025: rosters saved before keeper marks existed: no marks
    lg.pick(2025, 1, 1, 1)
    lg.roster(2025, 1, 1, [P(1, "Ace")]); lg.roster(2025, 1, 2, [])
    return lg


class KeeperRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lg = league()
        cls.r = K.Keepers(lg, lg.rosters).build(since=2022)
        cls.by = {s["season"]: {(k["manager"], k["player"]): k for k in s["keepers"]} for s in cls.r["seasons"]}
        cls.probs = [p["text"] for p in cls.r["problems"]]

    def test_nothing_before_the_first_keeper_season(self):
        self.assertEqual([s["season"] for s in self.r["seasons"]], [2022, 2023, 2024, 2025])

    def test_only_yahoos_marks_count(self):
        self.assertNotIn(("amy", "Chase"), self.by[2022])      # drafted again, not marked: not a keeper
        self.assertEqual(set(self.by[2022]), {("amy", "Ace"), ("amy", "Top"), ("bob", "Waivo"), ("bob", "Bee")})

    def test_costs(self):
        k = self.by[2022][("amy", "Ace")]
        self.assertEqual((k["round"], k["cost"], k["year"], k["pts"]), (5, 5, 1, 30.0))
        self.assertEqual(self.by[2022][("bob", "Waivo")]["cost"], 10)        # undrafted pickup
        self.assertEqual((self.by[2023][("amy", "Ace")]["cost"], self.by[2023][("amy", "Ace")]["year"]), (4, 2))
        k = self.by[2024][("amy", "Ace")]
        self.assertEqual((k["round"], k["cost"], k["year"]), (2, 3, 3))
        self.assertIn("3rd was traded", k["note"])   # no 3rd of hers in that draft
        self.assertEqual(k["problem"], "")

    def test_rule_breaks_are_problems(self):
        self.assertTrue(any("a 1st-rounder, a second time in 2023" in t for t in self.probs), self.probs)
        self.assertTrue(any("Waivo in the 11th in 2023" in t and "9th or earlier" in t for t in self.probs), self.probs)
        self.assertTrue(self.by[2023][("bob", "Waivo")]["problem"])

    def test_missing_keepers_and_missing_marks_are_problems(self):
        self.assertFalse(any("Bob in 2024" in t for t in self.probs))    # keeping nobody is allowed
        s24 = next(s for s in self.r["seasons"] if s["season"] == 2024)
        self.assertEqual((s24["kept_none"], s24["kept_one"]), (["bob"], ["amy"]))
        self.assertTrue(any("keeper marks for 2025 aren't saved" in t for t in self.probs))
        lg = league()
        lg.rosters.extra = lambda lk, f: (lg.rosters.drafts.get(lk) if f == "draft" else 1 if f == "keepers_checked" else None)
        r = K.Keepers(lg, lg.rosters).build(since=2025)
        self.assertIn("change Keepers started in (top right) to 2026", r["problems"][0]["text"])
        self.assertEqual(self.r["needs_marks"], [2025])
        self.assertIsNone(self.r["options"])      # next year's options need the latest season's marks

    def test_options_when_the_latest_season_is_marked(self):
        lg = league()
        lg.h["seasons"] = lg.h["seasons"][:-1]   # drop 2025
        o = K.Keepers(lg, lg.rosters).build(since=2022)["options"]
        self.assertEqual(o["for_season"], 2025)
        amy = {p["player"]: p for m in o["managers"] if m["manager"] == "amy" for p in m["players"]}
        self.assertFalse(amy["Ace"]["eligible"])
        self.assertEqual(amy["Newbie"]["cost"], 12)

    def test_no_first_season_set_shows_nothing(self):
        lg = league()
        r = K.Keepers(lg, lg.rosters).build()
        self.assertEqual(r["seasons"], [])
        self.assertIsNone(r["since"])

    def test_undrafted_cost_by_season(self):
        self.assertEqual((K.undrafted_round(2024), K.undrafted_round(2025), K.undrafted_round(2030)), (7, 10, 10))
        lg = FakeLeague([2023, 2024, 2025])
        lg.pick(2023, 1, 3, 70)
        lg.roster(2023, 1, 1, [P(70, "Bee")])
        lg.pick(2024, 1, 7, 71)                                      # Kyren: undrafted in 2023, kept in a 7th
        lg.roster(2024, 1, 1, [P(71, "Kyren", keeper=True)]); lg.roster(2024, 1, 2, [])
        lg.pick(2025, 1, 6, 71)                                      # then a 6th
        lg.roster(2025, 1, 1, [P(71, "Kyren", keeper=True)]); lg.roster(2025, 1, 2, [])
        r = K.Keepers(lg, lg.rosters).build(since=2024)
        got = [(k["round"], k["cost"], k["note"]) for s in r["seasons"] for k in s["keepers"]]
        self.assertEqual(got, [(7, 7, ""), (6, 6, "")])

    def test_keeper_years_follow_a_trade(self):
        # Drake: drafted 5th by Amy, kept by Amy (5th), traded to Bob, kept by Bob (4th), then (3rd): his 3rd year
        lg = FakeLeague([2023, 2024, 2025, 2026])
        lg.pick(2023, 1, 5, 80); lg.roster(2023, 1, 1, [P(80, "Drake", "WR")])
        lg.pick(2024, 1, 5, 80); lg.roster(2024, 1, 1, [P(80, "Drake", "WR", keeper=True)]); lg.roster(2024, 1, 2, [])
        lg.pick(2025, 2, 4, 80); lg.roster(2025, 1, 2, [P(80, "Drake", "WR", keeper=True)]); lg.roster(2025, 1, 1, [])
        lg.pick(2026, 2, 3, 80); lg.roster(2026, 1, 2, [P(80, "Drake", "WR", keeper=True)]); lg.roster(2026, 1, 1, [])
        lg.roster(2026, 16, 2, [P(80, "Drake", "WR")]); lg.roster(2026, 16, 1, [])
        r = K.Keepers(lg, lg.rosters).build(since=2024)
        got = [(s["season"], k["manager"], k["round"], k["cost"], k["year"], k["note"]) for s in r["seasons"] for k in s["keepers"]]
        self.assertEqual(got, [(2024, "amy", 5, 5, 1, ""), (2025, "bob", 4, 4, 2, ""), (2026, "bob", 3, 3, 3, "")])
        bob = {p["player"]: p for m in r["options"]["managers"] if m["manager"] == "bob" for p in m["players"]}
        self.assertFalse(bob["Drake"]["eligible"])
        self.assertEqual(bob["Drake"]["years_kept"], 3)

    def test_options_list_everyone_with_full_season_points(self):
        lg = FakeLeague([2025, 2026])
        lg.pick(2025, 1, 1, 1); lg.roster(2025, 1, 1, [P(1, "Ace", keeper=False)]); lg.roster(2025, 1, 2, [])
        lg.pick(2026, 2, 4, 60)
        lg.roster(2026, 1, 1, [P(90, "Kicker", "K", pts=5)]); lg.roster(2026, 1, 2, [P(60, "Watson", "WR", pts=30, keeper=True)])
        for w in (2, 3):   # Watson traded to Amy after week 1
            lg.roster(2026, w, 2, []); lg.roster(2026, w, 1, [P(90, "Kicker", "K", pts=5), P(60, "Watson", "WR", pts=10)])
        r = K.Keepers(lg, lg.rosters).build(since=2026)
        amy = {p["player"]: p for m in r["options"]["managers"] if m["manager"] == "amy" for p in m["players"]}
        self.assertEqual((amy["Watson"]["pts"], amy["Watson"]["pts_season"]), (20.0, 50.0))
        self.assertEqual([p["player"] for m in r["options"]["managers"] if m["manager"] == "amy" for p in m["players"]], ["Watson", "Kicker"])

    def test_roster_parse_reads_the_mark(self):
        import yff_rosters as R
        self.assertTrue(R.keeper_flag({"is_keeper": {"status": "1", "cost": "7", "kept": True}}))
        self.assertFalse(R.keeper_flag({"is_keeper": {"status": False, "cost": False, "kept": False}}))
        self.assertIsNone(R.keeper_flag({"name": "x"}))
        self.assertTrue(R.keeper_flag({"is_keeper": "1"}))


if __name__ == "__main__":
    unittest.main()
