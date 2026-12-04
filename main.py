#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from the single
.in file in /input and writes {"ranked": [...]} to /output/<id>.out, where
<id> is the input file's stem.  When run with two arguments they are the
input and output paths instead (handy for local testing).

Idea
----
A breakout is an eligible game (under 25,000 total visits) whose visits
reach 100,000 within the 30 days after the snapshot, so it needs roughly
(100,000 - visits) / 30 new visits a day.  For every eligible game I
project its next 30 days from its own history and rank by the projected
total:

* Level: the median of the last five daily counts.  A median shrugs off a
  one-day spike, which is the single most common trap in these snapshots:
  a flat game that jumps to thousands of visits for a day and fades back
  looks explosive on its last day but is worth about its old level.
* Growth: the trimmed mean of the day-over-day log ratios (the top and
  bottom quarters dropped, so one spike day cannot set the rate), blended
  70/30 between the whole window and the last seven days so a game that
  has started to cool off is not still credited with its old pace.
* Staying power: a game's favorites share nudges its growth rate up or
  down (a high share means the growth is likelier to stick).  The rate is
  clamped to [-0.05, 0.30] a day and is assumed to decay by a factor of
  0.96 each future day, because no small game keeps compounding at its
  launch pace for a month.
* Games with fewer than seven days of nonzero history are new launches.
  Their one or two ratios say almost nothing about the next month, so
  they are kept out of the main ranking and only used as lottery tickets
  at the tail of a list on a week that already looks viral.  One
  exception: a hot launch -- three or more days of history, already
  drawing about a thousand visits a day, with a favorites share well
  above neutral, and still drawing at least three quarters of its
  median level on the most recent day (a launch sliding off an early
  peak day after day is a spent spike, not a breakout in progress).
  A new game opening that hot, and being favorited that much, is the
  single strongest breakout signal in a snapshot, so hot launches lead
  the list, most-favorited first, instead of waiting for a viral week.

Week type
---------
The list length adapts to how many breakouts the week seems to hold.
On a week where nothing breaks out, any pick scores 0 and the empty
list scores 1, so the program outputs nothing unless the evidence says
a breakout week is under way: at least four strong growers, or one
grower projecting far past 100,000, or a decent top grower together with
the whole platform's daily visits drifting up.  Otherwise the number of
picks grows with the count of strong growers, capped at ten, and on a
viral week the last slots go to the biggest new launches.

Only the standard library is used.  The program is deterministic: equal
scores break ties by game id, so two runs write identical bytes.
"""

import json
import math
import os
import sys

# --- tuned constants (fitted on the twelve public practice snapshots) ---
ELIGIBLE_MAX = 25000        # a game is eligible below this many visits
TARGET = 100000             # visits a breakout reaches within 30 days
HORIZON = 30                # days projected after the snapshot
SLOPE_MIN = -0.05           # slowest daily log-growth rate credited
SLOPE_MAX = 0.30            # fastest daily log-growth rate credited
DECAY = 0.96                # daily growth rate decays by this factor
RECENT_WEIGHT = 0.3         # weight of the last-7-days slope vs the full window
FAV_REF = 0.06              # favorites share treated as neutral
FAV_WEIGHT = 0.4            # how strongly favorites share moves the rate
QUALITY_MIN = 0.7           # quality multiplier floor
QUALITY_MAX = 1.3           # quality multiplier ceiling
MIN_DAYS = 7                # days of history a game needs to be ranked
STRONG = 1.0                # projected-total ratio that counts as "strong"
VERY_STRONG = 1.5           # projected-total ratio that counts as "very strong"
GATE_COUNT = 4              # strong growers that alone prove a breakout week
GATE_TOP = 2.0              # a top grower this strong alone proves one too
GATE_TOP2 = 1.0             # top grower needed when the platform drifts up
GATE_DRIFT = 1.10           # platform drift (last week / first week) needed
LIST_BASE = 2               # base picks before counting strong growers
LIST_PER_STRONG = 0.8       # extra picks per estimated breakout
LIST_MIN = 3                # fewest picks on a breakout week
VIRAL_COUNT = 6             # very-strong growers that mark a viral week
VIRAL_GROWERS = 8           # growers kept on a viral week (rest are launches)
HOT_DAYS = 3                # days of history a hot launch needs
HOT_LEVEL = 900             # daily visits a hot launch is already drawing
HOT_FAV = 0.08              # favorites share a hot launch needs
HOT_FADE = 0.75             # most recent day must still be this share of
                            # the launch's median level (see rank())


def trimmed_mean(values):
    """Mean of a list with the top and bottom quarters dropped."""
    if not values:
        return 0.0
    ordered = sorted(values)
    cut = len(ordered) // 4
    core = ordered[cut:len(ordered) - cut] if len(ordered) - 2 * cut > 0 else ordered
    return sum(core) / len(core)


def analyse(game):
    """Project one eligible game's visits 30 days out.

    Returns (projected_total / TARGET, nonzero_days, level, fav_share,
    last_day) or None when the game has too little history to say
    anything about it.  The level and favorites share travel with the
    score so the caller can spot a hot launch without recomputing them;
    the last day travels too, so the caller can tell whether a launch
    is still hot or already fading off its peak.
    """
    daily = game["daily_visits"]
    nonzero = [(i, v) for i, v in enumerate(daily) if v > 0]
    if len(nonzero) < 2:
        return None
    ratios = []
    for (i1, v1), (i2, v2) in zip(nonzero, nonzero[1:]):
        if i2 == i1 + 1:
            ratios.append((i2, math.log(v2 / max(1, v1))))
    if not ratios:
        return None
    slope_all = trimmed_mean([r for _, r in ratios])
    recent = [r for i, r in ratios if i >= len(daily) - 7]
    slope_recent = trimmed_mean(recent) if len(recent) >= 2 else slope_all
    slope = RECENT_WEIGHT * slope_recent + (1.0 - RECENT_WEIGHT) * slope_all
    # Spike-proof level: the median of the last five days.  A new launch
    # has only zeros before its release, so its last five calendar days
    # are mostly zeros and would price it at nothing; for it, take the
    # median of its last five days that actually had visits instead.
    if len(nonzero) >= MIN_DAYS:
        tail = daily[-5:]
    else:
        tail = [v for _, v in nonzero[-5:]]
    level = float(sorted(tail)[len(tail) // 2])
    # Staying power scales the growth rate, not the level: a game people
    # favorite keeps growing longer, a game nobody favorites stalls.
    fav_share = game["favorites"] / max(1, game["visits"])
    quality = 1.0 + FAV_WEIGHT * (math.log(max(1e-4, fav_share)) - math.log(FAV_REF))
    quality = max(QUALITY_MIN, min(QUALITY_MAX, quality))
    if slope > 0:
        slope *= quality
    else:
        slope *= 2.0 - quality
    slope = max(SLOPE_MIN, min(SLOPE_MAX, slope))
    total = float(game["visits"])
    today = level
    for day in range(HORIZON):
        today *= math.exp(slope * (DECAY ** day))
        total += today
    return total / TARGET, len(nonzero), level, fav_share, daily[-1]


def platform_drift(games):
    """Whole-platform daily visits, second half of the window over the first."""
    if not games:
        return 1.0
    span = len(games[0]["daily_visits"])
    if span >= 14:
        first = sum(sum(g["daily_visits"][:7]) for g in games)
        second = sum(sum(g["daily_visits"][7:]) for g in games)
    else:
        first = sum(sum(g["daily_visits"][:3]) for g in games)
        second = sum(sum(g["daily_visits"][-3:]) for g in games)
    return second / max(1, first)


def rank(snapshot):
    """Return the ranked list of game ids for one snapshot."""
    games = snapshot["games"]
    eligible = [g for g in games if g["visits"] < ELIGIBLE_MAX]
    scored = []
    for game in eligible:
        result = analyse(game)
        if result is not None:
            score, days, level, fav_share, last_day = result
            scored.append((score, game["id"], days, level, fav_share, last_day))
    growers = sorted(
        (s for s in scored if s[2] >= MIN_DAYS),
        key=lambda item: (-item[0], item[1]),
    )
    launches = sorted(
        (s for s in scored if s[2] < MIN_DAYS),
        key=lambda item: (-item[0], item[1]),
    )
    # A hot launch: a game only a few days old that is already drawing
    # about a thousand visits a day, day after day, with a favorites
    # share well above neutral.  Three days of that is the strongest
    # breakout signal in a snapshot -- a new game opening that hot is
    # the one that goes viral -- so it leads the list instead of being
    # left as a lottery ticket for viral weeks only.  Among hot launches
    # the most-favorited goes first: favorites are the staying-power
    # signal, and a launch people favorite is likelier to keep its pace.
    # One more condition: the launch must still be hot on the most
    # recent day, drawing at least three quarters of its median level.
    # A launch whose daily counts fall day after day off an early peak
    # (in the practice snapshots, two such launches sat at 0.67-0.68 of
    # their level on the last day, while every hot launch that actually
    # broke out was at 0.85 or above) is a spent spike, not a breakout
    # in progress: it peaked, people moved on, and leading the list
    # with it pushes a real grower down a rank.  0.75 sits midway
    # between those two groups, and the practice result is flat for any
    # bar from 0.70 to 0.82, so the cut is not knife-edge tuned.
    hot = sorted(
        (s for s in launches
         if s[2] >= HOT_DAYS and s[3] >= HOT_LEVEL and s[4] >= HOT_FAV
         and s[5] >= HOT_FADE * s[3]),
        key=lambda item: (-item[4], item[1]),
    )
    strong = sum(1 for s, _, _, _, _, _ in growers if s >= STRONG)
    very_strong = sum(1 for s, _, _, _, _, _ in growers if s >= VERY_STRONG)
    top = growers[0][0] if growers else 0.0
    drift = platform_drift(games)
    breakout_week = (
        strong >= GATE_COUNT
        or top >= GATE_TOP
        or (top >= GATE_TOP2 and drift >= GATE_DRIFT)
    )
    if not breakout_week:
        return []
    estimated = very_strong + 0.5 * max(0, strong - very_strong)
    count = int(round(LIST_BASE + LIST_PER_STRONG * estimated))
    count = max(LIST_MIN, min(10, count))
    viral = very_strong >= VIRAL_COUNT
    if viral:
        count = min(count, VIRAL_GROWERS)
    picks = [gid for _, gid, _, _, _, _ in hot]
    picks.extend(gid for _, gid, _, _, _, _ in growers[:count])
    if viral:
        room = 10 - len(picks)
        seen = set(picks)
        picks.extend(gid for _, gid, _, _, _, _ in launches[:room]
                    if gid not in seen)
    return picks[:10]


def find_paths(argv):
    """Work out the input and output paths.

    Two arguments mean input and output paths (local testing).  Otherwise
    the single .in file in /input decides both, as the grader mounts it
    (MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR override the roots, also for
    local testing of the no-argument path).
    """
    if len(argv) >= 3:
        return argv[1], argv[2]
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    names = sorted(name for name in os.listdir(in_dir) if name.endswith(".in"))
    if not names:
        raise SystemExit("no .in file in " + in_dir)
    stem = names[0][:-3]
    return os.path.join(in_dir, names[0]), os.path.join(out_dir, stem + ".out")


def main(argv):
    in_path, out_path = find_paths(argv)
    with open(in_path, "r", encoding="utf-8") as handle:
        snapshot = json.load(handle)
    picks = rank(snapshot)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"ranked": picks}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
