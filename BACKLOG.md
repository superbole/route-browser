# BACKLOG — route-browser
<!-- last-id: 8 -->

Everything worth doing that is NOT in `NEXT.md`'s Queue. Unbounded and unordered —
the ordering that matters lives in the Queue, which is capped at 5 and refilled from here.

Items marked `queued` are on the Queue right now and stay listed here until the work lands.
Where the repo has GitHub Issues, `tools/sync_backlog.py` mirrors this file to them; the
file is the writer and Issues is the copy that survives a lost machine.

## B6. Find roads shaped like a marked stretch on roads never ridden
`Opus` · effort `high` · `HITL/Plan` · added `2026-12-06` · issue `#10` · queued
Brief: [unridden-roads](briefs/unridden-roads.md)
Roads alike (A to B, 2026-12-06) only searches your own rides, because heights come from the
device. The ask was a new dip-sprint venue: a downhill run-in, a flat for the sprint, then a
rise to slow a fixed gear, and the best candidates may be roads never ridden. Needs two new
inputs: a road network (OpenStreetMap, e.g. one Overpass extract of the area, or a Geofabrik
country file read offline) and terrain heights (Copernicus GLO-30 or SRTM, 30 m DEM; vertical
error of a few metres, enough for a 20 m dip over 1.5 km but not for small rolls). Downloading
DEM tiles in bulk sends no ride coordinates anywhere; per-point elevation APIs would. Then
sample each road at 25 m and score it with the page's `alike()` (same profile maths). Open
questions: chaining OSM ways across junctions into long enough runs, and whether OSM
`highway=traffic_signals` nodes can stand in for the Stopped column. Check first on a road
you have ridden: does the DEM profile match the ride's to within ~2 m?

## B8. Roads alike got 3x slower in #12
`Opus` · effort `high` · `HITL/Auto` · added `2026-12-06` · issue `#13` · queued
Brief: [alike-speed](briefs/alike-speed.md)
Measured after #12 merged, on the full history in Node: a 1.5 km search went from ~6 s (#9) to
~20 s at the default sliders and ~130 s with length ±30%. A profile puts most of it in the new
"one row per road" grouping loop at the end of `alike()`, which runs `dist` scans for every hit
against the reference and every listed place; a bounding-box prefilter should remove most of it.
Breaks the aim line "the page stays fast on a full history". Numbers and method in the brief.

## B7. Rides with broken heights pollute Roads alike
`Sonnet` · effort `medium` · `AFK/Auto` · added `2026-12-06` · issue `#11` · closed `2026-12-10`
Brief: [broken-heights](briefs/broken-heights.md)
Measured 2026-12-06 on the full history: about 1 ride in 10 has heights that cannot be right,
mostly 2016-2017 (53 of 141 rides in 2017 have a median under 800 m on roads that read ~1,230 m
on recent rides, drifting ~100 m per 1.5 km). As a reference they make the list random (the
page says to pick a recent ride); as candidates a steady drift can match a steady descent.
Idea: in `encode()` (build_map.py), drop `al` for a ride whose heights disagree with the other
rides of its route (`loops.routes` medoid) by more than some RMS at matching points, or whose
climb per km is implausible. Measure how many good rides a rule would also drop before choosing.
