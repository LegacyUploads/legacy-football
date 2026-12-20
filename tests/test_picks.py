"""Traded draft picks from Yahoo's trades, checked against the drafts (yff_picks), and how they change keepers."""

import unittest

import yff
import yff_keepers as K
import yff_rosters

TEAMS = ("amy", "bob", "cat", "dan")


def P(pid, name, pos="RB", pts=10.0, game="400", keeper=None):
    p = {"key": f"{game}.p.{pid}", "name": name, "pos": pos, "slot": pos, "pts": pts}
    if keeper is not None:
        p["keeper"] = keeper
    return p


class Rosters:
    def __init__(self):
        self.x, self.rosters = {}, {}

    def extra(self, lk, field):
        return self.x.get((lk, field))

    def weeks(self, lk):
        return sorted(self.rosters.get(lk, {}))

    def week(self, lk, w):
        return self.rosters.get(lk, {}).get(w, {})


class League:
    def __init__(self, years):
        self.h = {"seasons": [{"season": str(y), "league_key": f"{y}.l.1", "num_teams": 4, "reg_weeks": 13} for y in years],
                  "people": [{"id": m, "teams": [{"season": str(y), "team_key": self.tk(y, m)} for y in years]} for m in TEAMS]}
        self.rosters = Rosters()

    @staticmethod
    def tk(y, m):
        return f"{y}.l.1.t.{TEAMS.index(m) + 1}"

    def name(self, pid):
        return pid.title()

    def draft(self, y, rounds, taken=None, players=None):
        """A snake draft; `taken` = {(original manager, round): who made the pick}."""
        taken, players, d = taken or {}, players or {}, []
        for r in range(1, rounds + 1):
            order = TEAMS if r % 2 else TEAMS[::-1]
            for m in order:
                by = taken.get((m, r), m)
                d.append({"pick": len(d) + 1, "round": r, "team_key": self.tk(y, by),
                          "player_key": f"{y}.p.{players.get((m, r), 1000 + len(d))}"})
        self.rosters.x[(f"{y}.l.1", "draft")] = d

    def trades(self, y, *picks):
        """picks: (from, to, original, round[, ts])"""
        self.rosters.x[(f"{y}.l.1", "trades")] = [{"ts": 1700000000 + i, "players": [], "picks": [
            {"from": self.tk(y, f), "to": self.tk(y, t), "orig": self.tk(y, o), "round": r}]} for i, (f, t, o, r) in enumerate(picks)]

    def roster(self, y, week, m, players):
        self.rosters.rosters.setdefault(f"{y}.l.1", {}).setdefault(week, {})[self.tk(y, m)] = players


def base():
    lg = League([2024, 2025])
    lg.draft(2024, 3, players={("amy", 2): 11, ("cat", 3): 33})
    lg.trades(2024, ("amy", "bob", "amy", 2))                    # Amy's 2025 2nd goes to Bob
    lg.draft(2025, 3, taken={("amy", 2): "bob"}, players={("amy", 2): 77, ("amy", 1): 11, ("cat", 3): 33})
    lg.trades(2025, ("cat", "dan", "cat", 3))                    # Cat's 2026 3rd goes to Dan
    for m in TEAMS:
        lg.roster(2025, 1, m, [P(11, "Ace", keeper=True)] if m == "amy" else [P(50 + TEAMS.index(m), f"P{m}", keeper=False)])
    lg.roster(2025, 1, "bob", [P(77, "Rookie", "WR", keeper=False)])
    for m in TEAMS:
        lg.roster(2025, 16, m, [P(33, "Cee", "WR", pts=90)] if m == "cat" else [])
    return lg


class TradedPicks(unittest.TestCase):
    def test_matching_trades_and_draft(self):
        lg = base()
        r = K.Keepers(lg, lg.rosters).build(since=2025)
        self.assertEqual([p["text"] for p in r["problems"]], [])
        mv = r["picks"]["moves"]
        self.assertEqual([(m["draft"], m["orig"], m["round"], m["to"]) for m in mv], [(2026, "cat", 3, "dan"), (2025, "amy", 2, "bob")])
        used = [m for m in mv if m["draft"] == 2025][0]
        self.assertEqual((used["used_by"], used["used_on"]), ("bob", "Rookie"))
        nxt = {m["manager"]: m for m in r["picks"]["next"]["managers"]}
        self.assertEqual(r["picks"]["next"]["season"], 2026)
        self.assertEqual(nxt["dan"]["extra"], [{"round": 3, "orig": "cat"}])
        self.assertEqual(nxt["cat"]["away"], [{"round": 3, "to": "dan"}])
        self.assertEqual((nxt["dan"]["picks"], nxt["cat"]["picks"]), (4, 2))

    def test_keeper_note_names_the_traded_pick(self):
        lg = base()
        r = K.Keepers(lg, lg.rosters).build(since=2025)
        ace = r["seasons"][0]["keepers"][0]
        self.assertEqual((ace["round"], ace["cost"], ace["problem"]), (1, 2, ""))
        self.assertEqual(ace["note"], "his 2nd was traded to Bob, so he used a 1st")

    def test_options_use_the_next_pick_the_team_still_has(self):
        lg = base()
        r = K.Keepers(lg, lg.rosters).build(since=2025)
        self.assertTrue(r["options"]["picks_known"])
        cee = [p for m in r["options"]["managers"] if m["manager"] == "cat" for p in m["players"]][0]
        self.assertEqual((cee["cost"], cee["uses"]), (3, 2))
        self.assertEqual(cee["uses_why"], "his 3rd belongs to Dan, so he'd use a 2nd")

    def test_mismatches_are_problems(self):
        lg = base()
        # the draft shows Cat in Dan's 3rd with no trade, and Bob never used Amy's 2nd (Amy did)
        lg.draft(2025, 3, taken={("dan", 3): "cat"}, players={("amy", 1): 11})
        texts = [p["text"] for p in K.Keepers(lg, lg.rosters).build(since=2025)["problems"]]
        self.assertIn("Yahoo's trades gave Bob Amy's 2nd for the 2025 draft, but Amy made that pick.", texts)
        self.assertIn("Cat picked in Dan's 3rd-round spot in the 2025 draft, but no saved 2024 trade sent him that pick.", texts)

    def test_a_pick_traded_by_someone_who_did_not_have_it(self):
        lg = base()
        lg.trades(2025, ("cat", "dan", "cat", 3), ("cat", "bob", "cat", 3))
        texts = [p["text"] for p in K.Keepers(lg, lg.rosters).build(since=2025)["problems"]]
        self.assertTrue(any("Yahoo shows Cat trading Cat's 2026 3rd to Bob" in t and "Dan had that pick" in t for t in texts), texts)

    def test_missing_trades_are_asked_for(self):
        lg = base()
        del lg.rosters.x[("2025.l.1", "trades")]
        r = K.Keepers(lg, lg.rosters).build(since=2025)
        self.assertEqual(r["picks"]["needs_trades"], [2025])
        self.assertIsNone(r["picks"]["next"])
        self.assertFalse(r["options"]["picks_known"])
        self.assertIn("Traded picks for the 2026 draft (2025's trades) aren't saved yet. Click Get keeper data from Yahoo.",
                      [p["text"] for p in r["problems"]])

    def test_two_keepers_in_one_round(self):
        lg = base()
        lg.trades(2024)                                                # no pick trades this time
        lg.draft(2024, 3, players={("amy", 2): 11, ("bob", 2): 12})   # Two was a 2nd too (Bob's), traded to Amy
        lg.draft(2025, 3, players={("amy", 2): 11, ("amy", 1): 12})
        lg.roster(2025, 1, "amy", [P(11, "Ace", keeper=True), P(12, "Two", keeper=True)])
        r = K.Keepers(lg, lg.rosters).build(since=2025)
        notes = {k["player"]: k["note"] for k in r["seasons"][0]["keepers"]}
        self.assertEqual(notes["Two"], "his other keeper took the 2nd, so he used a 1st")

    def test_moved_up_keeper_counts_down_from_where_he_went(self):
        # Bowers: a 10th doubled up with Achane's 10th, moved to a 9th, so the next year he costs an 8th
        lg = League([2024, 2025, 2026])
        lg.trades(2024); lg.trades(2025); lg.trades(2026)
        lg.draft(2024, 10, players={("amy", 10): 11, ("bob", 10): 12})          # Bowers (11) Amy's, Achane (12) traded to her
        lg.draft(2025, 10, players={("amy", 10): 12, ("amy", 9): 11})
        lg.draft(2026, 10, players={("amy", 9): 12, ("amy", 8): 11})
        lg.roster(2025, 1, "amy", [P(11, "Bowers", keeper=True), P(12, "Achane", keeper=True)])
        lg.roster(2026, 1, "amy", [P(11, "Bowers", keeper=True), P(12, "Achane", keeper=True)])
        lg.roster(2026, 16, "amy", [P(11, "Bowers"), P(12, "Achane")])
        r = K.Keepers(lg, lg.rosters).build(since=2025)
        by = {(s["season"], k["player"]): k for s in r["seasons"] for k in s["keepers"]}
        self.assertEqual((by[(2025, "Bowers")]["round"], by[(2025, "Bowers")]["cost"]), (9, 10))
        self.assertEqual((by[(2026, "Bowers")]["round"], by[(2026, "Bowers")]["cost"], by[(2026, "Bowers")]["note"]), (8, 8, ""))
        self.assertEqual(by[(2026, "Achane")]["cost"], 9)
        opt = {p["player"]: p for m in r["options"]["managers"] if m["manager"] == "amy" for p in m["players"]}
        self.assertEqual((opt["Bowers"]["cost"], opt["Achane"]["cost"]), (7, 8))

    def test_put_in_too_early_keeps_counting_from_his_cost(self):
        # Bucky: cost a 14th but entered in the 13th for no reason, then a 12th: his 3rd year still costs a 12th
        lg = League([2024, 2025, 2026])
        lg.trades(2024); lg.trades(2025); lg.trades(2026)
        lg.draft(2024, 14, players={("amy", 14): 11})
        lg.draft(2025, 14, players={("amy", 13): 11})
        lg.draft(2026, 14, players={("amy", 12): 11})
        lg.roster(2025, 1, "amy", [P(11, "Bucky", keeper=True)]); lg.roster(2026, 1, "amy", [P(11, "Bucky", keeper=True)])
        lg.roster(2026, 16, "amy", [P(11, "Bucky")])
        r = K.Keepers(lg, lg.rosters).build(since=2025)
        by = {(s["season"], k["player"]): k for s in r["seasons"] for k in s["keepers"]}
        self.assertIn("earlier than he had to", by[(2025, "Bucky")]["note"])
        self.assertEqual(by[(2026, "Bucky")]["cost"], 13)
        opt = {p["player"]: p for m in r["options"]["managers"] if m["manager"] == "amy" for p in m["players"]}
        self.assertEqual(opt["Bucky"]["cost"], 12)

    def test_failed_download_shows_why(self):
        lg = base()
        del lg.rosters.x[("2025.l.1", "trades")]
        lg.rosters.x[("2025.l.1", "trades_error")] = "Yahoo API 500 (no)"
        texts = [p["text"] for p in K.Keepers(lg, lg.rosters).build(since=2025)["problems"]]
        self.assertIn("Traded picks for the 2026 draft (2025's trades) aren't saved yet. The last try failed: Yahoo API 500 (no)", texts)

    def test_several_picks_in_one_trade(self):
        # Yahoo sends a trade with two or more picks (and two or more players) as one list, not a collection
        raw = {"league": [{"league_key": "1"}, {"transactions": {"0": {"transaction": [
            {"type": "trade", "status": "successful", "timestamp": "1763100000"},
            {"picks": [{"pick": {"source_team_key": "a", "destination_team_key": "b", "original_team_key": "a", "round": "3"}},
                       {"pick": {"source_team_key": "b", "destination_team_key": "a", "original_team_key": "b", "round": "4"}}]},
            {"players": [{"player": [[{"player_key": "p.1"}, {"name": {"full": "One"}}], {"transaction_data": {"source_team_key": "a", "destination_team_key": "b"}}]},
                         {"player": [[{"player_key": "p.2"}, {"name": {"full": "Two"}}], {"transaction_data": {"source_team_key": "b", "destination_team_key": "a"}}]}]}]},
            "count": 1}}]}
        out = yff_rosters.parse_trades(yff.norm(raw))
        self.assertNotIn("bad", out[0])
        self.assertEqual([(x["round"], x["from"], x["to"]) for x in out[0]["picks"]], [(3, "a", "b"), (4, "b", "a")])
        self.assertEqual([x["name"] for x in out[0]["players"]], ["One", "Two"])

    def test_unreadable_trade_is_a_problem(self):
        raw = {"league": [{"league_key": "1"}, {"transactions": {"0": {"transaction": [
            {"type": "trade", "status": "successful", "timestamp": "1760000000"}, {"picks": "weird"}]}, "count": 1}}]}
        out = yff_rosters.parse_trades(yff.norm(raw))
        self.assertEqual(out[0]["picks"], [])
        self.assertIn("picks", out[0]["keys"])

    def test_unreadable_draft_order(self):
        lg = base()
        d = lg.rosters.x[("2025.l.1", "draft")]
        for p in d:
            p["team_key"] = lg.tk(2025, TEAMS[[0, 0, 1, 3, 2, 2, 1, 3, 0, 1, 3, 2][p["pick"] - 1]])
        texts = [p["text"] for p in K.Keepers(lg, lg.rosters).build(since=2025)["problems"]]
        self.assertIn("The 2025 draft results don't fit one draft order, so its traded picks can't be checked.", texts)


class ParseTrades(unittest.TestCase):
    def test_yahoo_json(self):
        raw = {"league": [{"league_key": "470.l.1"}, {"transactions": {"0": {"transaction": [
            {"type": "trade", "status": "successful", "timestamp": "1760000000", "trader_team_key": "470.l.1.t.1", "tradee_team_key": "470.l.1.t.2"},
            {"picks": {"0": {"pick": {"source_team_key": "470.l.1.t.1", "destination_team_key": "470.l.1.t.2",
                                      "original_team_key": "470.l.1.t.3", "round": "5"}}, "count": 1}},
            {"players": {"0": {"player": [[{"player_key": "470.p.9"}, {"name": {"full": "Watson"}}],
                                          {"transaction_data": [{"type": "trade", "source_team_key": "470.l.1.t.2", "destination_team_key": "470.l.1.t.1"}]}]},
                         "count": 1}}]},
            "1": {"transaction": [{"type": "trade", "status": "vetoed", "timestamp": "1"}]}, "count": 2}}]}
        out = yff_rosters.parse_trades(yff.norm(raw))
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["picks"], [{"round": 5, "from": "470.l.1.t.1", "to": "470.l.1.t.2", "orig": "470.l.1.t.3"}])
        self.assertEqual(out[0]["players"][0]["name"], "Watson")
        self.assertEqual(out[0]["ts"], 1760000000)


if __name__ == "__main__":
    unittest.main()
