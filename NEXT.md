# Next

## Queue

1. **Drop rides with broken heights from Roads alike (B7)** — Sonnet · medium · AFK/Auto · blocked by W2
   Brief: [briefs/broken-heights.md](briefs/broken-heights.md)
   About 1 ride in 10 has heights that make the new profile search unreliable; pick a rule and measure it.

## Watching

**W2. PR #12 merged (Roads alike tolerances)** — `Sonnet` · effort `medium` · `HITL/Auto` · added `2026-12-06` · check after `PR #12 merged`
   Review and merge PR #12; one search with the length slider at ±30% on the real history shows whether 7 passes is too slow. Item 1 waits on it because both change the roads-alike self-test. Once merged: pull main here, unblock item 1.

---
Route browser: your Garmin rides on one local page (repeat routes, repeat places, A to B, route builder).
History: [CHANGELOG.md](CHANGELOG.md) · why: [docs/decisions.md](docs/decisions.md) · briefs: [briefs/](briefs/)
Aim: anyone with a Garmin key can install it from the README, it refreshes itself nightly, and the page stays fast on a full history. Feeding routes to a coach (Forge) is tracked in ai-coach B293, not here.
