# Undervisited Radar

Entry for the make.fun competition
**"Undervisited Radar: Rank the Next Roblox Breakout"**
(`u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4`).

`main.py` reads one snapshot of Roblox game records and writes a ranked
shortlist (at most 10) of the eligible games — total visits under 25,000 —
most likely to reach 100,000 visits within the 30 days after the snapshot,
likeliest first. It also decides when the week looks like a no-breakout week
and answers with an empty list instead.

## Run

```sh
python3 main.py /input/<id>.in /output/<id>.out
```

The grader mounts the case at `/input/<id>.in` and reads `/output/<id>.out`;
paths may also come from `INPUT_FILE`/`OUTPUT_FILE`, or the program scans
`/input` for the case file. Python 3.13, standard library only, no network,
deterministic (two runs write byte-identical output), ~50 ms per snapshot.

## How it ranks

- **Spike traps are removed.** A game whose daily visits jump more than 2.5x
  in a single day, or whose biggest day is over 35% of its last week's
  visits, is a one-day spike that fades — in the 12 public practice
  snapshots, none of the 250+ such games broke out.
- **Steady growers are projected forward.** The log-slope of daily visits
  since release maps (via medians measured on the practice snapshots) to how
  much the next 30 days' average daily visits exceed the current level.
  Favorites/visits and average session length scale the projection: both
  roughly double the odds at the top end.
- **Brand-new games** (4 or fewer days of history) have no slope to read, so
  they get a small prior from their current level and quality instead.
- **Week type sets the list length.** Platform-wide drift (median
  last-week / first-week daily visits of the established games) and the
  strongest clean growth slope tell viral weeks (drift up, fast growers)
  from quiet weeks (drift down) and no-breakout weeks (slowest and weakest
  on both). In a no-breakout week the answer is the empty list — an empty
  list scores 1 there and any pick scores 0. Otherwise the list is short in
  quiet weeks, where extra picks dilute the score when only 2–3 games break
  out, and up to 10 in viral weeks, where the denominator is capped by the
  11+ breakouts anyway.

## Practice results (house checker, bar 0.4)

| example | score | | example | score |
|---------|-------|-|---------|-------|
| ex1     | 1.00  | | p07     | 0.64  |
| p01     | 0.61  | | p08     | 0.86  |
| p02     | 0.61  | | p09     | 0.76  |
| p03     | 0.77  | | p10     | 1.00  |
| p04     | 0.55  | | p11     | 1.00  |
| p05     | 0.70  | | p12     | 1.00  |
| p06     | 0.51  | |         |       |

12/12 practice weeks pass at bar 0.4 (8/12 also pass at 0.6); ex1 passes
with exactly `["g114"]`.
