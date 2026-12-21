# BACKLOG — route-browser
<!-- last-id: 9 -->

Everything worth doing that is NOT in `NEXT.md`'s Queue. Unbounded and unordered —
the ordering that matters lives in the Queue, which is capped at 5 and refilled from here.

Items marked `queued` are on the Queue right now and stay listed here until the work lands.
Where the repo has GitHub Issues, `tools/sync_backlog.py` mirrors this file to them; the
file is the writer and Issues is the copy that survives a lost machine.

## B9. Climb and a height profile in the Route builder
`Opus` · effort `high` · `HITL/Auto` · added `2026-12-21` · issue `#23`
Show the climb of each way, and a profile of the whole route, while planning. Not needed for the
saved course: Garmin Connect adds heights itself on import and shows both there (tested
2026-12-21). Do this only if comparing ways by climb before saving is missed. The rides' own
heights will not do: absolute heights step where pieces join (median 10 m, 1 in 10 over 95 m), and
adding up each ride's own rises and falls left an 11 km loop 28 m off at its own start. So it needs
terrain: `roads.py` has the reader (`load_dem`, `heights`) and the two tiles around home. Cost: Pillow
and a terrain read in the nightly build, which was turned down for ride heights on 2026-12-10
(`docs/decisions.md`), and more tiles for rides away from home.
