"""The Weekly: award rules, paragraph rules (length, facts check, variety, tone), determinism, lore."""

import json
import os
import re
import unittest
from collections import Counter, defaultdict
from decimal import Decimal

import support  # noqa: F401
import yff_brutal as B
import yff_harsh as H
import yff_stats as S
import yff_trash as T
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

            def shown(p):  # a score as the recap shows it
                g = sv.opp[w][p]
                return S.num(sc[p], S.pair_dec(g["ap"], g["bp"]))
            top, low = max(sc, key=sc.get), min(sc, key=sc.get)
            self.assertEqual(by["top_dog"]["value"], shown(top))
            self.assertAlmostEqual(sc[by["top_dog"]["pid"]], max(sc.values()), places=2)
            self.assertEqual(by["sacko_week"]["value"], shown(low))
            margins = [abs(g["ap"] - g["bp"]) for g in sv.by_week[w] if g["ap"] != g["bp"]]
            sb = {(s["a"], s["b"]): s for s in r["scoreboard"]}
            for aid, pick in (("blowout", max), ("nail_biter", min)):
                g = [s for s in sb.values() if by[aid]["pid"] in (s["a"], s["b"])][0]
                self.assertEqual(g["margin_text"], by[aid]["value"])  # same text, same precision
                self.assertAlmostEqual(abs(g["ap"] - g["bp"]), pick(margins), places=2)
                self.assertEqual(g["winner"], by[aid]["pid"])
            for g in r["scoreboard"]:  # the margin is computed from the scores as shown
                d = g["decimals"]
                self.assertEqual(g["decimals"], S.pair_dec(g["ap"], g["bp"]))
                self.assertEqual(Decimal(g["margin_text"]), abs(Decimal(g["ap_text"].replace(",", "")) - Decimal(g["bp_text"].replace(",", ""))))
                self.assertEqual(g["ap_text"], S.num(g["ap"], d))
            if "deserved_better" in by:
                g = sv.opp[w][by["deserved_better"]["pid"]]
                me, _, op, _, _ = S.side(g, by["deserved_better"]["pid"])
                self.assertLess(me, op)
            if "self_inflicted" in by:
                p = by["self_inflicted"]["pid"]
                me, _, op, _, _ = S.side(sv.opp[w][p], p)
                self.assertLess(me, op)
                opt = self.lg.lineups(yr, w)[p]["optimal"]
                d = max(S.pair_dec(me, op), S.pair_dec(opt, op))
                self.assertEqual(by["self_inflicted"]["value"], S.num(S.dgap(opt, op, d), d))
            for aid in ("overachiever", "underachiever"):
                if aid in by:
                    self.assertRegex(by[aid]["value"], "^[+\u2212]\\d")
                    self.assertIn(by[aid]["value"], by[aid]["context"])  # the value is shown the same way as in the text
            if r["has_rosters"]:
                for aid in ("benchwarmer", "beast", "most_efficient", "least_efficient"):
                    self.assertIn(aid, by)

    def test_paragraph_rules(self):
        for (yr, w, tone), r in self.out.items():
            self.assertTrue(r["facts_check"]["ok"], (yr, w, tone, r["facts_check"]["problems"][:2]))
            self.assertLessEqual(len(r["headline"]), 70)
            self.assertTrue(2 <= len(re.findall(r"[.!?](?:\s|$)", r["lede"])) <= 3, r["lede"])
            if r["gotw"]:
                title = self.lg.season(yr).round_label(next(g for g in self.lg.season(yr).games if g["week"] == w and {g["a"], g["b"]} == {r["gotw"]["a"], r["gotw"]["b"]})) == "Final"
                lo, hi = (W.GOTW_MIN_TITLE - 40, W.GOTW_MAX_TITLE) if title else (90, 150)
                self.assertTrue(lo <= len(r["gotw"]["text"].split()) <= hi, (yr, w, tone, r["gotw"]["text"]))
            for p in r["power"]:
                self.assertLessEqual(len(p["blurb"].split()), 20)
            types = Counter()
            for m in r["managers"]:
                n = len(m["paragraph"].split())
                self.assertTrue(60 <= n <= (W.MAX_WORDS_BRUTAL if tone == "brutal" else W.MAX_WORDS_ROAST if tone == "roast" else 110), (yr, w, tone, n, m["paragraph"]))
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


    def test_playoff_picture_is_never_empty(self):
        r = support.api("/api/weekly", season=2026, week=14)   # still being played
        self.assertTrue(r["playoff_picture"]["text"].startswith("Going into Week 14. "))
        self.assertFalse(r["playoff_week"])
        for yr in (2024, 2025):
            sv = self.lg.season(yr)
            for w in sv.final_weeks:
                pp = W.build_weekly(self.lg, yr, w, "broadcast")["playoff_picture"]
                self.assertTrue(pp["text"], (yr, w))
                if w > sv.reg_weeks:
                    self.assertEqual(set(pp["alive"]) | set(pp["out"]) | set(pp["missed"]) | set(pp["champions"]), set(sv.pids))
            self.assertIn(sv.champion(), pp["champions"])

    def test_playoff_picture_while_a_playoff_week_is_being_played(self):
        sv = self.lg.season(2025)
        w = sv.reg_weeks + 2
        full = W.build_weekly(self.lg, 2025, w, "broadcast")
        before = W.build_weekly(self.lg, 2025, w - 1, "broadcast")["playoff_picture"]
        keep = (sv.games, sv.upcoming, sv.finished, sv.final_weeks)
        try:
            sv.upcoming = [dict(g, status="midevent") for g in sv.games if g["week"] == w]
            sv.games = [g for g in sv.games if g["week"] < w]
            sv.final_weeks = [x for x in sv.final_weeks if x < w]
            sv.finished = False
            wk = W.Week(self.lg, 2025, w, "broadcast")
            wk.final = False
            r = W._preview(self.lg, wk)
        finally:
            sv.games, sv.upcoming, sv.finished, sv.final_weeks = keep
        pp = r["playoff_picture"]
        self.assertEqual(sorted(pp["alive"]), sorted(before["alive"]))   # nobody is out until the games are final
        self.assertIn("Being played now: ", pp["text"])
        self.assertTrue(r["playoff_week"])
        self.assertEqual(sorted(map(sorted, r["bracket"])), sorted(map(sorted, full["bracket"])))

    # ---- phrasing, order and wording rules

    def _texts(self, r):
        """Everything the no-repeat rule covers: paragraphs, Game of the Week, lede, power blurbs, award contexts."""
        return ([m["paragraph"] for m in r["managers"]] + ([r["gotw"]["text"]] if r["gotw"] else []) + [r["lede"]]
                + [p["blurb"] for p in r["power"]] + [a["context"] for a in r["awards"]])

    def test_no_phrasing_twice_in_a_recap(self):
        names = {}
        for (yr, w, tone), r in self.out.items():
            if (yr, w) not in names:
                names[(yr, w)] = W.Week(self.lg, yr, w).entity_names()
            seen = {}
            for t in self._texts(r):
                for sent in S.split_sentences(t):
                    k = S.mask(sent, names[(yr, w)])
                    self.assertNotIn(k, seen, (yr, w, tone, sent, seen.get(k)))
                    seen[k] = sent

    def test_sentences_stand_alone(self):
        for (yr, w, tone), r in self.out.items():
            for m in r["managers"]:
                for sent in S.split_sentences(m["paragraph"]):
                    self.assertNotRegex(sent, r"^(That|That's|It|It's|This|These|They)\b", (yr, w, tone, m["paragraph"]))
                self.assertNotRegex(m["paragraph"], r"\(\d+-\d+(?:-\d+)?\)")  # no bare series records
            if r["gotw"]:
                self.assertNotRegex(r["gotw"]["text"], r"\(\d+-\d+(?:-\d+)?\)")

    def test_narrative_order(self):
        """result, why, what it means (streak first), the but / silver lining, then the next game."""
        for (yr, w, tone), r in self.out.items():
            for m in r["managers"]:
                used = [f for f in m["facts"] if f["used"] and f["text"]]
                pos = sorted((m["paragraph"].find(f["text"]), f["slot"], f["type"]) for f in used)
                self.assertTrue(all(x[0] >= 0 for x in pos), (yr, w, m["paragraph"]))
                slots = [x[1] for x in pos]
                self.assertEqual(slots, sorted(slots), (yr, w, tone, pos))
                self.assertEqual(pos[0][2], "result")
                self.assertEqual(pos[-1][2], "forward", m["paragraph"])

    def test_winner_score_first(self):
        for (yr, w, tone), r in self.out.items():
            texts = self._texts(r) + [s["text"] for s in r["scoreboard"]] + [r["headline"]]
            for t in texts:
                for a, b in re.findall(r"(\d[\d,]*\.\d+)-(\d[\d,]*\.\d+)", t):
                    self.assertGreaterEqual(float(a.replace(",", "")), float(b.replace(",", "")), t)

    def test_wording_rules(self):
        for (yr, w, tone), r in self.out.items():
            blob = " | ".join(self._texts(r) + [r["headline"], r["playoff_picture"]["text"]]
                              + [a["value"] for a in r["awards"]] + [s["text"] for s in r["scoreboard"]]
                              + [x["text"] for k in ("records_watch", "rivalry_notes", "transactions") for x in r[k]]
                              + [(r[k] or {}).get("text", "") for k in ("plate_watch", "plate_ceremony", "on_this_day")])
            self.assertNotRegex(blob, r"\b[Tt]he [Tt]he\b")
            self.assertNotIn("'s the ", blob)
            self.assertNotRegex(blob, r"(?<![\w-])-\d")  # real minus signs only
            self.assertNotIn("sacko", blob.lower().replace("sacko_week", ""))
            for m in r["managers"]:  # zero and negative duds are worded as such
                for f in m["facts"]:
                    if f["used"] and f["type"] == "dud" and f["kind"] in ("zero", "neg"):
                        self.assertNotIn("managed just", f["text"])

    def test_true_superlatives(self):
        for (yr, w, tone), r in self.out.items():
            sc = self.lg.season(yr).score[w]
            low = min(sc.values())
            t = r["roast_target"]
            if re.search(r"the rough afternoon|the week's low|dead last|the week's worst", r["lede"]):
                self.assertEqual(sc[t], low, r["lede"])
            if "bottoms out" in r["headline"]:
                who = r["headline"].split("; ")[-1].split(" bottoms out")[0]
                self.assertEqual(min(sc, key=sc.get), [p for p in sc if self.lg.name(p) == who][0])
            for m in r["managers"]:
                if re.search(r"lowest score (of|in) the (week|league)|Nobody scored less than", m["paragraph"]):
                    self.assertEqual(sc[m["pid"]], low, m["paragraph"])

    def test_next_game_is_next_week_only(self):
        for (yr, w, tone), r in self.out.items():
            wk = W.Week(self.lg, yr, w, tone)
            for m in r["managers"]:
                fwd = [f for f in m["facts"] if f["type"] == "forward" and f["used"]]
                if not fwd or fwd[0]["kind"] not in ("next", "playoff", "first", "rematch"):
                    continue
                g2 = W._next_game(wk, m["pid"])
                self.assertIsNotNone(g2)
                self.assertEqual(g2["week"], w + 1)
                self.assertIn(self.lg.name(S.side(g2, m["pid"])[1]), fwd[0]["text"])
        r = self.out[(2025, 14, "broadcast")]
        sv = self.lg.season(2025)
        bye = [p for p, s in sv.seeds_final().items() if s <= sv.byes]
        for m in r["managers"]:
            if m["pid"] in bye:
                self.assertRegex(m["paragraph"], r"bye.*semifinals")

    def test_headlines(self):
        for yr in (2025, 2026):
            sv = self.lg.season(yr)
            pats = Counter()
            for w in sv.final_weeks:
                r = self.out.get((yr, w, "broadcast")) or W.build_weekly(self.lg, yr, w)
                h = r["headline"]
                pats[r["headline_pattern"]] += 1
                self.assertLessEqual(len(h), 70)
                self.assertTrue(h[0].isupper() or h[0].isdigit(), h)
                masked = h
                names = W.Week(self.lg, yr, w).entity_names() + [self.lg.plate_name(), S.plate_mid(self.lg.plate_name()), "Belt"]
                for n in names:
                    masked = masked.replace(n, "@")
                self.assertEqual([x for x in re.findall(r"[A-Za-z']+", masked)[1:] if x[0].isupper()], [], h)
                if r["headline_pattern"].startswith("upset."):
                    up = [a for a in r["awards"] if a["id"] == "upset"][0]
                    g = sv.opp[w][up["pid"]]
                    self.assertLessEqual(S.pregame_wp(self.lg, g, up["pid"])[0], 0.25)
            self.assertLessEqual(max(pats.values()) / sum(pats.values()), 0.3, (yr, pats))

    def test_plate_watch_and_ceremony(self):
        for (yr, w, tone), r in self.out.items():
            pw = r["plate_watch"]
            if pw:
                flags = self.lg.season(yr).plate_flags(w)
                for t in pw["teams"]:
                    c, safe = flags.get(t["pid"], (False, False))
                    self.assertEqual(t["odds_text"], S.odds_pct(t["odds"], c, safe)[0])
                    self.assertIn(f"({t['odds_text']})", pw["text"])
                self.assertNotIn("100%", pw["text"])
        cer = self.out[(2025, 14, "broadcast")]["plate_ceremony"]
        self.assertTrue(40 <= len(cer["text"].split()) <= 80, cer["text"])
        sv = self.lg.season(2025)
        st = sv.standings(sv.reg_weeks)
        above = sv.seed_order(sv.reg_weeks)[-2]
        if st[above]["record"] == st[cer["pid"]]["record"]:
            gap = S.num(S.dgap(st[above]["pf"], st[cer["pid"]]["pf"]))
            self.assertIn(f"also went {S.rec_str(st[above]['record'])} but escaped on points, by {gap}", cer["text"])

    def test_odds_match_insights(self):
        for yr, w in ((2026, 9), (2026, 12), (2025, 11)):
            r = self.out.get((yr, w, "broadcast")) or W.build_weekly(self.lg, yr, w)
            ins = S.insights(self.lg, yr, w)
            text = {self.lg.name(t["pid"]): t["odds"]["text"]["playoff"] for t in ins["teams"] if t["odds"]}
            pic, hits = r["playoff_picture"]["text"], 0
            for name, pct in text.items():   # names can be nicknames of several words
                if f"{name} (" in pic and re.search(re.escape(name) + r" \([<>]?\d+%\)", pic):
                    self.assertIn(f"{name} ({pct})", pic)
                    hits += 1
            self.assertTrue(hits or not re.search(r"\(\d+%\)", pic), pic)


class Numbers(unittest.TestCase):
    """One display rule for numbers and percentages."""

    def test_half_up_and_signs(self):
        self.assertEqual(S.num(120.05), "120.1")
        self.assertEqual(S.num(0.25), "0.3")
        self.assertEqual(S.num(1505.24), "1,505.2")
        self.assertEqual(S.num(-3.4), "−3.4")
        self.assertEqual(S.signed(38.06), "+38.1")
        self.assertEqual(S.signed(-28.2), "−28.2")

    def test_derived_from_shown_parts(self):
        self.assertEqual(S.dgap(120.05, 100.04), Decimal("20.1"))  # 120.1 - 100.0, not 20.01 rounded
        self.assertEqual(S.pair_text(110.15, 100.04), ("110.15", "100.04", "10.11", 2))

    def test_scores_show_two_decimals(self):
        self.assertEqual(S.pair_dec(100.04, 100.01), 2)
        self.assertEqual(S.pair_dec(100.06, 100.04), 2)
        self.assertEqual(S.pair_text(100.5, 99.1), ("100.50", "99.10", "1.40", 2))
        self.assertEqual(S.pair_text(100.06, 100.04), ("100.06", "100.04", "0.02", 2))

    def test_percent_rules(self):
        self.assertEqual(S.odds_pct(0.003)[:2], ("<1%", 1))
        self.assertEqual(S.odds_pct(0.0)[0], "<1%")
        self.assertEqual(S.odds_pct(0.0, no=True)[0], "0%")
        self.assertEqual(S.odds_pct(0.996)[0], ">99%")
        self.assertEqual(S.odds_pct(1.0)[0], ">99%")
        self.assertEqual(S.odds_pct(1.0, yes=True)[0], "100%")
        self.assertEqual(S.odds_pct(0.545), ("55%", 55, True))
        self.assertFalse(S.odds_pct(0.996)[2])  # no American odds outside 1-99%
        self.assertFalse(S.odds_pct(0.004)[2])
        self.assertEqual(S.share_pct(0.9996), ">99%")  # efficiency short of perfect never shows 100%
        self.assertEqual(S.share_pct(1.0), "100%")
        self.assertEqual(S.share_pct(0.335), "34%")
        self.assertEqual(S.american_pct(50), "+100")
        self.assertEqual(S.american_pct(75), "−300")
        self.assertEqual(S.american_pct(68), "\u2212213")  # 212.5 rounds half-up

    def test_weekly_percents(self):
        lg = support.stats()
        for yr, w in ((2026, 10), (2026, 13), (2025, 12)):
            r = W.build_weekly(lg, yr, w)
            blob = " ".join([m["paragraph"] for m in r["managers"]] + [r["playoff_picture"]["text"]])
            for pct, am in re.findall(r"([<>]?\d+)% \(([+−]\d+)\)", blob):
                self.assertTrue(pct[0].isdigit() and 1 <= int(pct) <= 99, (pct, am))


class TrashTalk(unittest.TestCase):
    """The default voice: jokes in every paragraph, never repeated, nothing off limits, owner bits used lightly."""

    @classmethod
    def setUpClass(cls):
        cls.lg = support.ensure_rosters()
        cls.out = {(yr, w): W.build_weekly(cls.lg, yr, w) for yr in (2025, 2026) for w in cls.lg.season(yr).final_weeks}
        cls.owner = [b for m in (cls.lg.lore.get("managers") or {}).values() for b in m.get("bits", [])]

    def test_default_tone(self):
        self.assertEqual(W.DEFAULT_TONE, "brutal")
        self.assertEqual(self.out[(2026, 13)]["tone"], "brutal")
        self.assertEqual(support.api("/api/weekly", season=2026, week=13)["tone"], "brutal")

    def test_every_paragraph_has_two_harsh_jokes(self):
        J = W.KITS[W.DEFAULT_TONE].JABS
        lines = {f"{pool}.{i}": t for pool, ts in J.items() for i, t in enumerate(ts)}
        for (yr, w), r in self.out.items():
            for m in r["managers"]:
                jabs = [f for f in m["facts"] if f["used"] and f["type"] == "jab"]
                self.assertGreaterEqual(len(jabs), 2, (yr, w, m["paragraph"]))
                for f in jabs:
                    pool, i = f["kind"].split(".")
                    self.assertIn(f["kind"], lines)
                    self.assertIn(f["text"], m["paragraph"])
                    self.assertNotIn(J[pool][int(i)], T.JABS[pool])  # a mean line, not the light one

    def test_light_trash_talk_has_its_own_lines(self):
        self.assertIn("friendly", W.TONES)
        harsh = {t for ts in H.JABS.values() for t in ts}
        for w in (3, 9, 13):
            r = W.build_weekly(self.lg, 2026, w, "friendly")
            self.assertEqual(r["tone"], "friendly")
            self.assertTrue(r["facts_check"]["ok"])
            self.assertTrue(r["headline_pattern"].startswith("f-"))
            for m in r["managers"]:
                jabs = [f for f in m["facts"] if f["used"] and f["type"] == "jab"]
                self.assertTrue(jabs, m["paragraph"])
                for f in jabs:
                    pool, i = f["kind"].split(".")
                    self.assertNotIn(T.JABS[pool][int(i)], harsh)
            roast = self.out[(2026, w)]
            self.assertNotEqual([m["paragraph"] for m in r["managers"]], [m["paragraph"] for m in roast["managers"]])

    def test_no_joke_twice_in_a_week_or_within_4_weeks_for_a_manager(self):
        by_pid = defaultdict(list)
        for (yr, w), r in sorted(self.out.items()):
            week = [f["kind"] for m in r["managers"] for f in m["facts"] if f["used"] and f["type"] == "jab"]
            self.assertEqual(len(week), len(set(week)), (yr, w))
            g = W.week_index(self.lg, yr, w)
            for m in r["managers"]:
                by_pid[m["pid"]].append((g, {f["kind"] for f in m["facts"] if f["used"] and f["type"] == "jab"}))
        for pid, lst in by_pid.items():
            for i, (g, js) in enumerate(lst):
                for g2, js2 in lst[i + 1:]:
                    if g2 - g > 4:
                        break
                    self.assertFalse(js & js2, (pid, g, g2, js & js2))

    def test_pools_are_big_enough(self):
        for K in (T, H):
            self.assertEqual(set(K.JABS), set(T.JABS))
            for pool in ("w_any", "l_any"):
                self.assertGreaterEqual(len(K.JABS[pool]), 40)
            for pool, lines in K.JABS.items():
                self.assertGreaterEqual(len(lines), 6, pool)
                self.assertEqual(len(lines), len(set(lines)), pool)
            every = [t for ts in K.JABS.values() for t in ts]
            self.assertEqual(len(every), len(set(every)))  # no line in two pools

    def test_banned_words(self):
        banned = re.compile(r"\b(" + "|".join(re.escape(b.strip()) for b in T.BANNED) + r")\b", re.I)
        every = [t for v in T.ROAST.values() for t in v]
        import types
        brutal = types.SimpleNamespace(**vars(W.KITS["brutal"]), BLURB_ROAST=B.blurbs())
        for K in (T, H, brutal):  # every trash-talk voice
            every += [t for ts in K.JABS.values() for t in ts] + [t for v in K.AWARD_ROAST.values() for t in v] \
                + [t for v in K.HEAD_ROAST.values() for t in v] + [t for v in K.BLURB_ROAST.values() for t in v] \
                + [t for v in K.CEREMONY_ROAST.values() for t in v] + [t for v in K.BIT_CONNECTORS.values() for t in v] \
                + [t for v in list(K.ROAST_BUT.values()) + list(K.ROAST_LINING.values()) for t in v] + K.FAV_GOOD + K.FAV_BAD
        every += [t for v in H.ROAST.values() for t in v] + [t for v in B.ROAST.values() for t in v] \
            + [t for v in B.BLURB_ROAST.values() for t in v] + [t for v in B.MU_OPEN.values() for t in v]
        for t in every:
            self.assertNotRegex(t, banned)
        for r in self.out.values():
            blob = " ".join([r["headline"], r["lede"], (r["gotw"] or {}).get("text", ""), (r["plate_watch"] or {}).get("text", "")]
                            + [m["paragraph"] for m in r["managers"]] + [a["context"] for a in r["awards"]] + [p["blurb"] for p in r["power"]])
            self.assertNotRegex(W.strip_owner(blob, self.owner), banned)

    def test_bits_are_light(self):
        lore = self.lg.lore.get("managers") or {}
        self.assertTrue(any(m.get("bits") for m in lore.values()))
        seen = defaultdict(list)
        for (yr, w), r in sorted(self.out.items()):
            self.assertTrue(r["facts_check"]["ok"], (yr, w, r["facts_check"]["problems"][:1]))
            for m in r["managers"]:
                b = [f for f in m["facts"] if f["used"] and f["type"] == "bit"]
                self.assertLessEqual(len(b), 1)
                if m["pid"] in lore:
                    seen[m["pid"]].append(bool(b))
                for f in b:
                    i = int(f["kind"].split(".")[1])
                    bit = lore[m["pid"]]["bits"][i]
                    self.assertIn(bit[1:].rstrip("."), m["paragraph"])  # verbatim (only the first letter's case may change)
        for pid, flags in seen.items():
            self.assertLessEqual(sum(flags), len(flags) * 0.36 + 1, pid)
            self.assertFalse(any(a and b for a, b in zip(flags, flags[1:])), pid)  # never in two games running

    def test_group_chat_is_all_trash_talk(self):
        for (yr, w), r in sorted(self.out.items())[-6:]:
            self.assertTrue(r["chat"][0].startswith("THE LEGACY LEDGER"), r["chat"][:1])
            scores = [x for x in r["chat"] if " - " in x]
            self.assertEqual(len(scores), len(r["scoreboard"]))
            self.assertGreaterEqual(sum(1 for x in scores if x.count(".") >= 3), len(scores) // 2)   # most lines carry a jab
            self.assertIn("WALL OF SHAME", r["chat"])
            self.assertTrue(r["facts_check"]["ok"])
        plain = W.build_weekly(self.lg, 2026, 12, "broadcast")
        self.assertEqual(plain["chat"], [])

    def test_group_chat_in_the_playoffs_is_only_about_the_bracket(self):
        sv = self.lg.season(2025)
        for w in range(sv.reg_weeks + 1, max(g["week"] for g in sv.games) + 1):
            r = W.build_weekly(self.lg, 2025, w, "brutal")
            live = {p for g in sv.games if g["week"] == w and g["type"] == "playoffs"
                    and sv.round_label(g) not in ("Third-place game", "Fifth-place game") for p in (g["a"], g["b"])}
            if not live:
                continue
            ok = live | (set(sv.playoff_teams_actual()) if w == sv.reg_weeks + 1 else set())   # the bye teams too
            others = {self.lg.name(p) for p in sv.pids} - {self.lg.name(p) for p in ok}
            scores = [x for x in r["chat"] if " - " in x]
            self.assertEqual(len(scores), len([g for g in sv.games if g["week"] == w and g["type"] == "playoffs"
                                               and sv.round_label(g) not in ("Third-place game", "Fifth-place game")]))
            for x in r["chat"]:
                if x.startswith(("Eliminated:", "On a bye:")):
                    continue
                for n in others:
                    self.assertNotRegex(x, r"\b" + re.escape(n) + r"\b", (w, x))
            self.assertTrue(r["facts_check"]["ok"])

    def test_playoff_group_chat_every_voice_and_byes(self):
        for yr in (2024, 2025):
            sv = self.lg.season(yr)
            w = sv.reg_weeks + 1
            byes = [self.lg.name(p) for p in sv.playoff_teams_actual()
                    if not any(p in (g["a"], g["b"]) for g in sv.games if g["week"] == w and g["type"] == "playoffs")]
            for tone in W.TONES:
                r = W.build_weekly(self.lg, yr, w, tone)
                self.assertTrue(r["playoff_week"])
                scores = [x for x in r["chat"] if " - " in x]
                self.assertEqual(len(scores), len(r["bracket"]), (yr, tone))
                self.assertTrue(all(x.startswith("Quarterfinal: ") for x in scores), scores)
                text = "\n".join(r["chat"])
                self.assertNotIn("against every team", text)
                self.assertIn("Next week: ", text)
                for n in byes:
                    self.assertIn(n, text)

    def test_bye_teams_count_as_playoff_teams_mid_playoffs(self):
        sv = self.lg.season(2025)
        full = set(sv.playoff_teams_actual())
        first = min(g["week"] for g in sv.games if g["type"] == "playoffs")
        games, fin = sv.games, sv.finished
        try:
            sv.games = [g for g in games if g["week"] <= first]
            sv.finished = False
            self.assertEqual(set(sv.playoff_teams_actual()), full)
        finally:
            sv.games, sv.finished = games, fin

    def test_names_are_not_repeated_too_much(self):
        import statistics
        counts = [len(re.findall(re.escape(m["name"]), m["paragraph"])) for r in self.out.values() for m in r["managers"]]
        self.assertLessEqual(statistics.median(counts), 6, sorted(counts))
        for r in self.out.values():
            for m in r["managers"]:
                self.assertNotRegex(m["paragraph"], r"\b(He|They) (vs\.|and|or)\b")
                self.assertNotRegex(m["paragraph"], r"\bhim, who\b")

    def test_vary_names(self):
        t = ("Daniel lost to Frank 98.1-120.4. Daniel's bench had 30 points. Daniel left 12.3 on the bench, and Daniel will "
             "blame the schedule. Cole Bennett was a dud, and Daniel kept starting him. Daniel's odds sit at 4%.")
        out = W.vary_names(t, "Daniel", ["Frank"])
        self.assertIn("He left 12.3 on the bench, and he will blame the schedule.", out)
        self.assertIn("and Daniel kept starting him", out)      # a player opens that sentence: keep the name
        self.assertIn("Daniel's odds", out)                     # ...and the one after it
        self.assertEqual(W.vary_names("Matt & Tom is 4-9. Matt & Tom is bad. Matt & Tom is worse.", "Matt & Tom"),
                         "Matt & Tom is 4-9. Matt & Tom is bad. Matt & Tom is worse.")   # never "they is"

    def test_running_joke_rewrites(self):
        lore = self.lg.lore.get("managers") or {}
        pid, m = next((p, x) for p, x in lore.items() if x.get("bits"))
        rx = {"managers": {pid: {b: [f"REMIX{i} of {{n}} against {{o}}."] for i, b in enumerate(m["bits"])}}}
        import tempfile
        old = W.REMIX_FILE
        with tempfile.TemporaryDirectory() as d:
            W.REMIX_FILE = os.path.join(d, "running_jokes_remix.json")
            with open(W.REMIX_FILE, "w", encoding="utf-8") as f:
                json.dump(rx, f)
            try:
                hits = 0
                for (yr, w) in sorted(self.out):
                    r = W.build_weekly(self.lg, yr, w)
                    self.assertTrue(r["facts_check"]["ok"], (yr, w))
                    me = next((x for x in r["managers"] if x["pid"] == pid), None)
                    for f in (me or {}).get("facts", []):
                        if f["used"] and f["type"] == "bit":
                            hits += 1
                            self.assertRegex(me["paragraph"], r"REMIX\d of .+ against .+\.")   # the rewrite, not the joke as typed
                            for b in m["bits"]:
                                self.assertNotIn(b[1:].rstrip("."), me["paragraph"])
                self.assertGreater(hits, 0)
            finally:
                W.REMIX_FILE = old
                W._REMIX["sig"] = None

    def test_nickname_at_most_once_and_not_every_week(self):
        lore = self.lg.lore.get("managers") or {}
        for pid, m in lore.items():
            nick = m.get("nickname")
            if nick and not m.get("display_name"):
                self.assertEqual(self.lg.name(pid), nick)   # no Name to show: the nickname is the name, every week
            if not nick or not m.get("display_name"):
                continue
            hits = [r["managers"][[x["pid"] for x in r["managers"]].index(pid)]["paragraph"].count(nick)
                    for r in self.out.values() if pid in [x["pid"] for x in r["managers"]]]
            self.assertLessEqual(max(hits), 1)
            self.assertTrue(0 < sum(1 for h in hits if h) < len(hits) * 0.5, (pid, sum(1 for h in hits if h), len(hits)))

    def test_dont_mention_covers_jokes_and_bits(self):
        import yff_app
        path = yff_app.lore_path()
        with open(path) as f:
            saved = f.read()
        lore = json.loads(saved)
        lore.setdefault("managers", {})["DEMO7"] = {"nickname": "Big Tony", "bits": ["Still mad about the bench", "Owes the league 42 wings"],
                                                    "dont_mention": ["bench", "kicker", "Steve"]}
        with open(path, "w") as f:
            json.dump(lore, f)
        try:
            for w in range(1, 14):
                r = support.api("/api/weekly", season=2026, week=w)
                self.assertTrue(r["facts_check"]["ok"], r["facts_check"]["problems"][:1])
                tony = [m for m in r["managers"] if m["pid"] == "DEMO7"][0]
                low = tony["paragraph"].lower()
                for term in ("bench", "kicker", "steve"):
                    self.assertNotIn(term, low, (w, tony["paragraph"]))
        finally:
            with open(path, "w") as f:
                f.write(saved)


class MatchupWriteups(unittest.TestCase):
    """Every game but the Game of the Week gets its own write-up: the result, the history, the stakes, a joke."""

    @classmethod
    def setUpClass(cls):
        cls.lg = support.ensure_rosters()
        cls.out = {(yr, w, t): W.build_weekly(cls.lg, yr, w, t) for yr in (2025, 2026)
                   for w in cls.lg.season(yr).final_weeks[-4:] for t in ("brutal", "roast", "broadcast")}

    def test_every_game_but_gotw(self):
        for k, r in self.out.items():
            pairs = {frozenset((m["a"], m["b"])) for m in r["matchups"]}
            games = {frozenset((g["a"], g["b"])) for g in r["scoreboard"]}
            gotw = frozenset((r["gotw"]["a"], r["gotw"]["b"])) if r["gotw"] else None
            self.assertEqual(pairs, games - {gotw}, k)
            self.assertTrue(r["facts_check"]["ok"], (k, r["facts_check"]["problems"][:1]))

    def test_length_winner_first_and_history(self):
        for k, r in self.out.items():
            for m in r["matchups"]:
                n = len(m["text"].split())
                self.assertTrue(45 <= n <= (W.MU_MAX_BRUTAL if k[2] == "brutal" else 130), (k, n, m["text"]))
                a, b = (m["a"], m["b"]) if m["ap"] >= m["bp"] else (m["b"], m["a"])
                A, B = self.lg.name(a), self.lg.name(b)
                self.assertTrue(A in m["text"] and B in m["text"], m["text"])
                self.assertRegex(m["text"], r"all-time|series|met|meeting|first time|[Hh]ead to head|edge|playoffs|Week \d", m["text"])   # the history between them

    def test_harsh_voice_jokes_and_no_banned_words(self):
        banned = re.compile(r"\b(" + "|".join(re.escape(x.strip()) for x in T.BANNED) + r")\b", re.I)
        harsh = {t for ts in H.JABS.values() for t in ts}
        joked = 0
        for (yr, w, t), r in self.out.items():
            for m in r["matchups"]:
                self.assertNotRegex(m["text"], banned)
                if t == "roast":
                    joked += any(x.split("{")[0][:12] in m["text"] for x in harsh if x.split("{")[0][:12].strip())
        self.assertGreater(joked, 0)

    def test_brutal_matchups_joke_about_both_sides(self):
        pats = [re.compile(re.sub(r"\\\{\w+\\\}", "[^.;:]{1,40}?", re.escape(x)))
                for ts in W.KITS["brutal"].JABS.values() for x in ts]
        two = total = 0
        for (yr, w, t), r in self.out.items():
            if t != "brutal":
                continue
            for m in r["matchups"]:
                total += 1
                two += sum(1 for p in pats if p.search(m["text"])) >= 2
        self.assertGreater(two, total // 2, (two, total))

    def test_export_has_them(self):
        r = self.out[(2026, self.lg.season(2026).final_weeks[-1], "roast")]
        md = W.to_markdown(r, self.lg)
        self.assertIn("## Matchups", md)
        for m in r["matchups"]:
            self.assertIn(m["text"], md)


class ChampionsBeltInTheWeekly(unittest.TestCase):
    """No weekly lineal Belt anywhere; the champion's Belt shows up only where it should."""

    @classmethod
    def setUpClass(cls):
        cls.lg = support.ensure_rosters()

    def test_no_weekly_belt(self):
        for yr in (2024, 2025, 2026):
            for w in self.lg.season(yr).final_weeks:
                for tone in W.TONES:
                    r = W.build_weekly(self.lg, yr, w, tone)
                    blob = json.dumps({k: v for k, v in W.public(r).items() if k != "belt_ceremony"})
                    self.assertNotIn("defense No.", blob)
                    self.assertNotRegex(blob, r"takes the Belt from|Belt reign|Belt holder")
                    for m in r["managers"]:
                        for f in m["facts"]:
                            if f["type"] == "belt":
                                self.assertIn(f["kind"], ("holder", "defend", "fall", "missed"))

    def test_belt_mentions_and_ceremony(self):
        for yr in (2023, 2024, 2025, 2026):
            sv = self.lg.season(yr)
            tw = sv.title_week()
            for w in sv.final_weeks:
                r = W.build_weekly(self.lg, yr, w)
                bc = r["belt_ceremony"]
                if w == tw:
                    self.assertIsNotNone(bc, (yr, w))
                    self.assertEqual(bc["pid"], sv.champion())
                    self.assertTrue(40 <= len(bc["text"].split()) <= 80, bc["text"])
                    self.assertTrue(r["facts_check"]["ok"], r["facts_check"]["problems"][:1])
                else:
                    self.assertIsNone(bc, (yr, w))
                for m in r["managers"]:
                    kinds = [f["kind"] for f in m["facts"] if f["type"] == "belt" and f["used"]]
                    if kinds:
                        hb = self.lg.belt_as_of(yr, w - 1)
                        self.assertEqual(m["pid"], hb["holder"])
                        self.assertNotIn("Belt", " ".join(m["paragraph"].split(". ")[:1]))  # never in the lead
                        if sv.opp[w][m["pid"]]["type"] == "regular":
                            self.assertEqual(w, min(sv.final_weeks))
                    elif "Belt" in m["paragraph"]:
                        self.fail((yr, w, m["paragraph"]))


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
                "managers": {"DEMO7": {"display_name": "Tony the Tiger", "dont_mention": ["career win", "Steve"]}},
                "hall_of_fame_manual": [{"title": "The comeback", "pid": "DEMO1", "season": 2019, "text": "Never forget.", "kind": "season"}],
                "commissioner_notes": {"2026-13": "Dues are due."}}
        with open(path, "w") as f:
            json.dump(lore, f)
        try:
            r = support.api("/api/weekly", season=2026, week=13)
            tony = [m for m in r["managers"] if m["pid"] == "DEMO7"][0]
            self.assertIn("Tony the Tiger", tony["paragraph"])
            self.assertNotIn("career win", tony["paragraph"].lower())
            self.assertNotIn("steve", tony["paragraph"].lower())
            self.assertEqual(r["commissioner_note"], "Dues are due.")
            self.assertTrue(r["facts_check"]["ok"])
            tr = support.api("/api/trophies")
            self.assertEqual(tr["lore"]["trophy_name"], "The Legacy Cup")
            self.assertTrue(any(h.get("manual") for h in tr["hall_of_fame"]))
            h = support.api("/api/history")
            self.assertEqual([p["name"] for p in h["people"] if p["id"] == "DEMO7"], ["Tony the Tiger"])
        finally:
            os.remove(path)
            if saved is not None:
                with open(path, "w") as f:
                    f.write(saved)
        r = support.api("/api/weekly", season=2026, week=13)
        self.assertNotIn("Tony the Tiger", json.dumps(r))


if __name__ == "__main__":
    unittest.main()
