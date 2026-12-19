"""Fixes from the 1.6.1 code review: local-only requests, request bodies, safe config saves, demo switch."""

import http.client
import json
import os
import threading
import unittest
from http.server import ThreadingHTTPServer

import support  # noqa: F401  (sets a temporary YFF_HOME first)
import yff
import yff_app


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), yff_app.Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"X-Token": yff_app.TOKEN, "Content-Type": "application/json"}
        h.update(headers or {})
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        return r.status, r.read()

    def test_page_and_api_answer_on_localhost(self):
        self.assertEqual(self.req("GET", "/")[0], 200)
        self.assertEqual(self.req("GET", "/", headers={"Host": f"localhost:{self.port}"})[0], 200)
        self.assertEqual(self.req("POST", "/api/status", b"{}")[0], 200)

    def test_other_host_names_are_turned_away(self):
        evil = {"Host": f"attacker.example:{self.port}"}
        status, body = self.req("GET", "/", headers=evil)
        self.assertEqual(status, 403)
        self.assertNotIn(yff_app.TOKEN.encode(), body)
        self.assertEqual(self.req("POST", "/api/status", b"{}", headers=evil)[0], 403)
        self.assertEqual(self.req("POST", "/api/status", b"{}", headers={"Origin": "http://attacker.example"})[0], 403)

    def test_bad_bodies_get_400(self):
        for body in (b"[]", b"not json", b'"x"'):
            self.assertEqual(self.req("POST", "/api/status", body)[0], 400)


class ConfigSaves(unittest.TestCase):
    def test_token_refresh_keeps_newer_settings(self):
        cfg = yff.load_config()
        cfg.update(client_id="abc", client_secret="s", refresh_token="r1", default_league="old.l.1")
        yff.save_config(cfg)
        stale = dict(cfg)                       # a long job's copy
        disk = yff.load_config()
        disk["default_league"] = "new.l.2"      # the user changes a setting meanwhile
        yff.save_config(disk)
        real = yff.urllib.request.urlopen

        class Answer:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, *a):
                return json.dumps({"access_token": "A2", "refresh_token": "r2", "expires_in": 3600}).encode()

        yff.urllib.request.urlopen = lambda *a, **k: Answer()
        try:
            yff._token_request(stale, {"grant_type": "refresh_token", "refresh_token": "r1"})
        finally:
            yff.urllib.request.urlopen = real
        now = yff.load_config()
        self.assertEqual((now["default_league"], now["access_token"], now["refresh_token"]), ("new.l.2", "A2", "r2"))
        self.assertFalse(os.path.exists(yff.CONFIG_PATH + ".tmp"))


if __name__ == "__main__":
    unittest.main()


class PregameOdds(unittest.TestCase):
    def test_final_results_are_not_pregame_odds(self):
        self.assertIsNone(yff._pregame_wp(1.0))
        self.assertIsNone(yff._pregame_wp(0))
        self.assertIsNone(yff._pregame_wp(None))
        self.assertEqual(yff._pregame_wp(0.34), 0.34)


class PeopleMatching(unittest.TestCase):
    """Yahoo hides account ids (and sometimes nicknames): people are matched by nickname, then team name."""

    def season(self, yr, teams):
        return {"season": str(yr), "name": "L", "finished": True, "league_key": f"x.l.{yr}", "games": [],
                "teams": {f"x.l.{yr}.t.{i}": {"guid": "--hidden--", "nickname": n, "team": t, "rank": str(i)}
                          for i, (n, t) in enumerate(teams, 1)}}

    def test_hidden_nicknames_follow_the_team_name(self):
        seasons = [self.season(2013, [("--hidden--", "Man Ranch"), ("--hidden--", "Sozin")]),
                   self.season(2014, [("Greg", "Man Ranch"), ("--hidden--", "Sozin")]),
                   self.season(2015, [("Greg", "Man Ranch"), ("--hidden--", "Letssssss goooooo")]),
                   self.season(2016, [("Greg", "Man Ranch"), ("--hidden--", "Letsssssssss Goooo")])]
        who = yff._resolve_people(seasons)
        self.assertEqual(who[("2013", "x.l.2013.t.1")], "nick:greg")             # hidden, but Greg's team name
        self.assertEqual(who[("2013", "x.l.2013.t.2")], who[("2014", "x.l.2014.t.2")])  # Sozin both years
        self.assertEqual(who[("2015", "x.l.2015.t.2")], who[("2016", "x.l.2016.t.2")])  # spelling tweak
        h = yff.assemble_history(seasons)
        self.assertEqual(len(h["people"]), 3)

    def test_never_merges_two_teams_from_the_same_season(self):
        seasons = [self.season(2019, [("Greg", "Man Ranch"), ("--hidden--", "Man Ranch II")])]
        who = yff._resolve_people(seasons)
        self.assertNotEqual(who[("2019", "x.l.2019.t.1")], who[("2019", "x.l.2019.t.2")])

    def test_owner_merges_and_undo(self):
        seasons = [self.season(2013, [("A", "One")]), self.season(2014, [("B", "Two")])]
        h = yff.assemble_history(seasons, {"nick:a": "nick:b"})
        self.assertEqual([p["id"] for p in h["people"]], ["nick:b"])
        self.assertEqual(len(yff.assemble_history(seasons)["people"]), 2)
