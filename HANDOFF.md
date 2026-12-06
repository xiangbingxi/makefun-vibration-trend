# HANDOFF - vibration trend classification

Competition: u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08 ($20, deadline 2026-12-06 22:00 CST)
Repo: `repo/` (local only; no GitHub repo, no push, no bundle, no official check, no submission by this worker)

## What was built

`main.py` (hand-written from RULES.txt + the 8 public examples; judge.ts / main.ts
under kit/program/scorer/ were never read). Pure Python 3.13 stdlib, single file.

Method (log10 space):
- Floor/active split at the largest log gap (>= 0.15 dex, lower cluster low or gap >= 0.35).
- Isolated-glitch removal (both neighbours agree within 0.2 dex, point off by > 0.4 dex).
- Rules A/B: < 15 active readings or active span < 14 days -> insufficient_data.
- Three fits on cleaned actives: single step (shift >= 0.06 dex), flat-then-linear
  hinge rise (total >= 0.20 dex, must keep rising to the end), up-then-down spike
  (elevation >= 0.20 dex, mid segment >= 4 readings spanning >= 1.5 days,
  recovery within 0.18 dex and 60% of elevation, fit beating step/hinge).
- Rise onset: first rolling-median (window 5) crossing of pre-rise median +
  max(0.07, 12% of total rise). Step/spike onset: midpoint of bracketing actives.
- Confirmation gate: >= 6 pre-onset readings spanning >= 10 days and >= 7
  post-onset readings spanning >= 14 days, else insufficient_data (covers rule C
  tail-only departures and the 6-post / 7-to-14-day ambiguous band).

Iterations: first version got 7/8 - dev-1 rise onset came out 31.89 (hinge MLE is
biased early by the pre-onset operating-level block). Fixed with the crossing
estimator (baseline = median of pre-hinge points, threshold = max(0.07, 12% of
total rise)); spike mid-span relaxed 2.0 -> 1.5 days after review.

## Verification (2026-11-29, local)

Dev examples, one process run per case with MAKEFUN_INPUT_DIR/OUTPUT_DIR set:

| case | expected | got | onset error (days) | time |
| --- | --- | --- | --- | --- |
| dev-1 | sustained_rise @42.0869 | sustained_rise @42.0244 | -0.06 | 55 ms |
| dev-2 | no_change | no_change | - | 48 ms |
| dev-3 | insufficient_data | insufficient_data | - | 48 ms |
| dev-4 | step_stable @74.088 | step_stable @74.088 | 0.00 | 50 ms |
| dev-5 | no_change | no_change | - | 46 ms |
| dev-6 | step_stable @50.9925 | step_stable @50.9925 | 0.00 | 46 ms |
| dev-7 | spike_recovery @38.9931 | spike_recovery @38.7081 | -0.28 | 43 ms |
| dev-8 | no_change | no_change | - | 44 ms |

8/8 pass. Onsets also verified against the strict rule (inside the bracketing
active readings +/- 4 days) for dev-1/4/6/7. Two runs of the full set produce
byte-identical outputs. A synthetic 30000-point case runs in 0.21 s (cap 1.2 s).

Synthetic robustness spot-checks (own generator, not the real one): linear rise,
two-stage rise, 0.08 dex step, 0.3 dex step, ramp step, 7-day spike, drift,
mid-series transient, 3-point and 6-point tail departures, rule A/B - all
correct. Two known weak spots, both information-limited extremes of my own
synthetic generator, not seen in the dev set: a quadratic accelerating rise
(first 10 days rise only 0.036 dex, below noise - onset lands ~17 days late)
and a 3-day spike whose elevated readings are almost all eaten by floor blocks
(only 1 active elevated point left - the real dev-7 spike has 14).

## Repo contents

- main.py - 455 lines, 18577 bytes (v2, see v2 update below)
- README.md - with 3 live badges, bounty link, run method, verification table
- LICENSE - MIT, first line SPDX-License-Identifier: MIT
- .makefun/owner.json - wallet 6t8k8dD19c2zDMiZ1VNsbRDWaSNSedmQQB6A15hy3XFx
- prompt.txt - the user's one-line prompt (Chinese by instruction; the only
  Chinese text in the repo - main.py, README.md, LICENSE, HANDOFF.md are all ASCII)
- HANDOFF.md - this file

## Local commit

Author: BINGXI XIANG <xiangbingxi20021013@gmail.com>
SHA: d3e92fbd542fcf864d0e1d6dc52478dc0f93efb9 (code commit; repo HEAD adds only this SHA line)

## v2 update (2026-12-06)

`main.py` now carries v2 (455 lines, 18577 bytes), hand-rewritten into the
repo from the verified v2 prototype on 2026-12-06 after user approval.
GitHub repo created the same day: xiangbingxi/makefun-vibration-trend
(public, empty at creation; push/bundle/check/submit handled outside this
worker).

What v2 adds over v1 (same skeleton: floor split, deglitch, step/hinge/spike
fits, confirmation gate):
- Model-based onset refinement: grid-searches earlier onsets under linear,
  quadratic and two-segment rise shapes from a baseline refit on
  pre-window points; the two-segment model must win the comparison region
  by 10% to lead, and a rejected leader falls back to the other candidate.
- Plateau guards so an operating-level block before the real rise cannot
  pull the onset early: segment/post slope ratio (0.10 cut), rolling-window
  drop-back check (window scales with segment size), first-quarter
  elevation check, candidate-vs-best-step fit inside the segment
  (reject above ratio 2.00), and thirds-increment shape checks.
- A step whose post segment keeps rising (>= 0.20 dex half-to-half) is
  reclassified as a rise and gets the refined onset.

Acceptance run 2026-12-06 on the shipped repo/main.py (all numbers measured
this run):
- Dev 8: 8/8 pass; onset errors dev-1 -0.06d, dev-7 -0.28d, dev-4/6 0.00d
  (identical to v1 on the dev set).
- Equivalence: repo/main.py classify() output equals the v2 prototype's on
  every tested case (dev 8 + 23 harsh synthetics + 270 sweep cases, 0
  mismatches), so the rewrite is behaviorally faithful.
- Harsh synthetics (noise ~2.5x real): 14/23 pass, same per-case results
  as the 2026-12-04 prototype run (7 cases v1 failed are fixed; known
  remaining misses: two-stage rises, slow 0.2 dex linear read as step,
  block+linear onset +8.15d).
- Real-noise sweep (30/shape): quad 29/30, quad_slow 27/30, linear 29/30,
  decel 30/30, plateau_rise 2/30 (known hard shape), step 30/30, spike
  30/30, spike3 24/30, flat 30/30.
- 30000-point quad: onset 40.227 (truth 40), 0.50 s; linear: 40.599,
  0.50 s. Deterministic; two end-to-end runs over the dev set produce
  byte-identical .out files.

README.md updated the same day: three live make.fun badges (bounty, rank,
reward for xiangbingxi/makefun-vibration-trend), method step 5 now
describes the onset refinement and plateau guards, verification section
carries the numbers above.
