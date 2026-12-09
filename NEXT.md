# Next

## Queue

1. **Drop rides with broken heights from Roads alike (B7)** — Sonnet · medium · AFK/Auto
   Brief: [briefs/broken-heights.md](briefs/broken-heights.md)
   About 1 ride in 10 has heights that make the new profile search unreliable; pick a rule and measure it.

## Watching

**W5. Book #15 (Roads alike fast again, B8) once merged** — `Sonnet` · effort `medium` · `HITL/Auto` · added `2026-12-09` · check after `#15 merged`
   Pull `main`, run `python build_map.py --self-test` (13 roads-alike assertions), rebuild the page, delete `alike-speed` here and on origin, mark B8 `closed` in BACKLOG.md, delete briefs/alike-speed.md, changelog line.

---
Route browser: your Garmin rides on one local page (repeat routes, repeat places, A to B, route builder).
History: [CHANGELOG.md](CHANGELOG.md) · why: [docs/decisions.md](docs/decisions.md) · briefs: [briefs/](briefs/)
Aim: anyone with a Garmin key can install it from the README, it refreshes itself nightly, and the page stays fast on a full history. Feeding routes to a coach (Forge) is tracked in ai-coach B293, not here.
