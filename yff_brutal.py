"""
yff_brutal.py - the default Weekly voice ("Brutal", tone id "brutal"): no mercy.

Built on the harsh voice (yff_harsh, tone id "roast"): same facts, same structure, same placeholders. This module
replaces the jokes and the voice's own lines with meaner ones, takes the silver linings away from losers (each
"good news" line turns into more bad news), and gives every paragraph room for a fourth joke. Anything not
defined here comes from yff_harsh.

Still mean about results and decisions only: lineups, waiver moves, trades, the draft, the record, league
history (series records, the Plate, droughts, playoff chokes) and the roster as a fantasy team. Never anyone's real
life, looks, job, family, health, money or intelligence outside fantasy; no slurs, no profanity. Lines never start
with "That", "It" or "This" pointing back at the sentence before. Standard library only.
"""

import yff_harsh as H

# --------------------------------------------------------------------------- the joke pools
# Same keys and placeholders as yff_harsh.JABS. A key with fewer than 10 lines here also keeps the harsh lines,
# so no pool runs dry.

JABS = {
    "w_blowout": [
        "{n} won by {m}. {o} should check whether the lineup was submitted or just abandoned.",
        "{o} lost by {m}, and the box score reads like a coroner's report.",
        "A {m}-point loss is not a matchup, {o}; it is a donation.",
        "{n} beat {o} by {m}, and somewhere a league rule about mercy is being drafted.",
        "{o} got beaten by {m}. Nobody in the league has fallen that hard without a trapdoor.",
        "{n} won by {m}; {o} spent the week as a practice squad with a logo.",
        "{o} lost by {m} and should be legally required to start over from the waiver wire.",
        "Down {m} at the end, {o} was not competing so much as attending.",
        "{n} by {m}. {o} brought a lineup to a gunfight and forgot to load it.",
        "{o} lost by {m}. Even the auto-draft would have been insulted by that lineup.",
        "{n} won by {m}, and {o}'s lineup will be studied as a warning for years.",
    ],
    "w_close": [
        "{n} beat {o} by {m}, a game so bad both managers should apologize to the league.",
        "{n} won by {m}. Nobody won this game; {o} just lost it slightly more.",
        "{n} survived by {m}, which is the fantasy version of passing a class on a curve.",
        "A {m}-point win for {n}: one stat correction from losing to {o} instead.",
        "{n} won by {m}. Celebrating would require ignoring everything else about the lineup.",
        "{o} lost by {m}, and {n} won by the same {m}; neither one is a compliment.",
        "{n} beat {o} by {m}, a margin that proves nothing except that someone had to win.",
        "{n} by {m}. Two managers flailed for a week and one of them hit something.",
        "{n} won by {m}; {o} will spend all week finding the bench player who would have fixed it.",
        "{n} edged {o} by {m}, and the league is worse off for having watched it.",
    ],
    "w_ugly": [
        "{n} won with a score that loses to most of the league. {o} made that possible.",
        "{n} got a win out of a lineup that should have been benched as a unit.",
        "{n} won, but only because {o} somehow scored even less. Rock bottom has a basement.",
        "{n}'s winning score would be a loss against almost anyone else. Thank {o} for the charity.",
        "{n} won a mess of a game, and {o} lost a bigger mess, the only reason this paragraph has a W in it.",
    ],
    "w_lucky": [
        "{n} would have gone {w}-{l} against every team and still won. The schedule is doing all the managing.",
        "{n}'s week, worth {w}-{l} against every team, ended in a W. Frauds love a soft draw.",
        "{n} was {w}-{l} against the league and 1-0 against the one team that mattered. Pure theft.",
        "A week worth {w}-{l} against every team and a win: {n} should send the schedule a thank-you card.",
        "{n} would have gone {w}-{l} against every team. The record says winner; the math says fraud.",
    ],
    "w_weak_opp": [
        "{n} beat a lineup that quit before kickoff. {o} can't even lose with dignity.",
        "{n} won against {o}, which this week counts as beating a bye.",
        "Beating {o} this week took no skill, just a pulse and a full lineup.",
        "{n} beat {o}; {o} supplied the effort level of a team that already cashed out.",
        "{o} handed {n} the win and didn't even ask for a receipt.",
    ],
    "w_underdog": [
        "Nobody gave {n} a chance, and {o} still found a way to lose to that roster.",
        "{n} won as the underdog. {o} choked as the favorite, which is worse.",
        "{o} was supposed to win this and lost anyway. Favorites who lose to {n} should be shamed.",
        "{n} pulled the upset, and {o} will be hearing about it until the draft.",
        "{o} lost as the favorite. Being projected to win and still losing is its own special category.",
    ],
    "w_any": [
        "{n} won, and will now act like the lineup was a plan.",
        "{n} won. Somebody will screenshot the score and leave out the context.",
        "{n} got the W, the kind that looks better in the standings than on film.",
        "{n} won and the group chat will hear about it, as if anyone asked.",
        "{n} beat {o}, which is less an achievement than a scheduling outcome.",
        "{n} won. Don't mistake one good week for a good team.",
        "{n} won, and the confidence is already outpacing the roster.",
        "{n} beat {o}. The bar was on the floor and {n} stepped over it.",
        "{n} won, a reminder that even bad teams get to win sometimes.",
        "{n} took down {o}. The trophy case remains as empty as before.",
        "{n} won. Enjoy it now; the schedule gets harder and the roster doesn't get better.",
        "{n} won and immediately started talking like a contender. Slow down.",
        "{n} beat {o}, which is what happens when the other guy sets an even worse lineup.",
        "{n} won. The roster still looks like a garage sale with a logo.",
        "{n} got the win; {o} provided the opposition in name only.",
        "{n} beat {o}, and the bragging will be wildly out of proportion to the result.",
        "{n} won, and {o} gets to explain this one to the league.",
        "{n} won, proving that a broken clock sets the right lineup twice a season.",
        "{n} won. Next week the roster goes back to being the roster.",
        "{n} beat {o}. The standings don't ask how, which is lucky for {n}.",
    ],
    "l_blowout": [
        "{n} lost by {m}. A lineup that bad should come with a public apology.",
        "{n} got beaten by {m}, a loss so complete the waiver wire is filing a complaint.",
        "Down {m} at the end, {n} wasn't in a game so much as in the way of one.",
        "{n} lost by {m}. Some losses are close; this one was a crime scene.",
        "{n} fell by {m}, the kind of loss that gets a manager's lineup privileges revoked.",
        "{n} lost by {m}, which is how a team looks when nobody is in charge of it.",
        "A {m}-point loss for {n}. There is no film study for this; just burn the tape.",
        "{n} lost to {o} by {m} and should be paying {o} for the lesson.",
        "{n} was beaten by {m}; even the kicker looked embarrassed to be on that roster.",
        "{n} lost by {m}. The lineup didn't show up, and honestly neither did the manager.",
        "{n} lost by {m}, a beating that will live in the league records and the group chat forever.",
    ],
    "l_close": [
        "{n} lost by {m}, and every one of those points is sitting on the bench, mocking {n}.",
        "A {m}-point loss for {n}: close enough to hurt, not close enough to excuse.",
        "{n} lost by {m}. One competent lineup decision would have flipped it, so naturally there wasn't one.",
        "{n} came up {m} short, which is the most {n} margin imaginable.",
        "{n} lost by {m}. Close losses are just regular losses with extra regret.",
        "{n} fell by {m} and will spend the week pretending it was bad luck. It was bad managing.",
        "{n} lost by {m}. Somewhere on that bench is the guy who would have won it.",
        "{n} lost a coin flip by {m}, and the coin was set by {n}.",
        "{n} lost by {m}; moral victories do not count in the standings, and neither does {n}.",
        "{n} lost by {m}, which is close enough to blame the lineup and too close to blame anything else.",
    ],
    "l_unlucky": [
        "{n} would have beaten {w} teams and lost to the one on the schedule. Choking has a schedule now.",
        "{n} would have gone {w}-{l} against every team and still lost. Being good for one week and losing anyway is a skill.",
        "{n}'s week, worth {w}-{l} against every team, ended in an L, which is exactly how {n}'s seasons go.",
        "A week worth {w}-{l} against every team and a loss: {n} found the only opponent who could beat it.",
        "{n} would have beaten {w} teams this week and drew the one that didn't care. Typical.",
    ],
    "l_low": [
        "{n}'s lineup has been reported missing, and nobody has filed the paperwork.",
        "{n} scored like the roster was auto-drafted by someone who hates {n}.",
        "{n} put up a score that should be reviewed by the commissioner for effort.",
        "{n}'s lineup looked like the waiver wire's leftovers, and it scored like them too.",
        "{n} played the whole week with the lineup of a team that already tanked for the Plate.",
        "{n}'s score this week would lose to a bench of backup kickers.",
        "{n} scored so little the league should refund the entry fee as an act of pity.",
        "{n} fielded a lineup, technically.",
        "{n}'s offense spent the week on a bye that nobody scheduled.",
        "{n} turned in a score that makes last place look like a career goal.",
        "{n}'s roster didn't play badly so much as not play at all.",
    ],
    "l_any": [
        "{n} lost, and the only surprise would have been the other way around.",
        "{n} lost to {o}. File it with the rest.",
        "{n} lost, which at this point is less a result than a habit.",
        "{n} took another L, and the roster is out of excuses even if {n} isn't.",
        "{n} lost to {o}, and {o} barely had to try.",
        "{n} lost. The team is bad, and the decisions are worse.",
        "{n} lost, a result the rest of the league penciled in before kickoff.",
        "{n} fell to {o}; somewhere, the draft board is still laughing.",
        "{n} lost, which is the most consistent thing about {n}'s team.",
        "{n} lost to {o} and will now blame injuries, the schedule and the moon.",
        "{n} lost. The lineup, the bench and the waiver claims all share the blame.",
        "{n} lost to {o}, and the excuses are already being drafted.",
        "{n} took the L, which fits right in with the rest of the record.",
        "{n} lost, and the team looked every bit as bad as the record says.",
        "{n} lost to {o}, the kind of loss that makes a manager reconsider the whole hobby.",
        "{n} lost again; the roster has the fight of a team already on the Plate.",
        "{n} lost to {o}, and nobody who has watched {n} manage is shocked.",
        "{n} lost. Rebuilding implies there was something built in the first place.",
        "{n} fell to {o}; that roster belongs in a museum of bad decisions.",
        "{n} lost, which is just {n} doing what {n} does.",
    ],
    "tie": [
        "A tie: two managers who looked at each other for a week and both blinked.",
        "{n} and {o} tied, and the league lost a week of its life watching it.",
        "{n} tied {o}. Neither earned a win; both earned some shame.",
        "A tie between {n} and {o}: twice the incompetence, half the result.",
        "{n} and {o} tied, the fantasy equivalent of two people missing each other with punches.",
    ],
    "bench_l": [
        "{n} benched the winning lineup and started the losing one. {bp} sat there and watched.",
        "{n} had {bp} on the bench and lost to {o}: not bad luck, a confession.",
        "{n} left {left} points on the bench and still lost. The wrong team took the field.",
        "{n} left {bp} on the bench in a loss to {o}. Lineup decisions this bad should cost a draft pick.",
        "{left} points on the bench, a loss on the record, and nobody to blame but {n}.",
        "{n} lost to {o} with {bp} riding the pine. {bp} should file for a trade.",
    ],
    "bench_w": [
        "{n} won with {left} points on the bench, which is winning despite the lineup, not because of it.",
        "{n} left {bp} on the bench and won anyway. {o} was that bad.",
        "{n} won while benching {bp}. The lineup was wrong; the opponent was worse.",
        "{left} points sat on {n}'s bench in a win. Even the wins come with lineup crimes.",
    ],
    "bench_any": [
        "{n} left {left} points on the bench; setting a lineup is the one thing {n} had to do.",
        "{left} points rotted on {n}'s bench this week, {bp}'s among them.",
        "{n}'s bench outplayed the decision-making again: {left} points unused.",
        "{n} had {bp} on the bench, which is a lot of points to forget about.",
    ],
    "dud": [
        "{dp} was a wasted start, and {n} will start {dp} again next week anyway.",
        "{n} started {dp}, who played like a bench player who wandered into the wrong lineup.",
        "{dp} gave {n} next to nothing, which is exactly what {n} should have expected.",
        "{dp} has been dead weight for weeks, and {n} keeps carrying the body.",
        "{n}'s {dp} start was so bad the waiver wire is offended.",
        "{dp} delivered almost nothing for {n}. Bench him, cut him, or at least stop bragging about him.",
        "{n} trusted {dp} again. {dp} returned the favor with next to nothing.",
    ],
    "streak_l": [
        "{n} has forgotten how to win, and the roster has no plans to remind {n}.",
        "{n}'s losing streak keeps going, the only thing on that roster with any staying power.",
        "{n} keeps losing, and the excuses are now longer than the streak.",
        "Another loss in a row for {n}; at this point the losing has momentum.",
        "{n}'s skid continues. The season is not slipping away; it already left.",
        "{n} is on a losing streak, and the lineup looks like it is trying to extend it.",
    ],
    "streak_w": [
        "{n} has won a few in a row and now thinks the roster is good. The schedule disagrees.",
        "{n}'s win streak is built on soft opponents and selective memory.",
        "{n} keeps winning, and the ego is growing faster than the points.",
        "{n} is on a streak. Enjoy it; streaks end, and {n}'s roster is the reason why.",
        "{n} has strung some wins together, which is the most organized the team has looked all year.",
    ],
    "snap": [
        "{n}'s streak is over, and the real team is back where it belongs.",
        "The streak ended for {n}. Reality had a few weeks off and came back angry.",
        "{n} finally lost, and the fraud alarm is going off.",
        "{n}'s run is done; the roster returned to its natural state.",
    ],
    "skid_over": [
        "{n} finally won a game, ending a skid that had become a lifestyle.",
        "{n} won, and the league is checking whether it counts.",
        "{n} ended the losing streak, mostly by drawing a team in worse shape.",
        "{n} won one. Don't call it a turnaround; call it a pause.",
    ],
    "series_owned": [
        "{n} is {w}-{l} against {o}, a rivalry in the same way a landlord and a tenant are rivals.",
        "{n} owns {o} at {w}-{l} all-time and charges rent every time they meet.",
        "{w}-{l} all-time: {n} doesn't play {o}; {n} collects from {o}.",
        "{n} is {w}-{l} against {o}, who keeps showing up like it might be different this time.",
    ],
    "series_own": [
        "{n} is {w}-{l} against {o}. {o} should be paying {n} a monthly fee.",
        "{n} improved to {w}-{l} against {o}, a series so lopsided it needs a handicap.",
        "{w}-{l} all-time: {o} is less {n}'s rival than {n}'s favorite opponent.",
        "{n} is {w}-{l} against {o}, and {o} should be embarrassed every time the matchup comes up.",
    ],
    "plate": [
        "Start measuring the bumper, {n}; {pm} is coming and it's custom-fit.",
        "{n} is driving straight at {pm}, and nobody is reaching for the wheel.",
        "{pm} is warming up for {n}. The decisions all season have earned it.",
        "{n} is one more bad lineup from {pm}, and there are always more bad lineups.",
        "{pm} has {n}'s name penciled in, and the pencil is pressing hard.",
        "{n} keeps losing like {pm} is a goal. At this rate it's a lock.",
    ],
    "plate_safe": [
        "{n} dodged {pm}, which is the entire highlight of {n}'s season.",
        "{n} escaped {pm}. Setting the bar at not finishing last and barely clearing it.",
        "{n} is safe from {pm}, the fantasy version of passing with a D-minus.",
        "{n} avoided {pm}; somebody frame the one accomplishment.",
    ],
    "odds_low": [
        "{n}'s playoff odds are a rounding error with a pulse.",
        "{n}'s playoff chances are now theoretical, like a unicorn or a good {n} trade.",
        "{n}'s playoff odds need a microscope and a generous attitude.",
        "{n} still has playoff odds the way a deleted file still has data: technically.",
        "{n}'s playoff hopes are on life support, and the lineup keeps pulling the plug.",
    ],
    "elim": [
        "{n} is eliminated. The season ended a while ago; the math just caught up.",
        "{n} is out, officially. Mock drafts and denial can start now.",
        "{n} is eliminated, which is a mercy for everyone who had to watch.",
        "{n} has been mathematically removed from relevance.",
        "{n} is out of the playoff race, right where the draft left {n}.",
    ],
    "clinched": [
        "{n} clinched, mostly because the rest of the league was worse at this.",
        "{n} is in the playoffs. Get ready for the first-round exit and the excuses after it.",
        "{n} clinched a spot, which only means a bigger stage for the choke.",
        "{n} made the playoffs. The bracket has a soft spot, and it's {n}.",
    ],
    "proj_miss": [
        "Yahoo believed in {n}. Yahoo has stopped believing in {n}.",
        "{n} missed the projection badly; even the algorithm feels used.",
        "{n} fell short of the projection, which was already low on purpose.",
        "Yahoo projected more for {n}. Yahoo, like everyone else, overestimated {n}.",
    ],
    "proj_beat": [
        "{n} beat the projection, which says Yahoo knows {n}'s team a little too well.",
        "{n} topped the projection. When the bar is that low, stepping over it isn't news.",
        "{n} beat the projection, and the projection is demanding a recount.",
    ],
    "belt_holder": [
        "{n} holds the Belt, a reminder that the playoffs are a lottery and {n} bought a ticket.",
        "{n} has the Belt, which is the only reason anyone remembers {n}'s season.",
        "{n} wears the Belt this week, loosely, like it belongs to someone else.",
    ],
    "belt_keep": [
        "{n} keeps the Belt one more week, mostly because the challenger folded.",
        "{n} hangs on to the Belt by default; the opponent forgot to take it.",
        "{n} survives with the Belt, which is more luck than title defense.",
    ],
    "belt_drop": [
        "{n} hands over the Belt without a fight, which tracks.",
        "{n} lost the Belt, and nobody is surprised it didn't fit.",
        "{n} drops the Belt; the reign was short and the ending was predictable.",
    ],
    "champion": [
        "{n} is the champion, and the league will be hearing about it every single day until the draft.",
        "{n} won the title, so brace for a year of {n} explaining fantasy football to people who didn't ask.",
        "{n} beat {o} for the title, and {o} will be replaying this one in the shower for months.",
        "{n} is the champ. The group chat is about to become unbearable.",
        "{n} won it all, mostly by being the last team standing in a league full of bad decisions.",
        "{n} hoists the trophy. Somewhere, {o} is drafting an excuse.",
        "{n} won a title with a roster the rest of the league ignored all year. Everyone should be embarrassed.",
        "{n} is the champion. Frame it, because the odds of a repeat are not good.",
        "{n} won the title, which proves the playoffs are a lottery and {n} got lucky.",
        "{n} is the champ. The bracket is the bracket; it doesn't have to make sense.",
        '{n} is the champion. The trophy gets a new shelf and the league gets a new problem.',
        '{n} won the title and will be bringing it up at every draft from now on.',
        '{n} is the champ, and the league has nobody to blame but itself.',
        "{n} won it all. Every manager who passed on {n}'s players should take a long look in the mirror.",
        '{n} takes the title, and {o} takes the long way home.',
        '{n} is the champion. Get ready for the victory speech nobody asked for.',
        '{n} won the title. {o} can have the participation trophy.',
        '{n} is the champ. Enjoy it, because the league will spend all offseason trying to tear it down.',
        '{n} won the whole thing, and the rest of the league is now officially on notice.',
        '{n} is the champion, and every trade offer from now on will start with a reminder.',
    ],
    "runner_up": [
        "{n} lost the title game to {o}, the most expensive way to finish second.",
        "{n} made it all the way to the final just to give {o} a better story.",
        "{n} had one game left and lost it. A whole season, wasted in one week.",
        "{n} is the runner-up, which is what the league calls the first team out.",
        "{n} choked in the final, and {o} will make sure nobody forgets it.",
        "{n} lost the title to {o}. Second place gets nothing but a seat for the trophy ceremony.",
        "{n} reached the title game and choked, finishing second in the most painful way possible.",
        "{n} lost the championship. Second place is just the first team out with a longer season.",
        "{n} made the final and folded. All that work for a front-row seat to someone else's party.",
        '{n} lost the final to {o}. One win short, which is the worst place to be short.',
        '{n} finished second. The league will remember the loss, not the run.',
        '{n} lost to {o} with the title on the line. All that winning, and nothing to show for it.',
        '{n} came up one game short, and {o} will not let {n} forget it.',
        '{n} lost the title game. Second place: the best seat to watch someone else celebrate.',
        '{n} had the trophy in sight and handed it to {o}.',
        '{n} lost in the final. Plenty of offseason ahead to think about it.',
        "{n} got to the last game of the year and lost it. That's the whole story.",
        '{n} is the runner-up. The plaque says second; the group chat says choke.',
        '{n} lost the final to {o}, and the excuses started before the last game ended.',
    ],
    "playoff_out": [
        "{n} is out of the playoffs, right on schedule, like every other year.",
        "{n} exits the playoffs. One-and-done is not a strategy, but {n} keeps running it.",
        "{n} is gone from the bracket. The choke came early this year.",
        '{n} is eliminated. The offseason starts early, and so does the mocking.',
        '{n} lost a playoff game and is done. All those regular-season wins, cashed in for nothing.',
        '{n} is out. The bracket chewed {n} up in one week.',
        "{n}'s season is over, and the group chat gets to say goodbye.",
        '{n} is done. One playoff game, one loss, one long offseason.',
        '{n} got bounced. Clean out the locker.',
        '{n} lost with the season on the line. The rest of the league will remember.',
        '{n} is out of the playoffs. The trophy never even saw {n} coming.',
    ],
    "playoff_adv": [
        "{n} advances, mostly because the other half of the matchup fell apart first.",
        "{n} moves on in the playoffs, with a bracket path that looks hand-picked.",
        "{n} survives another round. Survival is not the same as being good.",
    ],
    "consolation": [
        "{n} won a consolation game, a trophy shelf's worth of nothing.",
        "{n} won in the consolation bracket, the fantasy version of the folding table at the back.",
        "{n} won a game nobody watched for a prize nobody wants.",
    ],
    "gotw": [
        "The Game of the Week was billed as the best this league had to offer, which is an indictment of the league.",
        "The Game of the Week: the league's top matchup, and still nobody would pay to watch it.",
        "The Game of the Week lived up to the hype, which was very low.",
    ],
    "watch": [
        "Somebody's bumper is about to tell the truth for a whole year.",
        "The Plate race is the only race some of these managers are winning.",
        "The bottom of the standings is crowded, and every one of them earned it.",
    ],
}

# --------------------------------------------------------------------------- the "but" (winners) and the
# silver lining (losers): in the brutal voice the lining is just more bad news

ROAST_BUT = {
    "gotaway": ["But {n} would have gone {w}-{l} against every team, so this was robbery with a box score.",
                "But a week worth {w}-{l} against every team means {n} stole this one and knows it.",
                "But {n} went {w}-{l} against the league, so the win needs an asterisk the size of the logo."],
    "left": ["But {n} left {left} points on the bench, so even the wins come with lineup crimes.",
             "But {left} points sat unused on {n}'s bench, which is negligence with a W attached.",
             "But {n} benched {left} points and got away with it. Next time it won't."],
    "rank": ["But {n}'s {s} ranked just {rk}, so this was a mediocre score that drew a worse opponent.",
             "But {s} was only {rk} this week; {n} won the matchup and lost the eye test.",
             "But a {s} that ranks {rk} is not a statement, it's a shrug."],
    "record": ["But at {rec}, {n} is still a bad team that got a gift.",
               "But {n} is {rec}, and one win does not change what that record says about the team.",
               "But {rec} is still {rec}. The win is a rest stop, not a turnaround."],
    "odds": ["But {n}'s playoff odds sit at {p1}, so this win mostly changes the tone of the excuses.",
             "But the playoff odds are {p1}. Winning a game and still looking doomed takes talent.",
             "But {p1} playoff odds after a win is a fake comeback story."],
    "close": ["But a {m}-point margin means {n} was one bad stat correction from another loss.",
              "But winning by {m} is barely winning; {n} should be nervous, not proud.",
              "But {m} points is nothing; {n} won by the width of a bad lineup choice."],
    "ahead_one": ["But one team still sits ahead of {n}, and that team actually knows what it's doing.",
                  "But {n} is still chasing one team, and chasing is all {n} has ever done."],
    "ahead_many": ["But {kw} teams still sit ahead of {n}. Big win, no impact, same old team.",
                   "But {n} still looks up at {kw} teams, so the win mostly helps the ego."],
    "more": ["But {kw} team{ks} still scored more than {n} this week. Winning against a weaker team is not dominance.",
             "But {kw} team{ks} outscored {n} this week, so the W came from the schedule, not the roster."],
    "cons": ["But consolation wins count for nothing, which is exactly what {n}'s season added up to.",
             "But it was a consolation game, and nobody remembers who won one of those."],
    "po": ["But the title is still {kw} win{ks} away, and {n} has never met a big game {n} couldn't choke.",
           "But {kw} win{ks} still stand between {n} and the title, and {n}'s playoff history is not encouraging."],
    "one": ["But a win by {m} counts the same as a win by 1, and {n} will brag like it counted double.",
            "But a {m}-point win against this opponent proves almost nothing about {n}.",
            "But a {m}-point win doesn't fix the roster, the record or the reputation."],
}

ROAST_LINING = {
    "allplay": ["The good news: {n}'s {s} beat {w} teams. The bad news: {n} drew the one that didn't care.",
                "{n}'s {s} would have beaten {w} teams, which only proves {n} can't even lose to the right team.",
                "{n} would have beaten {w} teams with {s} and still found a way to lose. Talent."],
    "rank": ["The good news: {n}'s {s} ranked {rk}. The bad news: none of that counts, and neither does {n}.",
             "{n}'s {s} ranked {rk}, a fine score wasted on a manager who still lost.",
             "{s} ranked {rk} and lost anyway; even {n}'s good weeks end badly."],
    "odds": ["The playoff odds are {p1}, which is not hope, it's arithmetic being polite.",
             "{n}'s playoff odds sit at {p1}. The model is being nice; the league is not.",
             "At {p1} playoff odds, {n} is in the race the way a spectator is in a marathon."],
    "record": ["At {rec}, {n} has the record of a team that should be planning for the draft.",
               "{n} is {rec}, a record that tells the whole story and none of it is good.",
               "{rec} is the record, and the record is not lying about {n}."],
    "slate": ["There is no good news. There is only {n}'s roster and next week.",
              "Looking for a bright side for {n}? Keep looking. There isn't one.",
              "No silver lining for {n} this week; {o} took that too.",
              "The good news for {n}: the week is over.",
              "Nothing about {n}'s week deserves a positive spin, so it won't get one.",
              "{n} has no bright side to report, only {o}'s highlight reel.",
              "There is nothing nice to say about {n}'s week, and nobody is trying.",
              "{n}'s silver lining was traded away for nothing, like most of the roster.",
              "The only thing {n} won this week was more time to think about it.",
              "There's no bright side here; {n} benched it.",
              "No good news for {n}. The bad news is the lineup isn't changing either.",
              "{n} gets no consolation this week, only a better view of the bottom of the standings.",
              "{o} got the win; {n} got the lesson, and won't learn it.",
              "The highlight of {n}'s week was the final whistle."],
}

# --------------------------------------------------------------------------- awards, headlines, ledes

AWARD_ROAST = {
    "top_dog": ["{s} against {o}: the week's best, and {o} got flattened by it.",
                "{s} against {o}, the top score of the week. {o} should send flowers to its own lineup."],
    "sacko_week": ["{s} against {o}, the lowest score of the week. The bumper is clearing a spot.",
                   "{s} against {o}; nobody scored less, and nobody tried less either."],
    "blowout": ["Beat {o} {ws}-{ls}. {o} should forfeit next time and save everyone the time.",
                "{ws}-{ls} over {o}, a beating that belongs in the league's crime records."],
    "nail_biter": ["Beat {o} {ws}-{ls}. Both managers should be ashamed it was that close.",
                   "{ws}-{ls} over {o}: a win by {m} in a game neither team deserved."],
    "deserved_better": ["{s} and a {w}-{l}{tt} mark against every team, still a loss to {o}. Some managers just find a way to lose."],
    "got_away": ["Beat {o} with {s} on a week worth {w}-{l}{tt} against every team. A fraudulent W, framed and hung."],
    "self_inflicted": ["Optimal lineup: {opt}. {o} scored {os}. A {by}-point win thrown away by the one person in charge."],
    "benchwarmer": ["{player} ({pos}) scored {pp} on the bench, watching the manager lose the game for him."],
    "upset": ["A {wp} pregame chance ({src}), then beat {o} {ws}-{ls}. {o} choked as the favorite and should hear about it."],
    "highest_in_loss": ["{s} was the {rkb} score of the week and still lost to {o}. Cursed, or just bad at this."],
    "lowest_in_win": ["{s} ranked {rk} of {N} and still beat {o}. {o} lost to that, which is worse than any loss."],
    "double_up": ["{ws} to {ls}, more than double {o}'s score. {o} showed up in body only."],
    "beast": ["{player} ({pos}) scored {pp}, carrying a roster that should be paying him extra."],
    "one_man_show": ["{player} ({pos}) scored {pp}, {share} of the starters' points. The rest of the lineup was furniture."],
    "bench_outscored": ["The bench scored {bench}; the starters scored {st}. Started the wrong team, end to end."],
    "least_efficient": ["{eff} efficiency: {s} scored, {opt} possible. That lineup should be reviewed by the league."],
    "underachiever": ["{s} against a projection of {proj}, {sd}. Even Yahoo wants a refund."],
}

HEAD_ROAST = {
    "plate_first": ["{L} earns {pm}; the bumper was never in doubt", "{L} claims {pm}, the season's only sure thing"],
    "plate_repeat": ["{PC} stays with {L}, who has learned absolutely nothing", "{L} keeps {pm}; the bumper knows the way home"],
    "plate_clinch": ["{L} locks up {pm} after a season of bad decisions", "{L} seals {pm}; nobody tried harder to lose"],
    "title": ["{A} wins the {season} title, and the league's standards hit the floor",
              "{A} takes the {season} title; {B} chokes it away"],
    "clinch": ["{X} clinches; the first-round choke is already scheduled", "{X} is in, and the bracket is worse for it"],
    "clinch2": ["{X} clinch spots in a weak, weak field"],
    "elim": ["{X} is eliminated, and everyone saw it coming", "{X} is out; the draft can't come soon enough"],
    "elim2": ["{X} are eliminated, and everyone saw it coming"],
    "record_high": ["{A} sets a league record with {s}; {B} will never live it down"],
    "record_margin": ["{A} buries {B} by {m}, a league-record beating"],
    "record_low": ["{A}'s {s} is a new league low; the record books are embarrassed"],
    "upset": ["{A} stuns {B} as a {p} underdog; {B} chokes as the favorite", "{B} loses to {A} as a {p} underdog; shameful"],
    "top": ["{A} drops {s} on {B}, who just stood there and took it", "{A} hangs {s} on {B}; {B} never showed up",
            "{A} puts up {s} and leaves {B} for dead", "{A} hits {s}; {B} is still looking for the lineup"],
}

HEAD_SECOND_ROAST = {
    "lowest": ["{T} bottoms out at {s}", "{T} hits rock bottom at {s}"],
    "low": ["{T} flops at {s}", "{T} limps in at {s}"],
    "blowout": ["{W} buries {L} by {m}", "{W} flattens {L} by {m}"],
    "nail": ["{W} steals one from {L} by {m}", "{L} chokes it away to {W} by {m}"],
    "plate": ["{L} earns {pm}", "{L} gets {pm} and deserves it"],
    "plate_repeat": ["{L} keeps {pm}", "{L} hangs on to {pm}, somehow proudly"],
}

LEDE_TOP = ["{A} put up {s} in Week {w}, a week worth {aw}-{al} against every team, and buried {B} under it.",
            "{A} dropped {s} on {B} in Week {w}; that score would have beaten {aw} teams, and {B} says nothing.",
            "Week {w} belonged to {A}: {s} points, {aw}-{al} against every team, and {B} left for dead.",
            "{A} scored {s} in Week {w}, would have gone {aw}-{al} against every team, and {B} drew the short straw and got flattened.",
            "{A} hung {s} on {B} in Week {w}, a week worth {aw}-{al} against every team that made {B} look like a bye."]
LEDE_LOWEST = ["Meanwhile {T} scored {s}, dead last of {N}, and gift-wrapped {o} the easiest W of the season.",
               "At the bottom, {T} put up {s}, last of {N}, so {o} didn't win so much as collect.",
               "{T} scored {s}, worst of {N}, a lineup that belonged on the Plate before the games even started.",
               "And then there was {T}: {s} points, dead last of {N}, and a free win for {o}."]
LEDE_LOW = ["Meanwhile {T} scored {s}, {rk} of {N}, and handed {o} a win with a bow on it.",
            "{T} managed {s}, {rk} of {N}, and gave {o} the week off.",
            "{T} put up {s}, {rk} of {N}, and {o} barely had to show up."]

BIT_CONNECTORS = {
    "W": ["A win doesn't change what everybody knows about {n}: {bit}", "Even in a win, the truth about {n} stands: {bit}",
          "Winning doesn't wash it off {n}: {bit}", "Same {n}, different result: {bit}"],
    "L": ["Another loss, and the same old {n}: {bit}", "Losing again, and the league remembers about {n}: {bit}",
          "The loss fits right in with what everybody knows about {n}: {bit}", "Classic {n}, in a loss as always: {bit}"],
    "T": ["A tie can't fix {n}: {bit}", "Not even a tie hides it about {n}: {bit}"],
}

FAV_GOOD = ["{p} of {n}'s beloved {team} scored {pp}; one good homer pick in a season of bad ones.",
            "{p} of {n}'s precious {team} put up {pp}. Even a fan's blind spot lands once in a while."]
FAV_BAD = ["{p} of {n}'s beloved {team} managed {pp}. Starting a favorite team's player is not a strategy.",
           "{n} started {p} of the {team} out of loyalty and got {pp}. Loyalty is costing games.",
           "{p} ({team}) gave {n} {pp}; homer picks lose games, and {n} keeps making them."]

BLURB_ROAST = {
    "up": ["Up {d} spots on {ppg} a game. The schedule did the climbing.", "Up {d} spots; the soft draw deserves the credit.",
           "Climbed {d} spots on {ppg} a game. Enjoy the view before the drop."],
    "down": ["Down {d} spots; a {l3}% win rate against every team lately says the slide is earned.", "Fell {d} spots. The roster finally caught up with the record.",
             "Down {d}, and {ppg} a game says there's more falling to do."],
    "top": ["No. 1 with a {ap}% win rate against every team, in a league this weak.", "On top at {rec}; the competition helped a lot."],
    "bottom": ["{ppg} a game, dead last, and fully earned.", "Last at {rec}. The roster and the manager are in total agreement.",
               "{ppg} a game ranks last. The bumper is ready."],
    "unlucky": ["{rec} on a {ap}% win rate against every team. Decent team, cursed manager.", "{ap}% win rate against every team and still {rec}. Losing is a talent."],
    "lucky": ["{rec} on a {ap}% win rate against every team. A fraud with a nice record.", "{rec} with a {ap}% win rate against every team; the schedule deserves a cut."],
    "hot": ["{k} straight wins, mostly over teams that had already quit.", "{k} in a row on {ppg} a game; the opponents fell over."],
    "cold": ["{k} straight losses and no sign of a pulse.", "{k} losses in a row. The bumper is warming up."],
    "steady": ["Stuck at No. {rank}, going nowhere, slowly.", "No. {rank} again; consistently unremarkable."],
    "any": ["No. {rank} on a {ap}% win rate against every team. Forgettable.", "{ppg} a game at No. {rank}; a team nobody fears.",
            "No. {rank}, {rec}, and not a threat to anyone.", "Filler: {ppg} a game and a {rec} record.",
            "No. {rank} on {ppg} a game; the league's background noise.", "{ap}% win rate against every team, No. {rank}, zero fear."],
}

# The Game-of-the-Week and matchup write-up openers, by how the game went.
MU_OPEN = {
    "blowout": ["{A} vs. {B} was over by halftime of the first game, and {B} never noticed.",
                "{B} walked into {A} like a lineup walking into a wall.",
                "{A} vs. {B} was not a matchup; it was an eviction.",
                "{A} took {B} apart piece by piece, and {B} handed over the pieces."],
    "close": ["{A} vs. {B} was close only because both managers kept fumbling it.",
              "{A} and {B} spent the week trying to lose to each other, and one of them finally managed it.",
              "{A} vs. {B} came down to the end, which is what happens when nobody is good enough to pull away."],
    "shootout": ["{A} and {B} both showed up, a rare enough event to deserve a write-up.",
                 "{A} vs. {B} was an actual game, which in this league counts as a holiday."],
    "ugly": ["{A} vs. {B} was a race to the bottom, and both teams ran it hard.",
             "{A} vs. {B} should be shown to new managers as a list of things not to do.",
             "{A} vs. {B} was so bad the box score asked to be left out of the recap."],
    "plain": ["{A} vs. {B}: somebody had to lose, and the league was happy to watch it.",
              "{A} and {B} met, and one of them leaves with less dignity than before.",
              "{A} vs. {B}, a matchup only one manager will want to talk about."],
}

# The matchup write-ups' own lines (same placeholders as yff_weekly's MU_* lists).
MU = {
    "TIE": ["{A} ({ta}) and {B} ({tb}) tied at {sa}: two lineups so bad neither could finish the job of losing.",
            "Dead even at {sa}: {A} ({ta}) and {B} ({tb}) split a week neither one deserved to win."],
    "RESULT": ["{A} ({ta}) beat {B} ({tb}) {sa}-{sb}, and {B} made it easy.",
               "{B} ({tb}) lost to {A} ({ta}) by {m}, {sb} to {sa}, and earned every point of the gap.",
               "Final: {A} ({ta}) {sa}, {B} ({tb}) {sb}. {B} should ask for the tape to be destroyed.",
               "{A} ({ta}) took down {B} ({tb}) {sa}-{sb}; {B} never looked like it belonged on the same field.",
               "{B} ({tb}) put up {sb} and lost by {m} to {A} ({ta}), which sounds about right.",
               "{A} ({ta}) {sa}, {B} ({tb}) {sb}: a {m}-point lesson {B} will not learn from.",
               "{A} ({ta}) beat {B} ({tb}) by {m}, {sa} to {sb}, and {B}'s lineup gets the blame."],
    "TOP": ["{pa} ({posa}) scored {ppa} for {A}; {pb} ({posb}) gave {B} {ppb} and got no help from anyone else.",
            "{A} got {ppa} from {pa} ({posa}). {B} got {ppb} from {pb} ({posb}) and rode it straight into a loss.",
            "{pb} ({posb}) put up {ppb} for {B}, wasted on a lineup that couldn't back him up; {pa} ({posa}) had {ppa} for {A}.",
            "{B}'s top scorer, {pb} ({posb}), had {ppb}, and the rest of {B}'s lineup treated it like a bye week. {A} had {pa} ({posa}) with {ppa}."],
    "RANK": ["{B}'s {sb} ranked {rb} of {N} this week; {A}'s {sa} was {ra}, and that was plenty.",
             "{A} finished {ra} of {N} in the weekly scoring and {B} {rb}, which is where {B} belongs.",
             "{B} had the {rb}-best score of {N}. {A} only needed the {ra} to beat it."],
    "BENCH": ["{X} had the win on the bench, {opt} in the optimal lineup, and started the losing team instead.",
              "{X}'s best possible lineup, {opt}, would have won this. {X} didn't set it, because of course not.",
              "{X} lost with {opt} sitting on the roster. The lineup lost the game; the manager set the lineup."],
    "ODDS_UP": ["{X}'s playoff odds went from {p0} to {p1}, which mostly says how bad everyone else is.",
                "{X} climbed from {p0} to {p1} in the playoff odds; don't get comfortable."],
    "ODDS_DOWN": ["{X}'s playoff odds dropped from {p0} to {p1}, and the floor is not in sight.",
                  "{X} went from {p0} to {p1} in the playoff odds; start drafting the excuses.",
                  "The playoff odds tell the story: {X} from {p0} to {p1}, and falling."],
    "CLINCH": ["{X} clinched a playoff spot, mostly because the rest of the field fell over.",
               "{X} is in the playoffs; the first-round exit is already on the calendar."],
    "ELIM": ["The loss eliminates {X}, which the rest of the league saw coming weeks ago.",
             "{X} is officially out of the playoff race. Mock drafts can start now.",
             "{X}'s playoff hopes end here, and nobody is holding a vigil."],
    "STAND": ["{A} moves to {reca}; {B} drops to {recb}, and the record is not lying.",
              "Records now: {A} {reca}, {B} {recb}. {B}'s says more.",
              "{B} falls to {recb}, {A} climbs to {reca}, and the standings are doing what they should."],
}

# The group chat message (Copy for group chat): the wall of shame and the sign-off. Trash-talk voices only.
CHAT = {
    # playoff weeks: the message only covers the teams still in the bracket
    "po_top": [
        "Best score left in the bracket: {n} with {s}. Peaking at the right time, for once.",
        "{n} put up {s}, the top score among the teams still alive. Somebody check the roster for performance enhancers.",
        "Top playoff score: {n}, {s}. Even the rest of the bracket was impressed, quietly.",
        "{n} dropped {s} in the playoffs. Save the screenshot; it may not happen again.",
    ],
    "po_low": [
        "Lowest score in the playoffs: {n} with {s}. A playoff team, allegedly.",
        "{n} brought {s} to a playoff game. Bold strategy.",
        "Worst score in the bracket this week: {n}, {s}. The bracket noticed.",
        "{n} scored {s} with the season on the line. That's the kind of number that ends seasons.",
    ],
    # a team that is out with more points than a team that won its game and plays on
    "po_robbed": [
        "{n} scored {s} and is out. {o} scored {os} and plays on. The bracket does not care about your feelings, {n}.",
        "{o} is still alive with {os}. {n} is done with {s}. Wrong opponent, wrong week, wrong life choices.",
        "{n} had {s} and goes home; {o} had {os} and advances. Go ahead and complain, {n}. Nobody is listening.",
    ],
    "po_bye": [
        "{names} had the week off. It's the only playoff week they were guaranteed not to choke.",
        "{names} sat out on a bye. Undefeated in the playoffs, technically.",
        "{names} got a week off for being good in October. Nobody hands out rings for October.",
        "{names} skipped the round on a bye. Plenty of time to overthink the lineup.",
    ],
    "po_closer": [
        "Fewer teams, same bad decisions. See you next round.",
        "The bracket keeps shrinking and the excuses keep growing. Next week.",
        "Everybody who's out: enjoy the view. Everybody who's in: don't blow it.",
        "Set your lineups like the season depends on it. It does.",
        "One week closer to a champion, and nowhere closer to a good one.",
    ],
    "po_final_closer": [
        "That's the season. The champion talks for a year; everybody else goes back to the drawing board.",
        "Season over. Draft day is the next chance to be less embarrassing.",
        "And that's it for the year. Same league next season, hopefully better rosters.",
        "The trophy has a home. The rest of you have an offseason to think about what you did.",
    ],
    "top": ["Top score: {n} with {s}. Enjoy it; it won't happen again.",
            "{n} led the league with {s}, and will be unbearable about it all week.",
            "High score of the week: {n}, {s}. Even a broken roster hits once."],
    "low": ["Lowest score of the week: {n} with {s}. The bumper is warming up.",
            "Bottom of the barrel: {n}, {s} points. Somebody check that the lineup was even set.",
            "{n} put up {s}, the worst in the league. Frame it."],
    "blowout": ["Biggest beatdown: {o} buried {n} by {m}. Thoughts and prayers.",
                "{n} lost by {m} to {o}. Somebody take the phone away.",
                "Worst loss of the week: {n}, down {m} to {o}. Not even close to close."],
    "bench": ["Lineup crime of the week: {n} benched {bp} ({bpp}) and lost to {o}. The optimal lineup had {opt}.",
              "{n} left {bp} and his {bpp} on the bench and lost anyway. The best lineup scored {opt}. Unforgivable.",
              "Coach of the year voting is closed for {n}: {bp} scored {bpp} on the bench in a loss."],
    "dud": ["Dud of the week: {dp} gave {n} {dpp}. Cut him, bench him, or apologize to him.",
            "{n} started {dp} and got {dpp} back. Thanks for coming.",
            "Wasted start of the week: {dp}, {dpp} for {n}."],
    "fraud": ["Fraud of the week: {n} won on a week worth {w}-{l} against every team. Send the schedule a thank-you card.",
              "{n} went {w}-{l} against the league and still got a W. Fraud alert.",
              "Biggest robbery: {n}, a winner at {w}-{l} against every team."],
    "cursed": ["Unluckiest of the week: {n} would have gone {w}-{l} against every team and still lost. Some managers just find a way.",
               "{n} beat {w} teams and lost to the only one that counted. Classic."],
    "injury": ["Asterisk of the week: {n} beat {o} after {p} {hurt} mid-game.",
               "{n}'s win comes with an injury report: {o}'s {p} {hurt} mid-game."],
    "closer": ["Set your lineups. Or don't; it's working out great for some of you.",
               "Same time next week. Bring better rosters.",
               "Some of you should consider auto-draft next year. It couldn't be worse.",
               "The waiver wire is open. Some of you need it more than others.",
               "That's the week. Most of you should be embarrassed."],
}

# The fact phrasings the brutal voice replaces (everything else is the harsh voice's).
ROAST = {"LEDE_TOP": LEDE_TOP, "LEDE_LOWEST": LEDE_LOWEST, "LEDE_LOW": LEDE_LOW}

# --------------------------------------------------------------------------- merge with the harsh voice

KIT_NAMES = ("JABS", "ROAST_BUT", "ROAST_LINING", "AWARD_ROAST", "HEAD_ROAST", "HEAD_SECOND_ROAST", "CEREMONY_ROAST",
             "BIT_CONNECTORS", "FAV_GOOD", "FAV_BAD", "BELT_CEREMONY")
def _merged(name, base):
    mine = globals().get(name)
    if mine is None:
        return base
    if isinstance(base, list):
        return list(mine)
    out = dict(base)
    for k, v in mine.items():
        # joke pools keep the harsh lines after ours, as a backup (JAB_SPLIT says where ours end)
        out[k] = list(v) + ([x for x in base.get(k, []) if x not in v] if name == "JABS" else [])
    return out


def kit(harsh_kit):
    """The brutal joke kit: the harsh voice's tables with this module's lines on top. JAB_SPLIT: for each joke
    pool, how many of its lines are brutal ones (they're tried first; the harsh ones only if those are used up)."""
    out = {k: _merged(k, getattr(harsh_kit, k)) for k in KIT_NAMES}
    out["JAB_SPLIT"] = {k: len(v) for k, v in JABS.items() if len(v) >= 5}   # shorter: mixed in with the harsh ones
    return out


def blurbs():
    """Power blurbs: ours where we have them, the harsh ones for the rest."""
    return {**H.BLURB_ROAST, **BLURB_ROAST}
