# Route browser

Your outdoor rides and runs on one map: the routes you repeat with their no-stop stretches and climbs,
the places you do repeats, possible new spots for them, every ride that passed point A then point
B, and a route builder that plans a ride along roads you have ridden. It runs on your own computer
with your own Garmin key (Garmin's free Personal API), and nothing leaves it except the calls to Garmin
and the map (its library and tiles), plus, if you search roads you have never ridden, one download of the
roads and terrain heights around home (section "Roads you have never ridden").

## Set it up (once)

You need Python 3 (python.org) on Windows. Get this folder: on GitHub, Code, Download ZIP, and unzip
it somewhere it can stay (or `git clone` it). In PowerShell, in this folder:

```powershell
pip install -r requirements.txt
```

Make a Garmin key (section "The Garmin key" below) and save it for your Windows user, so the nightly
run can read it too:

```powershell
[Environment]::SetEnvironmentVariable("GARMIN_PERSONAL_API_KEY", "paste-the-key-here", "User")
```

Close and reopen PowerShell, then pull your history (the first run takes a while: about 2 to 8
seconds per activity; change the year to how far back you want):

```powershell
python fetch.py --since 2015-01-01
```

```powershell
python build_map.py
```

Open the page by double-clicking `routes.html` in your `.route-browser` folder
(`C:\Users\<you>\.route-browser\routes.html`). Bookmark it.

Where a browser will not open a file directly, `python serve.py` serves the page on
http://localhost:8124/routes.html.

To update the tool itself later: `git pull`, or download the ZIP again and replace these files. Your
rides and settings are not in this folder, so nothing is lost.

## Keep it up to date: the nightly run

`refresh.ps1` fetches new activities (seconds) and rebuilds the page. To run it every night at 21:00,
paste this once into PowerShell in this folder:

```powershell
$a = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PWD\refresh.ps1`""; $t = New-ScheduledTaskTrigger -Daily -At 21:00; $s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries; Register-ScheduledTask -TaskName "Route browser refresh" -Action $a -Trigger $t -Settings $s
```

If the computer is off or asleep at 21:00, it runs when it next wakes, on battery too (Windows holds
scheduled tasks on battery unless told otherwise). A key saved after you logged in is picked up
without logging out. The top of the page says when
it was last built and the date of your latest ride. If Garmin does not answer, the run tries again for about
5 minutes; if that fails too, a small grey note says so and the next run tries again. A red banner means
you have to do something: Garmin refused the key, or nothing has come through for 3 days. The last run's output is in `.route-browser\refresh.log`.

To run it now: `.\refresh.ps1`. To remove the nightly run:

```powershell
Unregister-ScheduledTask -TaskName "Route browser refresh" -Confirm:$false
```

## Using the page

- Hover a ride to see its name; click it for the details and a Garmin Connect link.
- Elapsed includes stops; Moving, km/h, W and bpm leave out stops (gaps over 30 s).
- The map opens on the area within 30 km of home, so a holiday ride, or a watch left recording across a
  flight, does not zoom it out.
  "Started and ended at home" uses your most common start point, worked out in the page each time.
- The page opens on your last 12 months of rides, so it draws fast. **All years** shows the rest, or set the From date yourself; the
  Route builder and Roads alike use only the rides shown.
- **Map** / **Aerial** at the top right of the map switches the backdrop to aerial photos (Esri's, free, no key); the page remembers it.
- Runs start unticked. The filters apply to every tab; a route shows when any of its rides passes them. Leaving a tab puts the map back to all rides
  (the route builder keeps its route). The tab, ticks and sliders are remembered in your browser.
- In the A to B and Route builder tabs, a click on the map or on a ride drops a point. *Start from home* puts the first one at home; in the builder, *Back to start* makes the route a loop.
- Each tab has a blue **How to use** box: click it for the steps. Hover a column heading with a dotted
  underline to see what it means. Ride names open the activity in Garmin Connect.

### Routes you repeat

Your rides (not runs) grouped into the routes you ride more than once: same start, same finish
(within 500 m), and at least half the same roads. Click a route to see only its rides, drawn on its
most typical ride:

- green = stretches with no stops at your usual pace (two shades, so neighbours stand apart; ★ = 20
  min+, long enough for a 20-min rep). A spot counts as a stop when enough of the rides that passed it
  slowed there, or paused, and were not climbing. Three sliders set how strict that is: the speed
  (default under 70% of usual), the share of rides (default 25%, so a robot that is red 1 time in 4
  breaks a stretch and one coffee stop does not), and the shortest stretch shown (default 8 min, from 1
  to 60), with an optional longest.
- red = climbs of 25 m+ at 3%+ that take 1 to 15 min.
- warm-up to the first stretch, and last stretch to the finish, in minutes.

Click a column heading to sort the table. Above it, pick loops only or one way only and a moving
time range: loops, 50 to 70 min finds your 1-hour loops. Click a stretch or climb to light it up in orange; its box hides or shows it. Routes that never go more
than 1 km from the start (trainer rides, circuits) are left out.

### Places you do repeats

Roads where a ride with power had 3 or more hard efforts on the same stretch (or 2 of 5 min+), in 2 or
more rides. A hard effort is 5 min+ above 1.12x that ride's median power, or 90 s to 5 min above 1.25x
(30-s average). Each place lists its sessions with the ride name, reps, watts, whether the reps went
both ways or one way, and the easy time between them. Click a session to draw its reps: magenta one
way, teal the other. Rides without power are not searched.

### New spots

Places on roads you already ride where you could do intervals but never have: the no-stop stretches and
climbs on your routes that no repeat place covers.

1. **Set your rep length.** Shortest stretch and longest (min) are how long one rep lasts at your usual
   pace; here they apply to climbs too. For 2-min reps try shortest 2, longest 5. *Only stretches of at
   least N km* drops shorter ones.
2. **Sort.** Longest first to start with; click a heading to sort by it, again to flip. *From home* puts
   the nearest first (straight line to the stretch's start).
3. **Click a row** to show only its route's rides, with the stretch in orange. Click it again to let go.
4. **Check it**, with the buttons under the sliders (below).

The sliders and route filters are the ones from Routes you repeat, shown on both tabs. Nothing listed?
Lower the shortest stretch, blank the longest, move the speed slider left or the rides slider right, or
widen the dates and types. Columns: On is the route, Ride the whole route's moving time, Starts how far
into the ride, Lasts the time at your usual pace, Grad. the average gradient. The same road on several
routes is listed once; Both ways means it is also stop-free heading the other way on one of your routes,
so back-and-forth reps should work there.

With a row picked:

- Each ride on this stretch opens A to B with A and B on its ends: every ride's time, W and bpm there.
- Test N min at a speed you set: a blue window you slide along the stretch, with the km of the ride
  to start and finish at, and a warning when the stretch is too short. Use the speed you would hold
  (A to B shows what you held there before).

### A to B

Click the map to drop A, click again for B. Drag either to move it, or press Move A / Move B and click.
The list shows every ride that came within the radius of A and later of B (tick Either direction to
include B-then-A, marked ↩). *Swap A and B* turns the search round. Click a column to sort, click a row to highlight the ride and its A-to-B
stretch in orange. A search also narrows the map to the rides it found; Clear brings them all back.

**Two ways compared.** After A and B, the next clicks drop C and D (or press Move C / Move D): put C on one way
of getting there and D on the other. Each ride is then labelled by which it passed between A and B: C, D, C and D,
or Other (neither, so ways you have not marked show up too); rides from B to A are kept apart, marked ↩. A table
above the rides gives each way's ride count and middle (median) moving time, how much slower it is than the
fastest way, its best time, and middle elapsed time, km, km/h, W and bpm. C and D share A and B's radius. With
only a few rides a way, wind and effort move the times more than the road does: compare Rides and W too.

**Roads shaped like this one.** With a ride picked, Find roads shaped like this stretch looks through every ride
the filters show for places with the same hills and flats over the same length, either way round: a dip that
gives free speed, a flat to sprint on and a rise to slow down on, say. The list is closest first; click a heading
to sort by another column. Your own stretch, and roads overlapping it, are left out. The sliders under the button
loosen the match: each half may be steeper or gentler (default ±20%), the place may be longer or shorter at the
same gradients (default off; each 10% is another pass, so slower), and its bends per km may differ (default ±50%;
far left ignores bends). Fit is the
average height difference in metres once the two are lined up, Differs how it departs from yours, Gradient the
place's own gradient in each half (the limits let it differ from yours: `1500 6` finds about 4 to 7%), From home is
where the place starts, Rides how many rides it was found on (a lower bound), Stopped how many of those stopped on it, and ↩ means you
have only ridden it the other way. Click a place to see it in orange from its start (green dot) and its height
profile against yours. Pick a recent ride as the reference: some older devices recorded heights badly. A short
stretch takes a second or two, a 30 km one several seconds.

No ride of the shape you want? Type it instead, in the box under the button, as pieces of metres then gradient %:
`1500 6` is a 1.5 km climb at 6%, `400 -5, 600 0, 200 3` a dip sprint. The same sliders make it a range: ±20%
steepness and ±30% length on `1500 6` finds climbs of 1 to 2 km at about 5 to 7%. A typed shape has no bends, so
the bends slider does nothing for it.

**Roads you have never ridden.** Once `roads.py` has run (below), tick Only roads never ridden to search those
instead of your rides, with a picked stretch or a typed shape. Their heights come from terrain data, which agrees
with your rides about as closely as two rides of one road agree with each other. For these roads Rides says never,
Stopped counts the traffic lights, stop and yield signs and level crossings on the place, and the last column is the
road's name, speed limit and surface where OpenStreetMap has them. Check a place on the map before riding it: the
map data does not say whether a road is safe or open to bikes.

To set it up, in this folder:

```powershell
python roads.py
```

```powershell
python build_map.py
```

`roads.py` takes the roads within 30 km of home (motorways left out) from OpenStreetMap in one query, and the
Copernicus terrain tiles for the area (public, about 37 MB each), keeps what no ride has been on, and writes
`roads.json` beside the page: about 1.5 MB more page. Run it again now and then for new roads (delete
`osm.json` in `.route-browser` first so the roads are fetched again); the nightly run leaves it alone.

### Route builder

Click the map to drop point 1, then 2, 3 and so on. Each point snaps to the nearest road you have
ridden (within 300 m; a red point found none).

- Drag a point to move it; click it to remove it.
- Drag the route line, or click it, to put a new point in there.
- Drag a number in the list onto another to change the order; × removes the point.
- *Back to start* makes a loop. Points you add after that go in before the way home; click it again to undo the loop.
- *Reverse* plans it the other way round. *Undo* (or Ctrl+Z) takes back the last change, *Clear* included.

Each leg takes the fastest way
between its two points along roads you have ridden, joining pieces of different rides, timed at your
average moving time on each ~50 m piece. It turns only where one of your rides turned, so it never
drops off a bridge onto the road below, crosses to the other side of a dual carriageway, or hops to
a road beside it. The line follows the points of a ride that did each piece. Up to two
other ways are listed when they differ enough and are less than half as slow again; click one to use
it, hover to see it in orange. The total adds up the ways you picked. Roads count only in the direction you rode them; tick Use roads both ways to drop that
(the time is the one for the way you rode). The filters choose which rides make up the roads: untick
mountain biking to plan on the road only.

To ride a route on a Garmin, type a name (up to 15 characters) and save it as a course, one of two ways:

- **For Garmin Connect (TCX):** on Garmin Connect's website go to Training & Planning, Courses, Import, pick
  the file, then send the course to your device.
- **For USB (FIT):** plug the device in and copy the file into the `NewFiles` folder in its `Garmin` folder.

Do not import the FIT file into Garmin Connect: since July 2026 riders have reported that courses imported that way open as
"Invalid course" on the device, while TCX works. The files hold your average times, but no
heights and no turn cues. Garmin Connect adds heights and the climb itself when it imports a course, and replaces the
times with one steady speed: set the speed you want with its Speed Calculator. A FIT file copied over USB skips all that,
so it keeps your times and has no heights.

## Privacy

Every track starts at your home. Everything the tool downloads or builds lives in your `.route-browser`
folder (`cache\`, `routes.html`, `fetch_status.json`, `refresh.log`, and from `roads.py`: `osm.json`,
`roads.json`, `dem\`), outside this folder and any git repo. Never upload or share the page or the cache:
they show where you live. `roads.py` sends OpenStreetMap only a box 60 km across round home and asks for whole
terrain tiles (1 degree square); it never sends a ride, and never asks for the height of a single point.

## The Garmin key

Garmin Connect web, Settings, Personal API token (`connect.garmin.com/app/settings/personalApiToken`),
Create Key, accept the terms, pick an expiry (at most a year), copy the key: it is shown once. Garmin
emails about a week before it expires; make a new one the same way and save it with the
`SetEnvironmentVariable` line above (or in `.env`). Garmin's terms let a key be used only by its owner,
in tools they run for their own use: share this folder, never someone's key.

## For developers

- `fetch.py` pulls the last 12 months by default; `--since` goes further. It only downloads activities
  it has not cached, and goes slowly on purpose (Garmin publishes no rate limits). Types: `cycling`,
  `road_biking`, `mountain_biking`, `gravel_cycling`, `cyclocross`, `bmx`, `running`, `trail_running`
  (not indoor, treadmill or virtual). It reads FIT and TCX downloads; GPX not yet.
- A download that fails is saved in `~/.route-browser/failed.json` and retried at the start of every
  run, whatever `--since` says; the entry goes once the activity is cached. The `done:` line counts them.
- `loops.py` groups routes, records where rides slow down, and finds repeat places. `build_map.py`
  writes the page; the stretch finder, A-to-B matcher and route builder are its JavaScript.
- `python build_map.py --self-test` checks all of them on made-up tracks. It needs `node`, but no network
  and no key.
- What changed is in [CHANGELOG.md](CHANGELOG.md), why it is built this way in
  [docs/decisions.md](docs/decisions.md), and what is planned in [NEXT.md](NEXT.md) and
  [BACKLOG.md](BACKLOG.md).
