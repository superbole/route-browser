# Drop rides with broken heights from Roads alike (B7)

Sonnet · medium · AFK/Auto. Commit on a branch and open a PR; never merge.

**Prior decisions:** docs/decisions.md rows "Roads alike: a stretch's heights every 25 m…" and
"Heights go into the page, in whole metres" (2026-12-06). Do not change the profile maths or the
height encoding; this item only decides which rides carry heights.

## Why

Roads alike (A to B, "Find roads shaped like this stretch", PR #9) compares height profiles. On
the full history about 1 ride in 10 has heights that cannot be right, mostly 2016-2017: 53 of 141
rides in 2017 have a median height under 800 m on roads that read ~1,230 m on recent rides, and
drift ~100 m per 1.5 km where recent rides are near flat. As a reference they make the list
random (the page tells the rider to pick a recent ride); as candidates a steady drift can match a
steady descent.

## What to do

1. In `build_map.py` `encode()`, leave out `al` for a ride whose heights are broken. Candidate
   rules, measured before choosing:
   - disagreement with the other rides of its route: `loops.routes(recs)` gives each route's
     medoid and members; compare mean-removed heights at matching points (nearest point within
     50 m) and drop a ride over some RMS;
   - an implausible total climb per km for the ride's type.
2. Measure on the real cache (`~/.route-browser/cache`, never commit or print coordinates): how
   many rides each rule drops, per year, and how many recent (2023+) rides it would also drop.
   A rule that drops more than a handful of recent rides is too strict.
3. Add one self-test assertion: a made-up ride with drifting heights gets no `al`, a good one keeps it.
4. Update the README sentence "Pick a recent ride as the reference" only if the rule makes it
   unnecessary, add a decisions row naming the rule chosen and the one rejected, and a
   CHANGELOG entry with the measured numbers.

## Done when

`python build_map.py --self-test` passes, the PR says how many rides lost heights and why, and
a Roads alike search from a 2017 ride either shows the "no heights" message or a sensible list.
