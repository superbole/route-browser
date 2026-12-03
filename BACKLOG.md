# BACKLOG — route-browser
<!-- last-id: 5 -->

Everything worth doing that is NOT in `NEXT.md`'s Queue. Unbounded and unordered —
the ordering that matters lives in the Queue, which is capped at 5 and refilled from here.

Items marked `queued` are on the Queue right now and stay listed here until the work lands.
Where the repo has GitHub Issues, `tools/sync_backlog.py` mirrors this file to them; the
file is the writer and Issues is the copy that survives a lost machine.

## B4. Add a CI workflow that runs the self-test on every PR
`Sonnet` · effort `medium` · `AFK/Auto` · added `2026-11-28` · issue `#5` · closed `2026-12-03`
The repo is public and has no `.github/workflows` at all, so an AFK PR's only test evidence is
the worker's own report. `python build_map.py --self-test` already exists and passed on the
B2 and B3 AFK branches (2026-11-25/26). Shape: one workflow on `pull_request` and pushes to
`main`, running that command. Use `windows-latest` if the self-test touches Windows paths
(tv-photo-rotator needed it, decision row 26 there); otherwise `ubuntu-latest`. Found in the
W16 review of the first private AFK week (`workspace` briefs/w16-handover.md).
