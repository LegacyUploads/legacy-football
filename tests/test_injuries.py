"""Injury news from Rotoworld (yff_news) and how The Weekly uses it: only a starter hurt during the game counts."""

import datetime
import unittest

import support
import yff_news as N
import yff_rosters
import yff_weekly as W

ITEM = """<div class="PlayerNewsPost" style="--teamColor: #a71930">
<div class="PlayerNewsPost-player"><h2 class="PlayerNewsPost-name"><div class="PlayerNewsPost-name-container"><a href="https://www.nbcsports.com/nfl/{slug}/7614"><span class="PlayerNewsPost-firstName">{first}</span> <span class="PlayerNewsPost-lastName">{last}</span></a></div></h2>
<div class="PlayerNewsPost-team"><span class="PlayerNewsPost-team-abbr">{team}</span><span class="PlayerNewsPost-position">{pos}</span><span class="PlayerNewsPost-number">#5</span></div></div>
<div class="PlayerNewsPost-content"><h3 class="PlayerNewsPost-headline">{head}</h3>
<div class="PlayerNewsPost-analysis"><p>{body}</p><div class="PlayerNewsPost-author">-&nbsp;<a href="#">Writer</a></div></div>
<div class="PlayerNewsPost-footer"><div class="PlayerNewsPost-type">Injury</div><div class="PlayerNewsPost-footer-meta">
<div class="PlayerNewsPost-date" data-timestamp="" data-date="{date}" data-min-ago="true">2m ago</div></div></div>
<a class="Pill-button PlayerNewsPost-moreNewsLink" href="https://www.nbcsports.com/nfl/{slug}/7614/news">More</a></div></div>"""


def page(*items):
    return "<html><body>" + "".join(ITEM.format(**i) for i in items) + "</body></html>"


def item(first, last, team, head, date, pos="Wide Receiver", body=""):
    return dict(first=first, last=last, team=team, head=head, date=date, pos=pos, body=body, slug=f"{first}-{last}".lower())


class Parse(unittest.TestCase):
    def test_reads_each_post(self):
        got = N.parse(page(item("Drake", "London", "ATL", "Drake London (knee) left Sunday&#8217;s game and did not return.", "2026-12-14T21:03:40.228Z", body="He was hurt in the third quarter.")))
        self.assertEqual(len(got), 1)
        x = got[0]
        self.assertEqual((x["name"], x["team"], x["pos"], x["date"]), ("Drake London", "ATL", "WR", "2026-12-14T21:03:40.228Z"))
        self.assertIn("did not return", x["headline"])
        self.assertEqual(x["analysis"], "He was hurt in the third quarter.")
        self.assertTrue(x["url"].endswith("/drake-london/7614"))

    def test_in_game_or_not(self):
        yes = ["Drake London (knee) left Sunday's game against the Saints and did not return.",
               "Bijan Robinson was carted off in the fourth quarter of Sunday's win.",
               "Puka Nacua (ankle) is questionable to return to Monday's game.",
               "Jonathan Taylor suffered a hamstring injury during the second quarter."]
        no = ["Tank Dell (shoulder) was limited in Wednesday's practice.",
              "Kyler Gordon is week-to-week after suffering a hamstring injury in pregame warmups.",
              "Davante Adams (hamstring) will practice this week."]
        for h in yes:
            self.assertTrue(N.in_game({"headline": h}), h)
        for h in no:
            self.assertFalse(N.in_game({"headline": h}), h)
        self.assertEqual(N.body_part({"headline": yes[0]}), "knee")
        self.assertEqual(N.body_part({"headline": yes[3]}), "hamstring")

    def test_collect_stops_once_past_the_window(self):
        since = datetime.datetime(2026, 12, 10, tzinfo=datetime.timezone.utc)
        pages = {1: page(item("A", "One", "ATL", "x", "2026-12-14T10:00:00Z"), item("B", "Two", "ATL", "x", "2026-12-12T10:00:00Z")),
                 2: page(item("C", "Three", "ATL", "x", "2026-12-11T10:00:00Z"), item("D", "Four", "ATL", "x", "2026-12-09T10:00:00Z")),
                 3: page(item("E", "Five", "ATL", "x", "2026-12-01T10:00:00Z"))}
        asked = []
        items, complete = N.collect(since, fetch=lambda p: asked.append(p) or pages[p], sleep=lambda s: None)
        self.assertEqual(asked, [1, 2])
        self.assertTrue(complete)
        self.assertEqual([x["name"] for x in items], ["A One", "B Two", "C Three"])

    def test_name_team_and_position_must_match(self):
        start = datetime.datetime(2026, 12, 10, tzinfo=datetime.timezone.utc)
        end = start + datetime.timedelta(days=7)
        news = [{"name": "Josh Allen", "team": "JAX", "pos": "Linebacker", "date": "2026-12-14T20:00:00Z", "headline": "Josh Allen left Sunday's game and did not return."},
                {"name": "D.K. Metcalf Jr.", "team": "PIT", "pos": "WR", "date": "2026-12-14T20:00:00Z", "headline": "DK Metcalf (hip) left Sunday's game."}]
        self.assertIsNone(N.hurt_mid_game(news, {"name": "Josh Allen", "nfl": "Buf", "pos": "QB"}, start, end))
        self.assertIsNone(N.hurt_mid_game(news, {"name": "Josh Allen", "nfl": "", "pos": "QB"}, start, end))   # the linebacker, not him
        self.assertIsNotNone(N.hurt_mid_game(news, {"name": "DK Metcalf", "nfl": "Pit", "pos": "WR"}, start, end))
        self.assertIsNone(N.hurt_mid_game(news, {"name": "DK Metcalf", "nfl": "Pit", "pos": "WR"}, end, end + datetime.timedelta(days=1)))


class Refetch(unittest.TestCase):
    def test_news_fetched_before_the_window_closed_is_fetched_again(self):
        lg = support.ensure_rosters()
        s = next(x for x in lg.h["seasons"] if int(x["season"]) == 2026)
        lk = s["league_key"]
        last = max(w for w, _ in yff_rosters.season_team_weeks(lg.h, s))
        old = yff_rosters.CACHE.extra(lk, "injury_news")
        try:
            base = {"start": "2026-12-10T05:00:00+00:00", "end": "2026-12-18T05:00:00+00:00", "items": []}
            yff_rosters.CACHE.put_extra(lk, "injury_news", {str(last): {**base, "fetched": "2026-12-16T03:00:00+00:00"},
                                                             str(last - 1): {**base, "fetched": "2026-12-19T03:00:00+00:00"}})
            self.assertEqual(yff_rosters.news_weeks_needed(lg.h, s), [last])
        finally:
            yff_rosters.CACHE.put_extra(lk, "injury_news", old)


class InTheWeekly(unittest.TestCase):
    def test_a_hurt_starter_shows_up_and_the_numbers_check(self):
        lg = support.ensure_rosters()
        season, week = 2026, 13
        lk = lg.season(season).league_key
        lu = lg.lineups(season, week)
        g = next(x for x in lg.season(season).games if x["week"] == week and x["ap"] != x["bp"])
        loser = g["b"] if g["ap"] > g["bp"] else g["a"]
        pl = max(lu[loser]["starters"], key=lambda p: p["pts"])
        start = datetime.datetime(2026, 11, 26, tzinfo=datetime.timezone.utc)
        news = {str(week): {"start": start.isoformat(), "end": (start + datetime.timedelta(days=8)).isoformat(),
                            "items": [{"name": pl["name"], "team": pl.get("nfl", ""), "pos": pl["pos"].split(",")[0], "date": "2026-11-30T20:00:00Z",
                                       "headline": f"{pl['name']} (ankle) left Sunday's game and did not return.", "analysis": ""}]}}
        old = yff_rosters.CACHE.extra(lk, "injury_news")
        yff_rosters.CACHE.put_extra(lk, "injury_news", news)
        try:
            for tone in ("brutal", "broadcast"):
                r = W.build_weekly(lg, season, week, tone)
                self.assertTrue(r["facts_check"]["ok"], (tone, r["facts_check"]["problems"][:1]))
                blob = " ".join([m["paragraph"] for m in r["managers"]] + [m["text"] for m in r["matchups"]]
                                + ([r["gotw"]["text"]] if r.get("gotw") and r["gotw"].get("text") else []))
                self.assertIn("mid-game", blob, tone)
                self.assertIn(pl["name"], blob)
        finally:
            yff_rosters.CACHE.put_extra(lk, "injury_news", old)


if __name__ == "__main__":
    unittest.main()
