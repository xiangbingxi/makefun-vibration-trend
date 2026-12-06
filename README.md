# makefun-vibration-trend

[![Python 3.13](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/downloads/release/python-3130/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![make.fun bounty](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![rank](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/xiangbingxi/makefun-vibration-trend/rank.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![reward](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/xiangbingxi/makefun-vibration-trend/reward.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)

Vibration trend classification and onset estimation for the make.fun bounty
[u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08).
Pure Python 3.13 standard library, single file `main.py`.

## What it does

Reads one `.in` file (UTF-8 JSON line `{"timestamps": [...], "values": [...]}`)
from `MAKEFUN_INPUT_DIR` (default `/input`) and writes the matching `.out`
file (UTF-8 JSON line `{"label": ..., "onset_time": ...}`) to
`MAKEFUN_OUTPUT_DIR` (default `/output`).

Labels: `sustained_rise`, `step_stable`, `spike_recovery`, `no_change`,
`insufficient_data`.

Method, in log space:

1. Split off low inactive floor readings at the largest log-value gap.
2. Drop isolated single-point glitches (neighbours agree, point does not).
3. Apply rules A/B (fewer than 15 active readings, or active span under
   14 days) -> `insufficient_data`.
4. Fit three models on the cleaned active series: a single step, a
   flat-then-linear rise (hinge), and an up-then-down spike. Pick the
   winner by fit quality and size thresholds (step shift >= 0.06 dex,
   rise total >= 0.20 dex, spike elevation >= 0.20 dex with recovery
   back toward the pre-spike baseline).
5. Rise onset starts from the first time the rolling median crosses the
   pre-rise level plus max(0.07, 12% of total rise), then a model-based
   refinement grid-searches earlier onsets under three rise shapes
   (linear, quadratic, two-segment) from a refit baseline. A candidate
   is adopted only on a clear region-fit win and after plateau guards
   reject operating-level blocks (segment slope ratio, step-vs-rise fit
   inside the candidate segment, thirds-increment shape), so slow or
   accelerating rises get their true earlier onset without an
   operating plateau pulling the onset too early. Step/spike onset is
   the midpoint of the bracketing active readings.
6. A detected change that fails the confirmation rules (fewer than 6
   readings before onset spanning 10 days, or fewer than 7 at/after
   onset spanning 14 days, including rule-C tail-only departures) ->
   `insufficient_data`.

## Run

```sh
MAKEFUN_INPUT_DIR=/path/to/input MAKEFUN_OUTPUT_DIR=/path/to/output python3 main.py
```

## Local verification

Verified 2026-12-06 against the shipped `main.py`:

All 8 public dev examples pass (labels exact; onset within the
bracketing-readings +/- 4 day tolerance):

| case | label | onset error (days) |
| --- | --- | --- |
| dev-1 | sustained_rise | -0.06 |
| dev-2 | no_change | - |
| dev-3 | insufficient_data | - |
| dev-4 | step_stable | 0.00 |
| dev-5 | no_change | - |
| dev-6 | step_stable | 0.00 |
| dev-7 | spike_recovery | -0.28 |
| dev-8 | no_change | - |

Real-noise-scale synthetic sweep (30 seeded cases per shape, noise
matching the dev set): quadratic accelerating rise 29/30, slow
quadratic 27/30, linear rise 29/30, decelerating rise 30/30, step
30/30, spike 30/30, 3-day spike 24/30, flat 30/30; plateau-then-rise
remains hard at 2/30. A 30000-point quadratic rise (true onset 40)
comes out at 40.227 in 0.50 s (cap 1.2 s).

Outputs are byte-identical across repeated runs (verified by running
the full dev set end to end twice and diffing).
