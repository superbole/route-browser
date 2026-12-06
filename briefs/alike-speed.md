# Make Roads alike fast again (B8)

Opus · high · HITL/Auto. Branch off `main`, open a PR; never merge. **Stops once:** after the
fix, report the before/after timings below and wait for Sheldon to try one search in the page
before the PR is called done.

**Prior decisions:** docs/decisions.md rows "Roads alike: a stretch's heights every 25 m…",
"Roads alike tolerances…" and "Roads alike checks bendiness…" (2026-12-06). Keep the profile
maths, the tolerances and the bend check; this item is speed only. The aim line ("the page stays
fast on a full history") is why it outranks B7.

## Why

Measured 2026-12-06 after #12 merged, on the real history (3,095 rides), timing `alike()` from
`MATCHER_JS` in Node over the gzipped page data (same V8 as the browser), a 1.5 km stretch at
5-6.5 km of a recent ride:

| code | no tolerances | default sliders (±20%, ±20%, bends ±50%) | + length ±30% |
|---|---|---|---|
| #9 (`b0b1158`) | ~6 s | n/a | n/a |
| #12 (`03045f1`) | ~27 s | ~19-21 s | ~130-138 s |

The first search on a page is a few seconds slower again (it builds every ride's profile once).

A CPU profile of one default search (35 s under the profiler): `dist` 7.4 s self plus 12.7 s in
anonymous callbacks (the `p => dist(...) < near` inside `on()`), `alike` 6.3 s, `cl` (in
`fit2`) 3.6 s, `profile` 3.0 s, `hd` 1.2 s. **The cost is mostly the grouping loop** at the end
of `alike()` (`for (const h of hits)`, about build_map.py:305): for EVERY hit (3 per ride per way
per length step, ~18,500 at defaults, ~130,000 at ±30%) it runs `on(refPts, …)` twice and
`out.find(g => on(g.pts, …))` over up to 25 places, each a scan of every track point, and calls
`segStats` before knowing whether the hit is kept. That loop came with "one row per road" in
#12, which is why #9 did not pay it. The tolerance maths itself (two dot products and `fit2`
per window) is the smaller part.

## What to do

1. Grouping loop: give `refPts` and each place's `pts` a bounding box padded by `near`
   (convert metres to degrees with the cos(lat) factor) and skip `dist` for points outside it;
   most hits are nowhere near the reference or any listed place. Call `segStats` only for a
   hit that is kept (new row, or a new ride on an existing row).
2. Re-measure. If defaults are still well above #9's ~6 s, look next at `fit2`: when `ts` and
   `te` are both 0 skip it (factors are 1), and avoid the per-call closure and arrays.
3. Length steps (each a full pass) are the other multiplier; the `ponytail:` comment in
   `alike()` names an FFT as the upgrade. Only if 1-2 leave ±30% unusable, and say so in the PR
   rather than building it unasked.
4. Self-test must still pass unchanged (`python build_map.py --self-test`, 13 roads-alike
   assertions): this is speed only, the results must not change. Compare the top 25 rows
   before and after on one real search to prove it.
5. CHANGELOG entry with the before/after table. No decisions row unless a real trade-off was made.

## How to measure

A scratch Node script (outside the repo): write `build_map.MATCHER_JS` to `m.js`, `eval` it
with `;globalThis.A={alike,decode}` appended, read `~/.route-browser/routes.html`, take
`DATA = "…"`, base64-decode and gunzip it, `map(decode)`, then time
`alike(V, ref, i, j, 25, tol)` with `tol` `{}`, `{s:.2,e:.2,b:.5}` and `{s:.2,e:.2,b:.5,l:.3}`.
Rebuild the page first with `python build_map.py` (~50 s). Never print coordinates.

## Done when

Default sliders are back near #9's time on the full history, the ±30% time is reported
whatever it is, the self-test passes, and the top-25 list is unchanged on a real search.
