# Next

## Queue

Empty: both backlog items (B6, B8) are in open PRs, watched below.

## Watching

**W5. Book #15 (Roads alike fast again, B8) once merged** — `Sonnet` · effort `medium` · `HITL/Auto` · added `2026-12-09` · check after `#15 merged`
   Pull `main`, run `python build_map.py --self-test` (13 roads-alike assertions; 17 if #17 merged first), rebuild the page, delete `alike-speed` here and on origin, mark B8 `closed` in BACKLOG.md, delete briefs/alike-speed.md, changelog line. If #17 merged first, #15 needs a rebase onto it (both change `alike()`).

**W6. Book #17 (roads never ridden and typed shapes, B6) once merged** — `Sonnet` · effort `medium` · `HITL/Auto` · added `2026-12-10` · check after `#17 merged`
   Pull `main`, `pip install -r requirements.txt` (adds Pillow), run `python build_map.py --self-test` (3 roads-never-ridden and 17 roads-alike assertions), rebuild the page, delete `unridden-roads` here and on origin, mark B6 `closed` in BACKLOG.md, delete briefs/unridden-roads.md, changelog line. If #15 merged first, #17 needs a rebase onto it (both change `alike()`). `~/.route-browser/roads.json` already exists; no need to rerun `roads.py`.

---
Route browser: your Garmin rides on one local page (repeat routes, repeat places, A to B, route builder).
History: [CHANGELOG.md](CHANGELOG.md) · why: [docs/decisions.md](docs/decisions.md) · briefs: [briefs/](briefs/)
Aim: anyone with a Garmin key can install it from the README, it refreshes itself nightly, and the page stays fast on a full history. Feeding routes to a coach (Forge) is tracked in ai-coach B293, not here.
