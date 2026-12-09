# Next

## Queue

1. **Make Roads alike fast again (B8)** — Opus · high · HITL/Auto
   Brief: [briefs/alike-speed.md](briefs/alike-speed.md)
   #12 made a search ~3x slower (~20 s, ~130 s with length ±30%); most of it is the grouping loop. Ahead of B7 because of the aim line.
2. **Drop rides with broken heights from Roads alike (B7)** — Sonnet · medium · AFK/Auto
   Brief: [briefs/broken-heights.md](briefs/broken-heights.md)
   About 1 ride in 10 has heights that make the new profile search unreliable; pick a rule and measure it.

---
Route browser: your Garmin rides on one local page (repeat routes, repeat places, A to B, route builder).
History: [CHANGELOG.md](CHANGELOG.md) · why: [docs/decisions.md](docs/decisions.md) · briefs: [briefs/](briefs/)
Aim: anyone with a Garmin key can install it from the README, it refreshes itself nightly, and the page stays fast on a full history. Feeding routes to a coach (Forge) is tracked in ai-coach B293, not here.
