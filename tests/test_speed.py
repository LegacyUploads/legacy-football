"""Saved Yahoo answers (yff.ResponseCache) and saved pages (yff_app page cache): pages open from this computer,
anything that can still change is re-checked in the background, and the Refresh button asks Yahoo right away."""

import os
import tempfile
import unittest

import support
import yff
import yff_app


class FakeYahoo:
    def __init__(self):
        self.calls, self.answer, self.force_fresh = [], {"v": 1}, False

    def get_raw(self, path):
        self.calls.append(path)
        return dict(self.answer)


class SavedAnswers(unittest.TestCase):
    def setUp(self):
        self.rc = yff.ResponseCache()
        self.rc.dir = tempfile.mkdtemp()
        self.y = FakeYahoo()

    def test_first_asks_then_saved(self):
        p = "league/470.l.1/standings"
        self.assertEqual(self.rc.get(self.y, p), {"v": 1})
        self.assertEqual(self.rc.get(self.y, p), {"v": 1})
        self.assertEqual(len(self.y.calls), 1)

    def test_old_answer_shown_then_rechecked_in_background(self):
        p = "league/470.l.1/standings"
        self.rc.get(self.y, p)
        hit = self.rc.read(p)
        hit["t"] -= 3600
        self.rc.write(p, hit["data"])
        with open(self.rc._file(p), "w", encoding="utf-8") as f:   # make it an hour old
            import json
            json.dump(hit, f)
        self.y.answer = {"v": 2}
        rev = self.rc.rev
        self.assertEqual(self.rc.get(self.y, p), {"v": 1})          # instant, the saved one
        self.assertEqual(self.rc.wait_idle(5), rev + 1)             # Yahoo had something new
        self.assertEqual(self.rc.get(self.y, p), {"v": 2})
        self.assertEqual(len(self.y.calls), 2)

    def test_unchanged_answer_keeps_rev(self):
        p = "league/470.l.1/scoreboard"
        self.rc.get(self.y, p)
        import json
        hit = self.rc.read(p); hit["t"] -= 3600
        with open(self.rc._file(p), "w", encoding="utf-8") as f:
            json.dump(hit, f)
        rev = self.rc.rev
        self.rc.get(self.y, p)
        self.assertEqual(self.rc.wait_idle(5), rev)

    def test_finished_season_never_rechecked(self):
        p = "league/400.l.9/standings"
        self.rc.final_keys.add("400.l.9")
        self.rc.get(self.y, p)
        import json
        hit = self.rc.read(p); hit["t"] -= 10 ** 7
        with open(self.rc._file(p), "w", encoding="utf-8") as f:
            json.dump(hit, f)
        self.y.force_fresh = True
        self.rc.get(self.y, p)
        self.rc.wait_idle(2)
        self.assertEqual(len(self.y.calls), 1)

    def test_refresh_button_asks_now(self):
        p = "league/470.l.1/standings"
        self.rc.get(self.y, p)
        self.y.answer = {"v": 3}
        self.y.force_fresh = True
        self.assertEqual(self.rc.get(self.y, p), {"v": 3})
        self.assertEqual(len(self.y.calls), 2)


class SavedPages(unittest.TestCase):
    def test_built_once_then_from_disk(self):
        support.api("/api/history")
        old_dir, old_demo = yff_app.PAGE_CACHE_DIR, yff_app.DEMO["on"]
        yff_app.PAGE_CACHE_DIR = tempfile.mkdtemp()
        built = []
        try:
            yff_app.DEMO["on"] = False
            body = {"league": support.LEAGUE, "season": 2026}
            for _ in range(2):
                out = yff_app._page_cached("/api/insights", body, lambda: built.append(1) or {"x": len(built)})
                self.assertEqual(out, {"x": 1})
            yff_app._PAGE_MEM.clear()   # a new start: from disk, not rebuilt
            self.assertEqual(yff_app._page_cached("/api/insights", body, lambda: built.append(1) or {"x": 9}), {"x": 1})
            self.assertEqual(len(built), 1)
            self.assertEqual(len(os.listdir(yff_app.PAGE_CACHE_DIR)), 1)
            # a different week is a different page
            yff_app._page_cached("/api/insights", dict(body, season=2025), lambda: built.append(1) or {"x": 2})
            self.assertEqual(len(built), 2)
        finally:
            yff_app.DEMO["on"] = old_demo
            yff_app.PAGE_CACHE_DIR = old_dir
            yff_app._PAGE_MEM.clear()

    def test_fresh_endpoint(self):
        out = yff_app.api("/api/fresh", {"since": -1, "wait": 0.1})
        self.assertTrue(out["changed"])
        self.assertFalse(yff_app.api("/api/fresh", {"since": out["rev"], "wait": 0.1})["changed"])


if __name__ == "__main__":
    unittest.main()
