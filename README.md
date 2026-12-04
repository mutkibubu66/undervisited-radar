# Undervisited Radar

A forecaster for Roblox's next breakout: from a single snapshot of games,
it names the undervisited ones — under 25,000 total visits — most likely
to pass 100,000 visits within the 30 days after the snapshot.

## The idea

A breakout needs roughly (100,000 − visits) / 30 new visits a day, so for
each eligible game the program projects its next 30 days from its own
record and ranks by the projected total. The projection has three parts:

- **Level.** The median of the last five daily counts. Medians ignore a
  one-day spike, the most common trap in these snapshots: a flat game that
  jumps to thousands of visits for a day and fades back looks explosive on
  its final day but is really worth its old level. For a game only a few
  days old, the days before its release are all zeros, so the median is
  taken over its last five days that actually had visits.
- **Growth.** The trimmed mean of the day-over-day log ratios, with the top
  and bottom quarters dropped so one spike day cannot set the rate. The
  whole-window rate is blended 70/30 with the last seven days' rate, so a
  game that has started cooling off is not still credited with its old
  pace.
- **Staying power.** A game's favorites share shifts its growth rate: a
  high share means the growth is likelier to stick. The rate is clamped to
  between −0.05 and +0.30 a day and is assumed to decay by a factor of
  0.96 each future day, because no small game keeps compounding at launch
  pace for a month.

### New launches and hot launches

A game with fewer than seven days of nonzero history is a new launch. Its
one or two growth ratios say almost nothing about the next month, so it
stays out of the main ranking and is only used as a lottery ticket at the
tail of a list on a week that already looks viral — with one exception.

A **hot launch** is a game three or more days old that is already drawing
about a thousand visits a day, day after day, with a favorites share of 8%
or more. A new game opening that hot, and being favorited that much, is
the strongest breakout signal in a snapshot, so hot launches lead the
list, most-favorited first.

But a hot launch must still be hot on the most recent day: it has to be
drawing at least three quarters of its median level on that last day. A
launch whose daily counts fall day after day off an early peak has already
spent its spike — people tried it and moved on — and leading the list with
it pushes a real grower down a rank. In the practice snapshots the two
fading launches that failed sat at 0.67–0.68 of their level on the last
day, while every hot launch that actually broke out was at 0.85 or above,
so 0.75 sits midway between the two groups; the practice result is flat
for any bar from 0.70 to 0.82, so the cut is not tuned to a knife edge.
Lowering the favorites bar instead was tested and rejected: at 0.04–0.05
the practice score collapses, so the 8% bar is doing real work.

### How many to pick

The list length adapts to how many breakouts the week seems to hold. On a
week where nothing breaks out, any pick scores 0 and the empty list scores
1, so the program outputs nothing unless the evidence says a breakout week
is under way: at least four strong growers, or one grower projecting far
past 100,000, or a decent top grower together with the whole platform's
daily visits drifting up. Otherwise the number of picks grows with the
count of strong growers, capped at ten. On a viral week — six or more very
strong growers — the last slots go to the biggest new launches, since a
viral week holds more breakouts (11–18) than the ten picks can cover.

## Running it

```sh
python3 main.py <input.in> <output.out>
```

With no arguments it reads the single `.in` file in `/input` (or
`$MAKEFUN_INPUT_DIR`) and writes `<id>.out` to `/output` (or
`$MAKEFUN_OUTPUT_DIR`), as the grader mounts it. The output is one line
of JSON: `{"ranked": [...]}` with at most ten game ids. Only the Python
3.13 standard library is used. Output is deterministic — equal scores
break ties by game id, so two runs write identical bytes — and each case
runs in about 0.05 seconds, far inside the 2-second cap.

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
| p06  | 0.7900 | pass |
| p07  | 0.7760 | pass |
| p08  | 0.8512 | pass |
| p09  | 0.8512 | pass |
| p10  | 1.0000 | pass |
| p11  | 1.0000 | pass |
| p12  | 1.0000 | pass |

The tightest case is p05 (0.4415): two of its four breakouts are launches
too young or too quiet for any history-based rule to catch. The change in
this revision — the still-hot check on hot launches — lifts p06 from
0.7202 to 0.7900 by dropping a fading launch that had been leading the
list ahead of a real grower, and leaves every other case unchanged.
