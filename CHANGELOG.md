# Changelog

Newest first. What shipped and when; why it is like this is in [docs/decisions.md](docs/decisions.md).

### 2026-12-21 — #22 merged: the route builder stays on roads ridden, edits like a route planner, and saves Garmin courses
- Reported: a route jumped over a railway. Rides close to each other shared a graph node; a node now also splits by 10 m sideways.
- Reported: points added after Back to start went out through the start, and points could not be removed. Back to start is now a
  loop switch; points can be moved, removed, reordered and dragged in from the line, with Undo for every change.
- Aerial photos as a second backdrop (Esri, no key).
- Save as a Garmin course: TCX for Garmin Connect, FIT for USB. Tested: the TCX imported into Garmin Connect with the right line and
  distance; Connect added its own heights and replaced the average times with one steady speed. Not tested: opening it on a
  device (W9), and FIT over USB.
- Found while checking a course: a stretch ridden with the watch paused cost no time, so routes cut straight across it. No longer used.
- Climb and a height profile on the page itself: put off as B9, because Garmin Connect shows both on import.
- On merged `main`: self-test passes, page rebuilt (3109 rides, 25.7 MB), branch deleted.

### 2026-12-21 — #21 merged: start from home, back to start, swap A and B, last 12 months, a faster map, a calmer banner
- A to B and Route builder: Start from home. Route builder: Back to start. A to B: Swap A and B (rides the other way).
- The page opens on the last 12 months (327 of 3,109 rides); All years shows the rest. Route builder and Roads alike use only
  the rides shown, so All years finds shorter ways: a test round trip was 12.7 km against 19.2 km.
- Zoom on the full history 2.4 s to 0.4 to 0.7 s, about 0.1 s on 12 months: rides are drawn without the points within 5 m of the line.
- The red Garmin banner was one 504 at 21:00 with a working key (2026-12-08, 2026-12-20). The token and list calls now retry
  5 times over about 5 min, and red means a refused or missing key or 3 days without Garmin; shorter is a grey note.
  Retries tried against a local stand-in; a refresh by hand then fetched 3 rides.
- On merged `main`: self-test passes (3 new banner assertions), page rebuilt (3109 rides, 25.7 MB), branch deleted, W8 closed.

### 2026-12-21 — #20 merged and booked; #21 opened: start from home, back to start, last 12 months, a faster map
- #20 (Gradient column, help for roads never ridden) merged 2026-12-10; its branch deleted, W7 closed.
- PR #21 (`home-start-faster-map`), from Sheldon planning a ride: Start from home on A to B and Route builder, Back to start
  on Route builder, the page opens on the last 12 months (All years shows the rest), and a zoom takes 0.4 to 0.7 s on
  the full history instead of 2.4 s (about 0.1 s on 12 months). Self-test passes; checked in the page. W8 books it.

### 2026-12-10 — #20 opened: a Gradient column, and help that points to roads never ridden
- Sheldon could not find the unridden-road search (it is on A to B, not New spots), then found its places
  "not nearly as steep" as searched for.
- Measured: not the terrain. On ridden roads, where terrain says 7 to 10% over 1.5 km, rides say a median 8%.
  The ±20% per-half limit is: `1500 6` returned 3.9 to 6.6%, and Differs stops at −20% so it hid that.
- PR #20 (`help-and-gradient`): a Gradient column (each half), the shape's own gradient above the table, a pointer
  in New spots help, the tick named in A to B help. Self-test passes; checked in the page. W7 books it.

### 2026-12-10 — #18 merged and #19 merged: New spots for short reps, and help on the page
- #18 merged: the shortest-stretch slider starts at 1 min (it stopped at 4, hiding 1-4 min climbs), New spots
  headings sort with a From home column, and every ride name links to the activity in Garmin Connect.
- #19 merged: Sheldon found New spots confusing to use. Every tab gets a collapsible "How to use" box with
  numbered steps; New spots and Roads alike headings explain themselves on hover (dotted underline); the km
  filter moved off the shared sliders so it shows on New spots only. README New spots section rewritten as steps.
- Checked in the browser before merge: each help box shows on its own tab only, 8 New spots headings carry
  tooltips, km filter hidden on Routes, no console errors. Page rebuilt (3097 rides, 25.6 MB).

### 2026-12-10 — #15 merged (B8) and #17 merged (B6): both booked
- #15 merged: Roads alike back to #9's speed (default sliders 2.0 s → 1.1 s, ±30% 13.1 s → 7.3 s), same rows.
- #17 merged after it, with `main` merged into its branch first: search roads never ridden, and type a shape.
  Per the PR, a picked ridden stretch with "Only roads never ridden" ticked was not clicked through.
- On merged `main`: self-test passes (17 roads-alike, 3 roads-never-ridden), page rebuilt (3097 rides,
  15,098 unridden pieces, 25.6 MB). Branches and briefs deleted; W5 and W6 closed.

### 2026-12-10 — #17 opened: roads never ridden, and typed shapes (B6)
- Checkpoint 1 passed before building: Copernicus GLO-30 heights vs ride heights, 2 km windows, shape only, median
  1.4 m (84,482 windows); on the most ridden route a ride is 1.3 m off another ride, 1.5 m off the terrain.
  No device year is worse; Sheldon chose not to swap terrain heights into rides (decisions row on the branch).
- PR #17 (`unridden-roads`): `roads.py` (run by hand) writes 10,862 km of unridden road within 30 km of home
  (15,098 pieces, page 24.2 → 25.6 MB); Roads alike gets "Only roads never ridden" (lights and stop signs as
  Stopped, name, speed limit, surface) and a typed shape (`1500 6`), added at Sheldon's ask mid-plan.
- Searching rides and roads together showed no unridden road (rides filled all 25 places), hence roads only.
- Conflicts with #15 in `alike()`: whichever merges second rebases. W6 books #17. Its own entry lands with the merge.
- Data downloaded once into `~/.route-browser` (osm.json 68 MB, dem/ 2 x 37 MB); nothing with coordinates in the repo.

### 2026-12-10 — #16 merged (B7); B6 queued
- #16 merged; page rebuilt from `main` (3097 rides). Checked in the page before the merge: a 2017-10-07 ride shows the
  "no heights" message, a 2017-03-07 evening ride lists sensible places (fit 1.1-1.2 m on 61 m of relief).
- Queue was empty after B7, so B6 (unridden roads) was pulled from the backlog with a brief.

### 2026-12-09 — Rides with broken heights leave Roads alike (B7)
- `encode()` leaves out `al` when a ride's heights go up and down more than 80 m per km (125-m steps): 43 of 2,776 rides
  (2016: 7, 2017: 33, 2018: 1, 2021: 1, 2023: 1), so only 1 ride from 2023 on. Real rides sit under 40 m/km at p95.
- Profile maths and height encoding unchanged. README line "Pick a recent ride" kept: 2017 still has 33 of 141 dropped but
  lower-grade bad heights may remain. Self-test asserts a drifting ride loses heights and a steady climb keeps them.

### 2026-12-09 — #15 opened: Roads alike fast again (B8)
- PR #15 (`alike-speed`): default-slider search 2.0 s → 1.1 s (#9's speed), ±30% 13.1 s → 7.3 s, same rows;
  Sheldon tried a search in the rebuilt page and it is fast. Its own entry lands with the merge; W5 books it.
- The brief's ~20 s / ~130 s were ~10x too high (timed through `eval`); decisions row and MISTAKES entry on the branch.
- Until #15 merges, the nightly rebuild from `main` puts the slower matcher back in the page.

### 2026-12-09 — Roads alike fast again (B8)
- The one-row-per-road grouping skips the distance scan for a point outside a box around the marked stretch or a
  listed place, and works out stops only for a hit it keeps. `fit2` allocates nothing per window.
- Same 1.5 km search on the full history (3,096 rides), `alike()` loaded as a plain module in Node; rows identical
  before and after at every setting, self-test unchanged (13 roads-alike assertions):

  | code | no tolerances | default sliders | + length ±30% | first search (profiles) |
  |---|---|---|---|---|
  | #9 (`b0b1158`) | 1.1 s | n/a | n/a | +0.3 s |
  | #12 (`03045f1`) | 2.9 s | 2.0 s | 13.1 s | +0.8 s |
  | this | 1.6 s | 1.1 s | 7.3 s | +0.7 s |
- The 2026-12-06 numbers (~20 s, ~130 s) were about 10x too high: that script ran the matcher through `eval`,
  which slows every variable lookup. The page does not. Method recorded in docs/decisions.md.

### 2026-12-09 — #14 merged, and the Garmin fetch recovered
- #14 merged (A to B ways, entry below). W3 closed: `main` pulled, self-test passes (11 matcher assertions),
  page rebuilt, branch gone here and on origin.
- W4 closed early: a refresh run by hand at 12:27 fetched 2 new rides and wrote `ok: true`, so the
  2026-12-08 504 was a one-off on Garmin's side.

### 2026-12-09 — A to B: compare two ways between A and B
- Optional C and D points: each A-to-B ride is labelled by which it passed on its A-to-B stretch (C, D, C and D,
  Other; B-to-A rides apart, marked ↩), with a Way column in the ride table and a table per way above it: rides,
  median moving time, slower than the fastest way by, best, median elapsed, km, km/h, W, bpm.
- Self-test: 11 matcher assertions, was 7. Tried in the browser on the full history (a spot opened in A to B,
  C on the road and then off it).

### 2026-12-09 — #14 opened: compare two ways between A and B
- PR #14 (`feat/ab-ways`): optional C and D points in A to B, rides split by which they passed, with a per-way
  table of medians. Self-test and a browser check on the full history pass; its own entry lands with the merge.
  W3 books it once merged.
- The 2026-12-08 nightly fetch failed with a 504 from Garmin's token endpoint; W4 checks it recovered.

### 2026-12-06 — #12 merged: Roads alike tolerances, and it is slower
- #12 merged (slope, length and bend tolerances, Differs column, one row per road; details in the entry below).
  W2 closed: `main` pulled here, self-test passes (13 roads-alike assertions), page rebuilt, branch deleted.
- Timed on the full history (3,095 rides, `alike()` in Node on the page data): a 1.5 km search takes ~20 s at the
  default sliders and ~130 s with length ±30%, against ~6 s for #9's code on the same data. A profile puts most of
  it in the new grouping loop. Queued as B8, ahead of B7. Numbers and method: `briefs/alike-speed.md`.

### 2026-12-06 — #9 merged; tolerances follow-up opened as #12
- #9 merged (entry below). Two later commits on its branch (leave out the marked road; steepness, length and bend
  tolerances) were not in it: moved to `feat/alike-tolerances` off `main` as PR #12, self-test passing (13 roads-alike
  assertions). Not yet tried in a browser on the real history.
- W1 closed: this checkout is back on `main` (self-test passes), `feat/alike-roads` deleted here and on origin.
  B7 now waits on #12 (W2), since both change the roads-alike self-test.

### 2026-12-06 — Roads shaped like this one (#9)
- A to B: pick a ride, then "Find roads shaped like this stretch" lists places on your other rides with the same
  height profile over the same length, either way round, closest first, with distance from home, how many rides it
  was found on and how many stopped there. Click one for it on the map and its profile against yours. Asked for
  to find another dip-sprint venue (downhill run-in, flat sprint, rise to slow a fixed gear).
- The results leave out the marked road itself and list each other road once (a window shifted along it, or ridden
  the other way, joins its row); click a heading to sort.
- Sliders loosen the match: each half steeper or gentler (default ±20%), longer or shorter at the same gradients
  (default off, 10% steps), bends per km within a limit (default ±50%, give or take 20 deg/km). A Differs column says
  how each place departs from yours. Self-test: 13 roads-alike assertions, was 7.
- The page now carries each ride's heights (24.2 MB, was 22.3).
- The self-test prints stderr as well as stdout, so a failure after earlier tests passed is shown, and pipes its
  JavaScript to node as UTF-8 (in the Windows code page a non-ASCII character hung it instead of failing).
- Checked on the real history: a 1.5 km search takes ~2-4 s; the home road's 48 rides group as one place.
  About 1 ride in 10 (mostly 2016-2017) has broken heights (B7).

### 2026-12-03 — CI runs the self-test on every PR
- **B4 closed.** #8: `.github/workflows/selftest.yml` runs `python build_map.py --self-test` on every pull
  request and every push to `main` (ubuntu-latest, Python 3.12, Node 22 for the matcher). Its first run on the
  PR passed. Built by the Wed 22:30 AFK firing, reviewed and merged by Sheldon.

### 2026-11-28 — retry failed downloads, GPX, and a km filter for New spots
- B1 (#4, merged 2026-11-24): a download that failed is retried on every run until it succeeds.
- B2 (#6): `fetch.py` reads `.gpx` downloads after `.fit` and `.tcx`. GPX has no distance, so the page
  fills it from geometry. Only `trkpt` is read.
- B3 (#7): New spots gets an "at least N km" box. Checked in a browser on the real cache before merge.
- All three were built by the private AFK firings and reviewed before merge. Next is a CI workflow (B4),
  since the repo has none.

### 2026-11-24 — New spots for finding a test road
- Stop sliders and the loop / one-way / ride-time filters show on both Routes and New spots (one set,
  moved between tabs). Shortest stretch goes to 60 min, with an optional longest.
- New spots: a Ride column (the route's moving time); the length limits cover climbs too.
- Fixed: the Filters box (types, dates, home) never applied to Routes or New spots, so one-way routes
  showed with "home" ticked. A route now shows when any of its rides passes.
- Fixed: clicking a New spots row dropped the pick at once (the list rebuilt with new rows). It now
  stays picked, draws in orange, and narrows the map to that route's rides.
- A picked spot has "Each ride on this stretch", which opens A to B on its ends (time, W, bpm per
  ride), and a test window: N min at a speed you set, slid along the stretch, giving start and finish
  km and a warning when it does not fit.

### 2026-11-21 — Tabs and a route builder
- The side panel's sections are tabs under the filters: Routes you repeat, Repeat places, New spots,
  A to B and the new Route builder. Leaving a tab puts the map back to all rides.
- Route builder: click points in order; each leg is routed along roads you have ridden (pieces of
  different rides joined) by your average moving time, with up to two alternatives, and a total.
  It turns only where a ride turned, so a bridge is not a junction and there is no U-turn across a
  central barrier onto the other carriageway.
- Fixed: a click right on a ride opened its popup instead of dropping the A-to-B point.
- Fixed: a double-clicked `routes.html` showed OpenStreetMap's "Access blocked" squares instead of a
  map. Tiles now come from Esri's World Street Map.
- Self-test covers the router: three rides joined, the slower alternative, a detour left out, one-way
  roads, a bridge, and a dual carriageway.

### 2026-11-19 — First release
- Fetches outdoor rides and runs from the Garmin Personal API (FIT and TCX downloads) into
  `~/.route-browser/cache`, incrementally, and builds one local page.
- The page: every ride on a map with date, type and home-loop filters; routes you repeat, with no-stop
  stretches (three strictness sliders), climbs, warm-up and time home, a sortable table filtered by
  loop or one way and moving time; places you do repeats; possible new spots; an A-to-B search.
- Ticks, sliders and filters are remembered in the browser. The ride data is gzipped inside the page
  (a full 3,000-ride history is about 22 MB, unpacked in about a second).
- `refresh.ps1` and a nightly 21:00 scheduled task keep it current; the page shows when it was built
  and a red banner when the last fetch failed (an expired or missing key).
- Self-test: route grouping, slow-down shares, repeat places, the stretch finder and the A-to-B matcher
  on made-up tracks.
