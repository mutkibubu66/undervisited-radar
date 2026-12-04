#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games most likely to break out.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) and writes
{"ranked": [game ids]} with at most 10 eligible games (total visits < 25,000),
likeliest breakout first. A breakout is an eligible game whose visits reach
100,000 within the 30 days after the snapshot.

How it works (all stdlib, no network, deterministic):
  * Spike traps are removed: a game whose daily visits jump >2.5x in one day,
    or whose single biggest day in the last 7 is >35% of that week's visits,
    is a one-day spike that fades, never a breakout (0 of 250+ such games in
    the practice data broke out).
  * Steady growers are projected forward: the log-slope of daily visits over
    the days since release maps (via medians measured on the 12 public
    practice snapshots) to how much the next 30 days' average daily visits
    exceed the current level; favorites/visits and session length scale the
    projection up or down (both roughly double the odds at the top end).
  * Brand-new games (4 or fewer days of history) have no slope to read, so
    they get a small prior from their current level and quality instead.
  * The week type shows in the platform-wide drift (median last-week /
    first-week daily visits of the established games) and in the strongest
    clean growth slope: viral weeks drift up with fast growers, quiet weeks
    drift down, and no-breakout weeks are slowest and weakest on both. When
    both signals say "no-breakout week", the answer is the empty list (an
    empty list scores 1 there and any pick scores 0). Otherwise the list
    length adapts to the week: short in quiet weeks (extra picks dilute the
    score when only 2-3 games break out), up to 10 in viral weeks (where the
    denominator is capped by the 11+ breakouts anyway).

Input/output: the grader mounts the case at /input/<id>.in and expects the
answer at /output/<id>.out. Paths may also be given as argv[1]/argv[2] or
via INPUT_FILE/OUTPUT_FILE, for local runs.
"""

import json
import math
import os
import statistics
import sys

ELIGIBLE_VISITS = 25000
BREAKOUT_VISITS = 100000
DAYS_AHEAD = 30

# A spike in one day, or one day dominating the last week, means a fading
# one-day event: never a breakout in the practice data.
SPIKE_SHARE = 0.35
JUMP_MAX = 2.5

# Slope of log daily visits -> median (next-30-day avg daily / current level),
# measured on the 12 public practice snapshots (clean games only).
MULT_KNOTS = ((-0.20, 0.55), (-0.05, 0.72), (0.0, 0.90), (0.025, 1.06),
              (0.07, 1.53), (0.11, 2.31), (0.15, 3.02), (0.19, 7.05),
              (0.23, 7.46), (0.28, 12.0))

# Quality (favorites share, session length) scales the projection.
# Recalibrated on the 12 practice snapshots: favorites share is the
# stronger staying-power signal (a 0.55-0.8 exponent all lift the
# 0.6-bar pass count from 11 to 12; 0.6 is the middle of that plateau),
# while the floor is lowered so weak games fall further instead of
# riding it into the list: at 0.30 the floor stops propping up weak
# games in viral weeks (p07's 10th slot flips from a floor-riding
# weak game to a genuine hit), and lowering it further changes
# nothing on the practice set, so 0.30 is where the gain saturates.
Q_FAV = 0.6
Q_SESS = 0.4
Q_LO = 0.30
Q_HI = 2.0

# Steepness of the projected-total -> breakout-probability logistic.
LOGI_K = 3.0

# New games (<=4 days of history): prior breakout chance by current level,
# scaled by quality. Launches are a gamble, so these stay below growers.
NEW_BASE = {"lo": 0.02, "mid": 0.07, "hi": 0.15}
NEW_SCALE = 0.7
NEW_CAP = 0.30
NEW_DAYS = 4

# List length / minimum probability per week band.
LEN_VIRAL, PMIN_VIRAL = 10, 0.08
LEN_NORMAL, PMIN_NORMAL = 6, 0.12
LEN_QUIET, PMIN_QUIET = 3, 0.35

# No-breakout gate: empty the list only when BOTH signals agree the week is
# dead (practice: dead weeks drift 0.84-0.87, best slope 0.07-0.08; quiet
# weeks drift 0.92+, best slope 0.11+).
EMPTY_DRIFT = 0.90
EMPTY_SMAX = 0.10

# Week bands from platform drift / strongest clean growth slope.
VIRAL_DRIFT, VIRAL_SMAX = 1.12, 0.20
NORMAL_DRIFT, NORMAL_SMAX = 0.985, 0.14


def interp(x, knots):
    if x <= knots[0][0]:
        return knots[0][1]
    if x >= knots[-1][0]:
        return knots[-1][1]
    for (x0, y0), (x1, y1) in zip(knots, knots[1:]):
        if x0 <= x <= x1:
            return y0 + (x - x0) / (x1 - x0) * (y1 - y0)
    return knots[-1][1]


def features(game):
    daily = game.get("daily_visits") or []
    n = len(daily)
    dsr = game.get("days_since_release")
    if not isinstance(dsr, (int, float)) or dsr < 1:
        dsr = n
    start = max(0, n - int(dsr))
    act = daily[start:] if start < n else daily
    m = len(act)
    if m == 0:
        act = daily
        m = len(act)
    k = min(3, m)
    level = sum(act[-k:]) / k if k else 0.0
    slope = 0.0
    if m >= 4:
        xs = list(range(m))
        ys = [math.log(v + 1) for v in act]
        mx = sum(xs) / m
        my = sum(ys) / m
        den = sum((x - mx) ** 2 for x in xs)
        if den:
            slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    spike = None
    if m >= 7:
        week = act[-7:]
        spike = max(week) / (sum(week) + 1)
    jump = 1.0
    for i in range(1, m):
        if act[i - 1] == 0:
            # No baseline to jump from: a zero day (launch day, or a day
            # with no visits) followed by visits is a start, not a spike.
            # Dividing by max(1, 0) would read any first visit as a huge
            # jump and wrongly filter a legitimate launch out entirely.
            continue
        r = act[i] / act[i - 1]
        if r > jump:
            jump = r
    visits = game.get("visits") or 0
    fav = (game.get("favorites") or 0) / max(1, visits)
    sess = game.get("avg_session_min") or 0
    return {"m": m, "level": level, "slope": slope, "spike": spike,
            "jump": jump, "fav": fav, "sess": sess, "visits": visits}


def quality(f):
    q = ((f["fav"] / 0.05) ** Q_FAV) * ((f["sess"] / 13.0) ** Q_SESS)
    return max(Q_LO, min(Q_HI, q))


def platform_drift(games):
    pool = [g for g in games if (g.get("visits") or 0) >= ELIGIBLE_VISITS]
    if len(pool) < 20:
        pool = games
    ratios = []
    for g in pool:
        d = g.get("daily_visits") or []
        if len(d) < 7:
            continue
        first = sum(d[:7]) / 7.0
        last = sum(d[-7:]) / 7.0
        if first > 0:
            ratios.append(last / first)
    return statistics.median(ratios) if ratios else 1.0


def rank(snapshot):
    games = snapshot.get("games") or []
    drift = platform_drift(games)
    scored = []
    flat = []
    smax = -1.0
    for game in games:
        gid = game.get("id")
        if not isinstance(gid, str):
            continue
        if (game.get("visits") or 0) >= ELIGIBLE_VISITS:
            continue
        f = features(game)
        if f["jump"] > JUMP_MAX:
            continue
        if f["spike"] is not None and f["spike"] > SPIKE_SHARE:
            continue
        q = quality(f)
        if f["m"] > NEW_DAYS:
            if f["slope"] < 0:
                # Fading game: quality must not rescue a declining trend.
                # A high favorites share / long sessions on a game whose
                # daily visits are already falling inflated its projection
                # (p06's g9671: slope -0.037, pr 0.43 on quality alone,
                # and the near-misses in the quiet weeks p01/p02 sit at
                # 0.28-0.29 on the same pattern); cap the boost at neutral
                # so only genuine growth carries a game into the list.
                q = min(q, 1.0)
            if f["slope"] > smax:
                smax = f["slope"]
            mult = interp(f["slope"], MULT_KNOTS)
            proj = f["visits"] + DAYS_AHEAD * f["level"] * mult * q
            pr = 1.0 / (1.0 + math.exp(
                -LOGI_K * math.log(max(1.0, proj) / BREAKOUT_VISITS)))
            scored.append((pr, proj, gid))
            if -0.02 <= f["slope"] <= 0.05:
                flat.append((q * math.log(f["level"] + 1.0), gid))
        else:
            band = "hi" if f["level"] > 800 else ("mid" if f["level"] > 300
                                                 else "lo")
            qn = max(0.6, min(1.8, ((f["fav"] / 0.05) ** 0.5)
                               * ((f["sess"] / 13.0) ** 0.5)))
            pr = min(NEW_CAP, NEW_BASE[band] * NEW_SCALE * qn)
            scored.append((pr, f["level"], gid))
    scored.sort(key=lambda t: (-t[0], -t[1]))

    if drift >= VIRAL_DRIFT or smax >= VIRAL_SMAX:
        band, maxlen, pmin = "viral", LEN_VIRAL, PMIN_VIRAL
    elif drift >= NORMAL_DRIFT or smax >= NORMAL_SMAX:
        band, maxlen, pmin = "normal", LEN_NORMAL, PMIN_NORMAL
    else:
        band, maxlen, pmin = "quiet", LEN_QUIET, PMIN_QUIET

    if drift < EMPTY_DRIFT and smax < EMPTY_SMAX:
        return []
    picks = []
    for pr, _proj, gid in scored:
        if len(picks) >= maxlen:
            break
        if pr < pmin:
            break
        picks.append(gid)
    if band == "viral":
        # In viral weeks the denominator is capped by the 11+ breakouts, so
        # fill any spare slots with the highest-quality flat games: a few
        # flat games do start rising after the snapshot, and a hit costs
        # nothing here.
        flat.sort(reverse=True)
        used = set(picks)
        for _score, gid in flat:
            if len(picks) >= 10:
                break
            if gid not in used:
                picks.append(gid)
                used.add(gid)
    return picks


def find_paths():
    """Return (input_path, output_path) from argv, env, or /input scan."""
    if len(sys.argv) >= 3:
        return sys.argv[1], sys.argv[2]
    env_in = os.environ.get("INPUT_FILE")
    env_out = os.environ.get("OUTPUT_FILE")
    if env_in and env_out:
        return env_in, env_out
    try:
        names = sorted(n for n in os.listdir("/input")
                       if n.endswith(".in"))
    except OSError:
        names = []
    if names:
        stem = names[0][:-3]
        return os.path.join("/input", names[0]), \
            os.path.join("/output", stem + ".out")
    if len(sys.argv) >= 2:
        return sys.argv[1], None
    return None, None


def main():
    in_path, out_path = find_paths()
    if in_path is None:
        data = sys.stdin.read()
    else:
        with open(in_path, "r", encoding="utf-8") as fh:
            data = fh.read()
    try:
        snapshot = json.loads(data)
    except ValueError:
        snapshot = {}
    ranked = rank(snapshot if isinstance(snapshot, dict) else {})
    text = json.dumps({"ranked": ranked})
    if out_path:
        parent = os.path.dirname(out_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    else:
        sys.stdout.write(text + "\n")


if __name__ == "__main__":
    main()
