"""The Weekly: award rules, paragraph rules (length, facts check, variety, tone), determinism, lore."""

import json
import os
import re
import unittest
from collections import Counter

import support  # noqa: F401
import yff_stats as S
import yff_weekly as W

SAMPLE = [(2026, w) for w in range(1, 14)] + [(2025, w) for w in (1, 7, 14, 15, 16, 17)] + [(2017, w) for w in (2, 15, 16)]


class Weekly(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lg = support.ensure_rosters()
        cls.out = {(yr, w, tone): W.build_weekly(cls.lg, yr, w, tone) for yr, w in SAMPLE for tone in W.TONES}

    def test_awards_valid(self):
        for (yr, w, tone), r in self.out.items():
            sv = self.lg.season(yr)
            sc = sv.score[w]
            ids = [a["id"] for a in r["awards"]]
            self.assertEqual(len(ids), len(set(ids)))
            for a in r["awards"]:
                self.assertIn(a["pid"], sc, a)
                self.assertIn(a["kind"], ("good", "shame"))
                self.assertLessEqual(len(a["context"].split()), 25, a)
            by = {a["id"]: a for a in r["awards"]}
            self.assertAlmostEqual(float(by["top_dog"]["value"]), max(sc.values()), places=2)
            self.assertAlmostEqual(sc[by["top_dog"]["pid"]], max(sc.values()), places=2)
            self.assertAlmostEqual(float(by["sacko_week"]["value"]), min(sc.values()), places=2)
            margins = [abs(g["ap"] - g["bp"]) for g in sv.by_week[w] if g["ap"] != g["bp"]]
            self.assertAlmostEqual(float(by["blowout"]["value"]), max(margins), places=2)
            self.assertAlmostEqual(float(by["nail_biter"]["value"]), min(margins), places=2)
            sb = {(s["a"], s["b"]): s for s in r["scoreboard"]}
            for aid in ("blowout", "nail_biter"):
                g = [s for s in sb.values() if by[aid]["pid"] in (s["a"], s["b"])][0]
                self.assertAlmostEqual(g["margin"], float(by[aid]["value"]), places=2)
                self.assertEqual(g["winner"], by[aid]["pid"])
            if "deserved_better" in by:
                g = sv.opp[w][by["deserved_better"]["pid"]]
                me, _, op, _, _ = S.side(g, by["deserved_better"]["pid"])
                self.assertLess(me, op)
            if "self_inflicted" in by:
                p = by["self_inflicted"]["pid"]
                me, _, op, _, _ = S.side(sv.opp[w][p], p)
                self.assertLess(me, op)
                self.assertAlmostEqual(self.lg.lineups(yr, w)[p]["optimal"] - op, float(by["self_inflicted"]["value"]), places=2)
            if r["has_rosters"]:
                for aid in ("benchwarmer", "beast", "most_efficient", "least_efficient"):
                    self.assertIn(aid, by)

    def test_paragraph_rules(self):
        for (yr, w, tone), r in self.out.items():
            self.assertTrue(r["facts_check"]["ok"], (yr, w, tone, r["facts_check"]["problems"][:2]))
            self.assertLessEqual(len(r["headline"]), 70)
            self.assertTrue(2 <= len(re.findall(r"[.!?](?:\s|$)", r["lede"])) <= 3, r["lede"])
            if r["gotw"]:
                self.assertTrue(90 <= len(r["gotw"]["text"].split()) <= 150, (yr, w, tone, r["gotw"]["text"]))
            for p in r["power"]:
                self.assertLessEqual(len(p["blurb"].split()), 20)
            types = Counter()
            for m in r["managers"]:
                n = len(m["paragraph"].split())
                self.assertTrue(60 <= n <= 110, (yr, w, tone, n, m["paragraph"]))
                used = [f for f in m["facts"] if f["used"]]
                for f in used:
                    if f["type"] in W.WEIGHTS:
                        types[f["type"]] += 1
                kinds = [f["kind"] for f in used if f["type"] == "contrast"]
                if m["result"] == "W":
                    self.assertTrue(kinds and kinds[0].startswith("but-"), (yr, w, m["paragraph"]))
                elif m["result"] == "L":
                    self.assertTrue(kinds and kinds[0].startswith("lining-"), (yr, w, m["paragraph"]))
                self.assertIn(m["opp"], self.lg.people)
            self.assertLessEqual(max(types.values()), W.FACT_CAP, (yr, w, tone, types))

    def test_numbers_trace_to_facts(self):
        r = self.out[(2026, 13, "broadcast")]
        names = [self.lg.name(p) for p in self.lg.people]
        for m in r["managers"]:
            pool = [x for f in m["facts"] if f["used"] for x in f["numbers"]]
            self.assertTrue(W.facts_check([("p", m["paragraph"], pool)], names)["ok"])
        bad = W.facts_check([("p", "He scored 123.4 and went 9-0.", [9, 0])], names)
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["problems"][0]["number"], "123.4")
        self.assertTrue(W.facts_check([("p", "Odds went to 61% (-156).", [0.61, 156])], names)["ok"])
        self.assertTrue(W.facts_check([("p", "That's 1,505.2 points.", [1505.24])], names)["ok"])

    def test_deterministic(self):
        for yr, w in ((2026, 13), (2025, 16)):
            a = support.api("/api/weekly", season=yr, week=w, tone="roast")
            self.lg._cache.clear()
            b = W.public(W.build_weekly(support.stats(), yr, w, "roast"))
            self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_tones_differ(self):
        for yr, w in ((2026, 13), (2025, 7)):
            paras = {tone: [m["paragraph"] for m in self.out[(yr, w, tone)]["managers"]] for tone in W.TONES}
            for t1 in W.TONES:
                for t2 in W.TONES:
                    if t1 < t2:
                        same = sum(1 for a, b in zip(paras[t1], paras[t2]) if a == b)
                        self.assertEqual(same, 0, (t1, t2))

    def test_variety_within_a_week(self):
        r = self.out[(2026, 13, "broadcast")]
        firsts = [m["paragraph"].split(". ")[1][:25] for m in r["managers"]]
        self.assertGreater(len(set(firsts)), 5)

    def test_roast_target_rotates(self):
        for yr in (2025, 2026):
            t = W.roast_targets(self.lg, yr, 99)
            ws = sorted(t)
            for a, b in zip(ws, ws[1:]):
                self.assertNotEqual(t[a], t[b], (yr, a, b))

    def test_r_facts_only_with_rosters(self):
        r = self.out[(2026, 13, "broadcast")]
        self.assertTrue(r["has_rosters"])
        self.assertTrue(any(f["type"] in ("optimal", "dud") for m in r["managers"] for f in m["facts"]))

    def test_preview_week(self):
        r = support.api("/api/weekly", season=2026, week=14)
        self.assertFalse(r["final"])
        self.assertEqual(r["awards"], [])
        self.assertTrue(r["facts_check"]["ok"])
        self.assertEqual(len(r["scoreboard"]), 6)


class Lore(unittest.TestCase):
    def test_dont_mention_and_names(self):
        import yff_app
        support.demo_on()
        path = yff_app.lore_path()
        saved = None
        if os.path.exists(path):
            with open(path) as f:
                saved = f.read()
        lore = {"trophy_name": "The Legacy Cup", "sacko_name": "The Plate",
                "managers": {"DEMO7": {"display_name": "Big Tony", "dont_mention": ["career win", "Steve"]}},
                "hall_of_fame_manual": [{"title": "The comeback", "pid": "DEMO1", "season": 2019, "text": "Never forget.", "kind": "season"}],
                "commissioner_notes": {"2026-13": "Dues are due."}}
        with open(path, "w") as f:
            json.dump(lore, f)
        try:
            r = support.api("/api/weekly", season=2026, week=13)
            tony = [m for m in r["managers"] if m["pid"] == "DEMO7"][0]
            self.assertIn("Big Tony", tony["paragraph"])
            self.assertNotIn("career win", tony["paragraph"].lower())
            self.assertNotIn("steve", tony["paragraph"].lower())
            self.assertEqual(r["commissioner_note"], "Dues are due.")
            self.assertTrue(r["facts_check"]["ok"])
            tr = support.api("/api/trophies")
            self.assertEqual(tr["lore"]["trophy_name"], "The Legacy Cup")
            self.assertTrue(any(h.get("manual") for h in tr["hall_of_fame"]))
            h = support.api("/api/history")
            self.assertEqual([p["name"] for p in h["people"] if p["id"] == "DEMO7"], ["Big Tony"])
        finally:
            os.remove(path)
            if saved is not None:
                with open(path, "w") as f:
                    f.write(saved)
        r = support.api("/api/weekly", season=2026, week=13)
        self.assertNotIn("Big Tony", json.dumps(r))


if __name__ == "__main__":
    unittest.main()
