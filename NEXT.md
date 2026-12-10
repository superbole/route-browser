# Next

## Queue

1. **Find roads shaped like a stretch on roads never ridden (B6)** — Opus · high · HITL/Plan
   Brief: [briefs/unridden-roads.md](briefs/unridden-roads.md)
   Needs OpenStreetMap roads and 30 m terrain heights; first check is whether those heights match a ride's.

## Watching

**W5. Book #15 (Roads alike fast again, B8) once merged** — `Sonnet` · effort `medium` · `HITL/Auto` · added `2026-12-09` · check after `#15 merged`
   Pull `main`, run `python build_map.py --self-test` (13 roads-alike assertions), rebuild the page, delete `alike-speed` here and on origin, mark B8 `closed` in BACKLOG.md, delete briefs/alike-speed.md, changelog line.

---
Route browser: your Garmin rides on one local page (repeat routes, repeat places, A to B, route builder).
History: [CHANGELOG.md](CHANGELOG.md) · why: [docs/decisions.md](docs/decisions.md) · briefs: [briefs/](briefs/)
Aim: anyone with a Garmin key can install it from the README, it refreshes itself nightly, and the page stays fast on a full history. Feeding routes to a coach (Forge) is tracked in ai-coach B293, not here.
