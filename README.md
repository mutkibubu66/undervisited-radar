# Undervisited Radar

Rank the next Roblox breakout: given one snapshot of Roblox games, pick the
undervisited ones (under 25,000 total visits) most likely to reach 100,000
visits within the next 30 days.

## How it works

For every eligible game the program projects its visits 30 days out from its
own history and ranks by the projected total:

- **Level** — the median of the last five daily visit counts. A median shrugs
  off a one-day spike, which is the single most common trap in these
  snapshots: a flat game that jumps to thousands of visits for a day and
  fades back looks explosive on its last day but is worth about its old
  level. A game only a few days old has mostly zeros before its release,
  so for it the median is taken over its last five days that actually had
  visits.
- **Growth** — the trimmed mean of the day-over-day log ratios (the top and
  bottom quarters dropped, so one spike day cannot set the rate), blended
  70/30 between the whole window and the last seven days, so a game that
  has started to cool off is not still credited with its old pace.
- **Staying power** — a game's favorites share nudges its growth rate up or
  down. A high share means the growth is likelier to stick. The rate is
  clamped to [-0.05, 0.30] a day and assumed to decay by a factor of 0.96
  each future day, because no small game keeps compounding at its launch
  pace for a month.

### Hot launches

Games with fewer than seven days of nonzero history are new launches. Their
one or two growth ratios say almost nothing about the next month, so they
stay out of the main ranking and are only used as lottery tickets at the
tail of a list on a week that already looks viral — with one exception.
A **hot launch** is a game three or more days old that is already drawing
about a thousand visits a day, day after day, with a favorites share well
above neutral (8% or more). A new game opening that hot, and being
favorited that much, is the strongest breakout signal in a snapshot, so
hot launches lead the list, most-favorited first. Three days is the
minimum because two days cannot show a pattern; the level and favorites
bars keep one-day wonders and low-loyalty spikes out.

### Week type

The list length adapts to how many breakouts the week seems to hold. On a
week where nothing breaks out, any pick scores 0 and the empty list scores
1, so the program outputs nothing unless the evidence says a breakout week
is under way: at least four strong growers, or one grower projecting far
past 100,000, or a decent top grower together with the whole platform's
daily visits drifting up. Otherwise the number of picks grows with the
count of strong growers, capped at ten, and on a viral week (six or more
very strong growers) the last slots go to the biggest new launches.

## How to run

```sh
python3 main.py <input.in> <output.out>
```

With no arguments it reads the single `.in` file in `/input` (or
`$MAKEFUN_INPUT_DIR`) and writes `<id>.out` to `/output` (or
`$MAKEFUN_OUTPUT_DIR`), as the grader mounts it. The output is one line of
JSON: `{"ranked": [...]}` with at most ten game ids. Only the Python 3.13
standard library is used. Output is deterministic — equal scores break
ties by game id, so two runs write identical bytes — and each case runs in
about 0.04 seconds, far inside the 2-second cap.

## Local verification

All 13 practice cases pass the house checker (bar 0.4, ex1 bar 1.0):

| case | score | result |
| ---- | ----- | ------ |
| ex1  | 1.0000 | pass |
| p01  | 0.5585 | pass |
| p02  | 0.4693 | pass |
| p03  | 0.6367 | pass |
| p04  | 0.5087 | pass |
| p05  | 0.4415 | pass |
| p06  | 0.7202 | pass |
| p07  | 0.7760 | pass |
| p08  | 0.8512 | pass |
| p09  | 0.8512 | pass |
| p10  | 1.0000 | pass |
| p11  | 1.0000 | pass |
| p12  | 1.0000 | pass |

The tightest case is p02 (0.4693): it has two breakouts and the program
finds one of them first. p01 was the hard one — its second breakout is a
three-day-old launch the projection alone ranked far too low, which is
what the hot-launch rule above was added for.
