"""Split championships (lore co_champions): validation and per-season merge, both champions counted everywhere,
the shared Belt and its handoff, and the Weekly naming both. The Plate is unaffected."""

import json
import unittest

import support
import yff
import yff_app
import yff_lore
import yff_stats as S
import yff_weekly as W

YEAR = 2023


class SplitTitle(unittest.TestCase):
    def setUp(self):
        support.demo_on()
        self.path = yff_app.lore_path()
        yff_app.load_lore()
        with open(self.path) as f:
            self.saved = f.read()
        lg = support.stats()
        self.champ = lg.season(YEAR).champion()
        self.runner = next(p for p, r in lg.season(YEAR).yahoo_rank.items() if r == 2)
        self.plate_before = lg.plate_losers()

    def tearDown(self):
        with open(self.path, "w") as f:
            f.write(self.saved)
        yff_app._LORE.update(path=None, mtime=None)

    def split(self, pid=None):
        support.api("/api/lore/save", patch={"co_champions": {str(YEAR): pid or self.runner}})
        return support.stats()

    # ---- validation and merge
    def test_rejects_bad_co_champions(self):
        lg = support.stats()
        latest = lg.latest_year()
        self.assertFalse(lg.season(latest).finished)
        bad = [{"co_champions": []}, {"co_champions": {"23": self.runner}}, {"co_champions": {"1999": self.runner}},
               {"co_champions": {str(latest): next(iter(lg.season(latest).pids))}},  # not finished
               {"co_champions": {str(YEAR): "nobody"}}, {"co_champions": {str(YEAR): self.champ}},  # already champion
               {"co_champions": {str(YEAR): 5}}]
        outsider = next((p for p in lg.people for y in lg.years if lg.season(y).finished and p not in lg.season(y).pids), None)
        if outsider:
            year = next(y for y in lg.years if lg.season(y).finished and outsider not in lg.season(y).pids)
            bad.append({"co_champions": {str(year): outsider}})  # no team that season
        for patch in bad:
            with self.assertRaises(yff.YffError, msg=patch) as cm:
                support.api("/api/lore/save", patch=patch)
            self.assertTrue(str(cm.exception))
        with open(self.path) as f:
            self.assertEqual(f.read(), self.saved)

    def test_merge_per_season_and_null_removes(self):
        out = support.api("/api/lore/save", patch={"co_champions": {str(YEAR): self.runner}})
        self.assertEqual(out["co_champions"], {str(YEAR): self.runner})
        other = YEAR - 1
        ru2 = next(p for p, r in support.stats().season(other).yahoo_rank.items() if r == 2)
        out = support.api("/api/lore/save", patch={"co_champions": {str(other): ru2}})
        self.assertEqual(out["co_champions"], {str(YEAR): self.runner, str(other): ru2})
        out = support.api("/api/lore/save", patch={"co_champions": {str(YEAR): None, str(other): None}})
        self.assertEqual(out["co_champions"], {})
        with open(self.path) as f:
            self.assertNotIn("co_champions", json.load(f))
        self.assertEqual(support.stats().title_holders(YEAR), [self.champ])
        self.assertEqual(yff_lore.merge({"co_champions": {"2019": "A"}}, {"co_champions": {"2020": "B"}})["co_champions"],
                         {"2019": "A", "2020": "B"})

    # ---- both are champions everywhere
    def test_both_count_as_champions(self):
        before = {t["pid"]: t["titles"] for t in S.trophies(support.stats())["titles_by_manager"]}
        lg = self.split()
        self.assertEqual(lg.title_holders(YEAR), [self.champ, self.runner])
        tr = support.api("/api/trophies")
        row = next(c for c in tr["champions"] if c["season"] == YEAR)
        self.assertEqual((row["pid"], row["co_champion"], row["runner_up"]), (self.champ, self.runner, self.runner))
        self.assertTrue(all("co_champion" in c for c in tr["champions"]))
        after = {t["pid"]: t["titles"] for t in tr["titles_by_manager"]}
        self.assertEqual(after[self.runner], before.get(self.runner, 0) + 1)
        self.assertEqual(after[self.champ], before[self.champ])
        m = support.api("/api/manager", pid=self.runner)
        self.assertEqual(m["kpis"]["titles"], after[self.runner])
        self.assertIn({"season": YEAR, "name": "Co-champion"}, [{"season": t["season"], "name": t["name"]} for t in m["trophies"]])
        fin = next(f for f in m["finishes"] if f["season"] == YEAR)
        self.assertTrue(fin["champion"] and fin["co_champion"])
        self.assertEqual(next(s for s in m["seasons_table"] if s["season"] == YEAR)["playoffs"], "Co-champion")
        self.assertTrue(any(b["id"] == "champion" for b in m["badges"]))
        mgrs = {x["pid"]: x for x in support.api("/api/managers")}
        self.assertEqual(mgrs[self.runner]["titles"], after[self.runner])
        hist = support.api("/api/history")
        self.assertEqual(hist["co_champions"], {str(YEAR): self.runner})
        self.assertEqual(lg.plate_losers(), self.plate_before)  # the Plate is unaffected

    # ---- the shared Belt
    def test_shared_belt_and_handoff(self):
        lg = self.split()
        hist = {h["season"]: h for h in lg.belt_history()}
        self.assertEqual((hist[YEAR]["pid"], hist[YEAR]["co_pid"]), (self.champ, self.runner))
        self.assertEqual((hist[YEAR + 1]["from"], hist[YEAR + 1]["from_co"]), (self.champ, self.runner))
        held = lg.belt_as_of(YEAR + 1, 3)
        self.assertEqual((held["holder"], held["co_holder"]), (self.champ, self.runner))
        self.assertIsNone(lg.belt_as_of(YEAR + 2, 3)["co_holder"])
        for p in (self.champ, self.runner):
            self.assertIn({"title": YEAR, "through": YEAR + 1}, support.api("/api/manager", pid=p)["belt_years"])
        tr = support.api("/api/trophies")["belt"]
        self.assertEqual(next(h for h in tr["history"] if h["season"] == YEAR)["co_pid"], self.runner)

    # ---- the Weekly
    def test_recap_and_ceremony_name_both(self):
        lg = self.split()
        sv = lg.season(YEAR)
        a, c = lg.name(self.champ), lg.name(self.runner)
        for tone in W.TONES:
            r = W.build_weekly(lg, YEAR, sv.title_week(), tone)
            self.assertTrue(r["facts_check"]["ok"], (tone, r["facts_check"]))
            self.assertIn("split", r["headline"].lower(), tone)
            bc = r["belt_ceremony"]
            self.assertEqual((bc["pid"], bc["co_pid"]), (self.champ, self.runner))
            self.assertIn(a, bc["text"])
            self.assertIn(c, bc["text"])
            self.assertLessEqual(len(bc["text"].split()), 80)
            facts = {m["pid"]: {f["kind"] for f in m["facts"] if f["used"]} for m in r["managers"]}
            self.assertIn("co_champion", facts[self.runner], tone)
            self.assertIn("champion_split", facts[self.champ], tone)
            self.assertNotIn("Sacko", json.dumps(W.public(r)))
        nxt = W.build_weekly(lg, YEAR + 1, 1, "broadcast")
        bh = {m["pid"] for m in nxt["managers"] if any(f["type"] == "belt" and f["used"] for f in m["facts"])}
        self.assertEqual(bh, {self.champ, self.runner})
        nt = lg.season(YEAR + 1)
        hand = W.build_weekly(lg, YEAR + 1, nt.title_week(), "broadcast")["belt_ceremony"]
        self.assertEqual((hand["from"], hand["from_co"]), (self.champ, self.runner))


if __name__ == "__main__":
    unittest.main()
