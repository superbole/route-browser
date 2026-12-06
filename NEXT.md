# Next

## Queue

1. **Drop rides with broken heights from Roads alike (B7)** — Sonnet · medium · AFK/Auto · blocked by W1
   Brief: [briefs/broken-heights.md](briefs/broken-heights.md)
   About 1 ride in 10 has heights that make the new profile search unreliable; pick a rule and measure it.

## Watching

**W1. PR #9 merged: put this checkout back on main** — `Sonnet` · effort `medium` · `HITL/Auto` · added `2026-12-06` · check after `PR #9 merged`
   The nightly refresh builds from whatever branch is checked out here (now feat/alike-roads). Once merged: switch to main, pull, run the self-test, delete the branch.

---
Route browser: your Garmin rides on one local page (repeat routes, repeat places, A to B, route builder).
History: [CHANGELOG.md](CHANGELOG.md) · why: [docs/decisions.md](docs/decisions.md) · briefs: [briefs/](briefs/)
Aim: anyone with a Garmin key can install it from the README, it refreshes itself nightly, and the page stays fast on a full history. Feeding routes to a coach (Forge) is tracked in ai-coach B293, not here.
