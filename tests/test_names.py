"""The name the app shows (Name to show, else the nickname, else Yahoo's) and league_snapshot.json, the copy of
the league's numbers with merges and names applied."""

import json
import os
import tempfile
import unittest

import support
import yff
import yff_app
import yff_stats as S


class ShownName(unittest.TestCase):
    def test_order(self):
        self.assertEqual(S.shown_name({"display_name": "Big D", "nickname": "Goblin"}), "Big D")
        self.assertEqual(S.shown_name({"display_name": "  ", "nickname": "Goblin"}), "Goblin")
        self.assertIsNone(S.shown_name({"display_name": "", "nickname": ""}))
        self.assertIsNone(S.shown_name(None))

    def test_nickname_shows_everywhere(self):
        h = support.history()
        lg = support.stats()
        pid = h["people"][0]["id"]
        lore = {"managers": {pid: {"nickname": "The Goblin"}}}
        self.assertEqual(S.LeagueStats(h, support.LEAGUE, lore).name(pid), "The Goblin")
        out = yff_app._with_lore_names(json.loads(json.dumps(h)), lore)
        p = next(x for x in out["people"] if x["id"] == pid)
        self.assertEqual(p["name"], "The Goblin")
        self.assertEqual(p["yahoo_name"], lg.people[pid]["name"])
        lore["managers"][pid]["display_name"] = "Big D"
        self.assertEqual(S.LeagueStats(h, support.LEAGUE, lore).name(pid), "Big D")


class MergedLore(unittest.TestCase):
    def test_details_follow_the_merge(self):
        lore = {"managers": {"team:a": {"nickname": "Brian", "bits": ["still mad about 2018"], "dont_mention": ["x"]},
                             "team:b": {"nickname": "Brian", "bits": ["drafts kickers early"]},
                             "team:c": {"favorite_team": "Jets", "bits": ["still mad about 2018"]},
                             "nick:z": {"nickname": "Zed"}}}
        out = yff_app.fold_merged_lore(lore, {"team:a": "team:c", "team:b": "team:a"})
        m = out["managers"]["team:c"]
        self.assertEqual(m["nickname"], "Brian")
        self.assertEqual(m["favorite_team"], "Jets")
        self.assertEqual(m["bits"], ["still mad about 2018", "drafts kickers early"])
        self.assertEqual(m["dont_mention"], ["x"])
        self.assertEqual(out["managers"]["nick:z"], {"nickname": "Zed"})
        self.assertEqual(lore["managers"]["team:c"], {"favorite_team": "Jets", "bits": ["still mad about 2018"]})  # input untouched

    def test_merged_manager_shows_the_nickname(self):
        h = support.history()
        ppl = h["people"]
        a, b = ppl[0]["id"], ppl[1]["id"]
        out = yff_app.fold_merged_lore({"managers": {a: {"nickname": "Brian"}}}, {a: b})
        self.assertEqual(S.LeagueStats(h, support.LEAGUE, out).name(b), "Brian")


class ReportRows(unittest.TestCase):
    def test_yahoo_rows_use_the_shown_name(self):
        support.history()
        lore = yff_app.load_lore()
        want = {pid: S.shown_name(m) for pid, m in (lore.get("managers") or {}).items() if S.shown_name(m)}
        self.assertTrue(want)
        out = yff_app.run_command("teams", league=support.LEAGUE)
        shown = {r["manager"] for r in out["rows"]}
        self.assertTrue(set(want.values()) & shown, shown)


class Snapshot(unittest.TestCase):
    def test_writes_merged_history_and_names_without_secrets(self):
        h = support.history()
        pid = h["people"][0]["id"]
        cfg = yff.load_config()
        cfg.update({"client_secret": "SECRET-x", "refresh_token": "TOKEN-x"})
        yff.save_config(cfg)
        old = yff_app.SNAPSHOT
        yff_app.SNAPSHOT = os.path.join(tempfile.mkdtemp(), "league_snapshot.json")
        try:
            lore = {"managers": {pid: {"nickname": "The Goblin", "bits": ["joke"], "dont_mention": ["x"]}},
                    "money": {"seasons": {"2026": {"buy_in": 100}}}, "co_champions": {"2023": pid}}
            yff_app.write_snapshot(support.LEAGUE, h, lore)
            with open(yff_app.SNAPSHOT, encoding="utf-8") as f:
                raw = f.read()
            d = json.loads(raw)
            self.assertEqual(d["names"][pid], "The Goblin")
            self.assertEqual(d["co_champions"], {"2023": pid})
            self.assertEqual(len(d["history"]["games"]), len(h["games"]))
            self.assertEqual(d["running_jokes"], {pid: {"bits": ["joke"], "dont_mention": ["x"]}})   # asked for: readable
            for bad in ("SECRET-x", "TOKEN-x", "buy_in"):
                self.assertNotIn(bad, raw)
            before = os.path.getmtime(yff_app.SNAPSHOT)
            yff_app.write_snapshot(support.LEAGUE, h, lore)   # unchanged: not rewritten
            self.assertEqual(os.path.getmtime(yff_app.SNAPSHOT), before)
        finally:
            yff_app.SNAPSHOT = old
            for k in ("client_secret", "refresh_token"):
                cfg.pop(k, None)
            yff.save_config(cfg)


if __name__ == "__main__":
    unittest.main()
