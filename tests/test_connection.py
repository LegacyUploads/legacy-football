"""The Yahoo status button: what each Yahoo answer turns into, that answers are reused (Yahoo traffic stays
light), and that it checks your real keys even in demo mode. Yahoo is never contacted: its answers are faked."""

import json
import os
import unittest
import urllib.error

import support  # noqa: F401  (sets a temporary YFF_HOME first)
import yff
import yff_app

NOT_AUTHORIZED = ('{"error":{"xml:lang":"en-us","yahoo:uri":"http://fantasysports.yahooapis.com/fantasy/v2/users",'
                  '"description":"This application is not authorized to perform this action","detail":""}}')


class FakeYahoo:
    """Stands in for the real Yahoo request; counts how often it is asked."""

    def __init__(self, answer):
        self.answer, self.calls = answer, 0

    def __call__(self, y, path):
        self.calls += 1
        if isinstance(self.answer, BaseException):
            raise self.answer
        return self.answer


class Connection(unittest.TestCase):
    def setUp(self):
        self.cfg_path = yff.CONFIG_PATH
        self.saved = open(self.cfg_path).read() if os.path.exists(self.cfg_path) else None
        self.real = yff_app._UNTRACKED_GET_RAW
        yff_app.CONN.update(result=None, at=0.0)
        self.sign_in()

    def tearDown(self):
        yff_app._UNTRACKED_GET_RAW = self.real
        yff_app.CONN.update(result=None, at=0.0)
        if self.saved is None:
            if os.path.exists(self.cfg_path):
                os.remove(self.cfg_path)
        else:
            with open(self.cfg_path, "w") as f:
                f.write(self.saved)

    def sign_in(self, **extra):
        cfg = yff.load_config()
        cfg.update(client_id="dj0yJmk9TestAppKeyAbCd", client_secret="secret", refresh_token="r",
                   access_token="a", expires_at=9e12, **extra)
        yff.save_config(cfg)

    def fake(self, answer):
        f = FakeYahoo(answer)
        yff_app._UNTRACKED_GET_RAW = f
        return f

    def test_waiting_for_access_shows_yahoos_words(self):
        f = self.fake(yff.YffError("Yahoo API 403 for users;use_login=1/games;game_keys=nfl/leagues\n" + NOT_AUTHORIZED))
        s = yff_app.connection_status()
        self.assertEqual(s["state"], "waiting")
        self.assertEqual(s["http_status"], 403)
        self.assertEqual(s["yahoo_message"], "This application is not authorized to perform this action")
        self.assertEqual(s["app_key"], "…AbCd")
        self.assertEqual(f.calls, 1)

    def test_connected_counts_leagues(self):
        self.fake({"fantasy_content": {"users": {"0": {"user": [{}, {"games": [{"league_key": "461.l.1"}, {"league_key": "461.l.2"}]}]}}}})
        s = yff_app.connection_status()
        self.assertEqual((s["state"], s["leagues"], s["http_status"]), ("connected", 2, 200))

    def test_signed_out_asks_nobody(self):
        cfg = yff.load_config()
        cfg.pop("refresh_token", None)
        yff.save_config(cfg)
        f = self.fake({})
        self.assertEqual(yff_app.connection_status(refresh=True)["state"], "signed_out")
        self.assertEqual(f.calls, 0)

    def test_other_answers(self):
        cases = [
            (yff.YffError('token request failed (400): {"error":"invalid_grant","error_description":"Invalid refresh token"}'),
             "expired", "Invalid refresh token"),
            (yff.YffError("Yahoo API 401 for x\n<?xml version='1.0'?><error><description>Please provide valid credentials."
                          "</description></error>"), "expired", "Please provide valid credentials."),
            (yff.YffError("Yahoo API 999 for x\nRequest denied"), "busy", "Request denied"),
            (yff.YffError("Yahoo API 503 for x\n"), "down", ""),
            (urllib.error.URLError("getaddrinfo failed"), "offline", "getaddrinfo failed"),
            (ValueError("strange"), "error", "strange"),
        ]
        for err, state, words in cases:
            with self.subTest(state=state):
                yff_app.CONN.update(result=None, at=0.0)
                self.fake(err)
                s = yff_app.connection_status()
                self.assertEqual(s["state"], state)
                self.assertEqual(s["yahoo_message"] or "", words)

    def test_answers_are_reused(self):
        f = self.fake({"league_key": "x"})
        yff_app.connection_status()
        yff_app.connection_status()                 # within 10 minutes: no new request
        yff_app.connection_status(refresh=True)     # "Check now" twice within 10 seconds: still one request
        self.assertEqual(f.calls, 1)
        yff_app.CONN["at"] -= yff_app.CONN_MIN_GAP + 1
        yff_app.connection_status(refresh=True)     # "Check now" after that asks again
        self.assertEqual(f.calls, 2)
        yff_app.CONN["at"] -= yff_app.CONN_TTL + 1
        yff_app.connection_status()                 # and so does anything after 10 minutes
        self.assertEqual(f.calls, 3)

    def test_learns_from_the_apps_own_requests(self):
        self.fake(yff.YffError("Yahoo API 403 for league/x\n" + NOT_AUTHORIZED))
        with self.assertRaises(yff.YffError):
            yff_app._tracked_get_raw(yff.Yahoo(yff.load_config()), "league/x")
        f = self.fake({})
        s = yff_app.connection_status()
        self.assertEqual((s["state"], f.calls), ("waiting", 0))   # known already: no extra request

    def test_a_bad_page_request_is_not_a_connection_problem(self):
        self.fake({"league_key": "x"})
        yff_app.connection_status()
        self.fake(yff.YffError("Yahoo API 400 for league/nope\nbad key"))
        with self.assertRaises(yff.YffError):
            yff_app._tracked_get_raw(yff.Yahoo(yff.load_config()), "league/nope")
        self.assertEqual(yff_app.connection_status()["state"], "connected")

    def test_checks_real_keys_in_demo_mode(self):
        support.demo_on()
        f = self.fake(yff.YffError("Yahoo API 403 for x\n" + NOT_AUTHORIZED))
        s = yff_app.api("/api/connection", {"refresh": True})
        self.assertEqual((s["state"], s["demo"], f.calls), ("waiting", True, 1))

    def test_status_never_contains_keys_or_tokens(self):
        self.fake({"league_key": "x"})
        text = json.dumps(yff_app.connection_status())
        for secret in ("dj0yJmk9TestAppKeyAbCd", "secret", '"r"', '"a"'):
            self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
