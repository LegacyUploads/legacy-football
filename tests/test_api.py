"""Endpoints: contract shapes from docs/API.md, timings, the token check, roster downloads, exports."""

import http.client
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer

import support
import yff
import yff_app
import yff_rosters
import yff_stats

TIMINGS = {}


def timed(name, path, **body):
    t = time.time()
    out = support.api(path, **body)
    TIMINGS[name] = time.time() - t
    return out


class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        support.demo_on()
        cls.blocks = support.contract_blocks()

    def check(self, expected, actual):
        probs = support.shape_problems(expected, actual)
        self.assertEqual(probs, [], "\n".join(probs[:10]))

    def test_shapes(self):
        b = self.blocks
        self.check(b[1][0], support.api("/api/history"))
        self.check(b[2][0], support.api("/api/insights", season=2026))
        self.check(b[2][0], support.api("/api/insights", season=2025))
        self.check(b[2][0], support.api("/api/insights", season=2026, week=9))
        self.check(b[3][0], support.api("/api/weekly", season=2026, week=13))
        self.check(b[3][0], support.api("/api/weekly", season=2025, week=14, tone="roast"))
        self.check(b[3][0], support.api("/api/weekly", season=2026, week=14))  # in progress: a preview
        self.check(b[4][0], support.api("/api/manager", pid="DEMO1"))
        self.check(b[4][0], support.api("/api/manager", pid="DEMO10"))
        self.check(b[5][0], support.api("/api/trophies"))
        self.check(support.MANAGERS_SHAPE, support.api("/api/managers"))
        self.check(support.ELO_SHAPE, support.api("/api/elo"))
        self.check(support.ROSTER_STATUS_SHAPE, support.api("/api/rosters/status"))
        for sec in (10, 12):
            for block in b.get(sec, []):  # the Plate additions, keyed by endpoint
                for path, shape in block.items():
                    if path.startswith("/api/"):
                        body = {"/api/insights": {"season": 2026}, "/api/weekly": {"season": 2026, "week": 13},
                                "/api/manager": {"pid": "DEMO6"}}.get(path, {})
                        self.check(shape, support.api(path, **body))

    def test_plain_errors(self):
        with self.assertRaises(yff.YffError):
            support.api("/api/weekly", season=1999)
        with self.assertRaises(yff.YffError):
            support.api("/api/manager", pid="nobody")
        with self.assertRaises(yff.YffError):
            support.api("/api/weekly", season=2026, week=13, tone="sarcastic")


class Timings(unittest.TestCase):
    def test_each_endpoint_is_quick(self):
        support.ensure_rosters()
        yff_app._LEAGUES.clear()
        yff_stats._ODDS_CACHE.clear()
        timed("history (cold)", "/api/history")
        timed("insights 2026 (cold odds)", "/api/insights", season=2026)
        timed("insights 2024 (cold odds)", "/api/insights", season=2024)
        timed("weekly 2026 wk 13", "/api/weekly", season=2026, week=13)
        timed("weekly 2025 wk 9 (cold odds)", "/api/weekly", season=2025, week=9)
        timed("weekly 2026 wk 14 (preview)", "/api/weekly", season=2026, week=14)
        timed("managers", "/api/managers")
        timed("manager", "/api/manager", pid="DEMO1")
        timed("trophies (with rosters)", "/api/trophies")
        timed("elo", "/api/elo")
        timed("rosters/status", "/api/rosters/status")
        exp = tempfile.mkdtemp()
        old, yff_app.EXPORT_DIR = yff_app.EXPORT_DIR, exp
        try:
            timed("export/week", "/api/export/week", season=2026, week=13)
        finally:
            yff_app.EXPORT_DIR = old
            shutil.rmtree(exp)
        print("\nEndpoint timings on the demo league (rosters downloaded):")
        for k, v in TIMINGS.items():
            print(f"  {k:32s} {v * 1000:7.0f} ms")
        for k, v in TIMINGS.items():
            self.assertLess(v, 3.0, k)


class Http(unittest.TestCase):
    def test_token_and_localhost(self):
        support.demo_on()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), yff_app.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            self.assertEqual(srv.server_address[0], "127.0.0.1")
            port = srv.server_address[1]

            def post(path, body, token):
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
                hdr = {"Content-Type": "application/json"}
                if token:
                    hdr["X-Token"] = token
                c.request("POST", path, json.dumps(body), hdr)
                r = c.getresponse()
                out = r.status, json.loads(r.read() or b"{}")
                c.close()
                return out
            self.assertEqual(post("/api/insights", {"league": support.LEAGUE}, None)[0], 403)
            self.assertEqual(post("/api/insights", {"league": support.LEAGUE}, "wrong")[0], 403)
            code, data = post("/api/insights", {"league": support.LEAGUE, "season": 2026}, yff_app.TOKEN)
            self.assertEqual(code, 200)
            self.assertIn("teams", data)
            code, data = post("/api/weekly", {"league": support.LEAGUE, "season": 1999}, yff_app.TOKEN)
            self.assertEqual(code, 400)
            self.assertIn("error", data)
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
            c.request("GET", "/")
            self.assertIn(yff_app.TOKEN.encode(), c.getresponse().read())
            c.close()
        finally:
            srv.shutdown()
            srv.server_close()


class Rosters(unittest.TestCase):
    def setUp(self):
        support.demo_on()
        self.log = []
        self.real = yff.Yahoo.get_raw
        log = self.log
        real = self.real

        def counting(y, path):
            log.append(path)
            return real(y, path)
        yff.Yahoo.get_raw = counting

    def tearDown(self):
        yff.Yahoo.get_raw = self.real

    def rosters_requested(self, start=0):
        return [p for p in self.log[start:] if "/roster;" in p]

    def test_download_resume_never_repeat(self):
        support.clear_rosters()
        h = support.history()
        lk = support.LEAGUE
        real = self.real
        job = yff_rosters.JOB

        def stopper(y, path):
            self.log.append(path)
            if len(self.rosters_requested()) == 30:
                job.stop()
            return real(y, path)
        yff.Yahoo.get_raw = stopper
        job.start(h, lk, "current", demo=True)
        job.wait(60)
        st = support.api("/api/rosters/status")
        self.assertFalse(st["running"])
        self.assertEqual(st["stopped"], "stopped by request")
        first = self.rosters_requested()
        self.assertEqual(len(first), 30)
        cur = [s for s in st["seasons"] if s["season"] == 2026][0]
        self.assertLess(cur["weeks_cached"], cur["weeks_total"])
        # resume: only what's missing, nothing twice
        yff.Yahoo.get_raw = lambda y, p: (self.log.append(p), real(y, p))[1]
        n0 = len(self.log)
        st = support.api("/api/rosters/download", scope="current")
        job.wait(60)
        second = self.rosters_requested(n0)
        self.assertFalse(set(first) & set(second))
        self.assertEqual(len(first) + len(second), 13 * 12)
        st = support.api("/api/rosters/status")
        cur = [s for s in st["seasons"] if s["season"] == 2026][0]
        self.assertEqual(cur["weeks_cached"], cur["weeks_total"])
        self.assertIsNone(st["last_error"])
        # again: no roster requests at all (the unfinished season's transactions list is the only refresh)
        n1 = len(self.log)
        support.api("/api/rosters/download", scope="current")
        job.wait(60)
        self.assertEqual(self.rosters_requested(n1), [])
        self.assertTrue(all("transactions" in p for p in self.log[n1:]))
        # every season, then once more: nothing new
        support.api("/api/rosters/download", scope="all")
        job.wait(300)
        n2 = len(self.log)
        support.api("/api/rosters/download", scope="all")
        job.wait(60)
        self.assertEqual(self.rosters_requested(n2), [])
        allreq = self.rosters_requested()
        self.assertEqual(len(allreq), len(set(allreq)))
        self.assertTrue(all(s["weeks_cached"] == s["weeks_total"] for s in support.api("/api/rosters/status")["seasons"]))
        h2 = support.api("/api/history")
        self.assertTrue(all(s["has_rosters"] for s in h2["seasons"]))
        # the cache file is valid JSON written atomically (no temp file left behind)
        with open(yff_rosters.cache_path()) as f:
            self.assertIn(lk, json.load(f)["leagues"])
        self.assertFalse(os.path.exists(yff_rosters.cache_path() + ".tmp"))
        support._STATE["rosters"] = True

    def test_throttle_when_not_demo(self):
        old = yff_rosters.MIN_INTERVAL
        yff_rosters.MIN_INTERVAL = 0.25
        try:
            t = time.time()
            yff_rosters.JOB._run([("draft", support.LEAGUE, None, None)] * 3, False, None)
            self.assertGreaterEqual(time.time() - t, 0.5)
        finally:
            yff_rosters.MIN_INTERVAL = old

    def test_update_button_gets_results_then_missing_details(self):
        r = support.api("/api/update")
        self.assertIn("changed", r)
        self.assertIn("running", r)
        for _ in range(600):
            if not support.api("/api/rosters/status")["running"]:
                break
            time.sleep(0.05)
        st = support.api("/api/rosters/status")
        self.assertFalse(st["running"])
        self.assertEqual(st["requests_needed"]["current"], 0)   # this season's player details are all saved now

    def test_trades_fall_back_and_keep_the_error(self):
        seen = []
        def picky(y, path):
            if "transactions;types=trade" in path:
                seen.append(path)
                if ";start=" in path:
                    raise yff.YffError("Yahoo API 400 (bad paging)")
            return self.real(y, path)
        yff.Yahoo.get_raw = picky
        yff_rosters.JOB._run([("trades", support.LEAGUE, None, None)], True, None)
        self.assertEqual(len(seen), 2)
        self.assertIsNotNone(yff_rosters.CACHE.extra(support.LEAGUE, "trades"))
        self.assertIsNone(yff_rosters.CACHE.extra(support.LEAGUE, "trades_error"))
        def broken(y, path):
            if "transactions;types=trade" in path:
                raise yff.YffError("Yahoo API 500 (no)")
            return self.real(y, path)
        yff.Yahoo.get_raw = broken
        yff_rosters.JOB._run([("trades", support.LEAGUE, None, None)], True, None)
        self.assertIn("Yahoo API 500", yff_rosters.CACHE.extra(support.LEAGUE, "trades_error"))

    def test_stops_after_repeated_errors(self):
        def broken(y, path):
            if "/roster;" in path:
                raise yff.YffError("Yahoo API 999 (rate limited)")
            return self.real(y, path)
        yff.Yahoo.get_raw = broken
        support.clear_rosters()
        yff_rosters.JOB.start(support.history(), support.LEAGUE, "current", demo=True)
        yff_rosters.JOB.wait(60)
        st = support.api("/api/rosters/status")
        self.assertIn("errors in a row", st["stopped"])
        self.assertEqual(st["done"], yff_rosters.MAX_ERRORS - 1)
        self.assertIn("999", st["last_error"])
        yff.Yahoo.get_raw = self.real
        support.ensure_rosters()


class Export(unittest.TestCase):
    def test_writes_both_files_without_secrets(self):
        support.demo_on()
        cfg_path = os.path.join(yff.CONFIG_DIR, "config.json")
        secrets = {"client_id": "fake-client-id-123", "client_secret": "fake-client-secret-456",
                   "access_token": "fake-access-token-789", "refresh_token": "fake-refresh-token-000", "demo": True}
        with open(cfg_path, "w") as f:
            json.dump(secrets, f)
        exp = tempfile.mkdtemp()
        old, yff_app.EXPORT_DIR = yff_app.EXPORT_DIR, exp
        try:
            out = support.api("/api/export/week", season=2026, week=13)
            self.assertEqual(os.path.basename(out["json_path"]), "2026-week-13.json")
            self.assertEqual(os.path.basename(out["md_path"]), "2026-week-13.md")
            for p in (out["json_path"], out["md_path"]):
                self.assertTrue(os.path.isfile(p))
                with open(p, encoding="utf-8") as f:
                    text = f.read()
                for v in list(secrets.values())[:4] + [yff_app.TOKEN]:
                    self.assertNotIn(v, text)
            with open(out["json_path"], encoding="utf-8") as f:
                data = json.load(f)
            self.assertIn("facts", data)
            self.assertIn("managers", data)
            self.assertTrue(data["facts_check"]["ok"])
            with open(out["md_path"], encoding="utf-8") as f:
                md = f.read()
            self.assertTrue(md.startswith("# "))
            self.assertIn("## Awards", md)
        finally:
            yff_app.EXPORT_DIR = old
            shutil.rmtree(exp)
            os.remove(cfg_path)


if __name__ == "__main__":
    unittest.main()
