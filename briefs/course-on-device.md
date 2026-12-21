# W9. Does a saved course open on the Garmin?

**Prior decisions:** the row "A built route is saved as a Garmin course" and the row "A saved course has no heights" in `docs/decisions.md`.

#22 added two save buttons to the Route builder. The TCX was imported into Garmin Connect on 2026-12-21 and is there as a
private course called "Route test" (11.36 km, 100 m of climb). Nobody has opened a course on the device yet.

Checkpoint: Sheldon does the device steps, so ask him for the result.

1. Garmin Connect, Courses, "Route test", Send to Device, sync, open it on the device. Good: it shows the map and the climb.
2. Optional: save a route with For USB (FIT), copy it into `Garmin\NewFiles`, unplug, open it. It should open without heights.

If it opens: say so in `CHANGELOG.md`, delete this watch and this brief, and offer to delete "Route test" from Garmin Connect
(ask first, it cannot be undone).
If it says "Invalid course": the writers are `tcxCourse` and `fitCourse` in `build_map.py`, and `check_course` in its self-test
reads both back. Compare with a course exported from Garmin Connect that does open. If only FIT fails, remove that button and
its README lines.
