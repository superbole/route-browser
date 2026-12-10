# Find roads shaped like a marked stretch on roads never ridden (B6)

Opus · high · HITL/Plan. Plan first; stops for Sheldon at the checkpoints below.

**Prior decisions:** docs/decisions.md rows "Roads alike only searches roads you have ridden"
(2026-12-06), "Roads alike tolerances…" and "Heights go into the page, in whole metres" (2026-12-06).
The first is the one this item revisits; the profile maths in `alike()` is not reopened.

## Why

Sheldon wants a new dip-sprint venue: downhill run-in, flat for the sprint, rise to slow a fixed gear.
The best candidates may be roads never ridden, which Roads alike cannot see.

## Inputs needed

- Road network: OpenStreetMap, one Overpass extract of the area or a Geofabrik country file read offline.
- Terrain heights: Copernicus GLO-30 or SRTM (30 m DEM), downloaded as tiles. Per-point elevation APIs
  would send ride coordinates out; do not use them.

## First step (checkpoint 1)

On one stretch Sheldon has ridden, compare the DEM profile with the ride's. If they do not agree to
within about 2 m, stop and report: the idea does not work. Never print or commit coordinates.

## Then (checkpoint 2: approve the plan)

Sample each road every 25 m and score with `alike()`. Open questions: chaining OSM ways across
junctions into long enough runs; whether OSM `highway=traffic_signals` nodes can stand in for Stopped.

## Done when

A search lists unridden roads shaped like the stretch, `python build_map.py --self-test` passes,
and no new data containing coordinates is committed.
