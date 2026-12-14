# Release notes

## 1.50.0 - 2026-12-14

- **Learn reads the obvious gap between an empty room and people.** On many gates the graph
  makes it plain: the empty room sits in a narrow band of noise at the bottom, people read
  far above it, and almost nothing lies in between. Learn now finds that gap in every
  recording, labelled or not, and keeps the gate's threshold inside it, clear of presence's
  edge (or off). A wrong label can no longer pull a threshold down into the noise, where
  the radar never turns off, or up onto the edge of presence. Labels still choose where in
  the gap it sits, down to where the noise ends, so quiet presence just above the noise is
  still caught.
  Gates where quiet presence fills the middle, as in a bedroom, have no such gap and learn
  as before.
- **Empty labels over someone who was there are dropped.** Where a gate reads plainly
  above its gap, someone was there, whatever the label says. That stretch, and only that
  stretch, is left out of the Empty evidence and out of the assessment; the rest of the
  label still counts. Before, one such label could stop Learn from ever lowering a
  threshold that was missing people. Step-outs inside Present labels, where every gate
  reads like the empty room, are still left out as before.
- **Fewer false presence guesses on radars that report in steps of 10.** A quiet gate
  that read 0 almost all the time and 10 now and then was taken to have jumped far above
  normal when it read 10, so rooms were guessed occupied while every gate showed
  empty-room noise. One reading step above silence no longer counts as presence. On the
  last week of real recordings this cut such guesses from 31 to 5 hours in a kitchen and
  from 7 hours to 12 minutes in a bedroom, without missing any clearly occupied time.

## 1.49.0 - 2026-12-12

- **Several radars on one ESP are separate radars.** Where an ESP puts two or more radars
  on its main Home Assistant device, the tuner used to read them as one radar. Their gate
  readings were recorded together, and Learn and Apply changed only one radar's thresholds.
  Each radar is now told apart by the start of its entity IDs (`hall_left_g0_move_energy`,
  `hall_right_g0_move_energy`), however many there are and whatever they are called. Each
  is recorded, learned, applied and recovered on its own, and is named after the device
  plus its own part (**Hall Sensor Left**). ESP-wide entities such as Bluetooth serve every
  radar on the device. A radar alone on its device is unaffected and keeps its history.
- **What happens to a merged radar.** It is listed no longer, and its recorded history is
  kept but not shown: it mixed the radars' readings. Each new radar starts with its labels,
  recording setting, presence sources and exclusion. They watch the same room, so the
  labels hold for each. Record again before learning them.
- **Radars on one ESP can cover different rooms.** A radar takes its device's area, unless
  all its gate energy sensors have been given an area of their own in Home Assistant.
- **Learn recovers radars on an ESP with several Query Params buttons.** Learn no longer
  stops with "Multiple Query Params buttons found; use one radar per HA device". Recovery,
  Apply and timeout changes press the radar's own button. Restored buttons that nothing
  provides any more, such as one left behind when a radar moved to its own subdevice, are
  ignored.

## 1.48.0 - 2026-12-09

- **Learned thresholds keep room on both sides.** Learn used to settle anywhere that scored
  equally, which was often right at the loudest reading you labelled Empty or right at the
  quietest you labelled Present. Then a little more noise, or someone a little quieter,
  flipped the result. Learn now moves the result into the middle of the gap between them,
  with as much room from your Empty labels as from your Present ones. It never makes
  either worse to do so. Only where the two genuinely overlap does a threshold sit on an
  edge, and the result's diagnostics then show no leeway.
- **Rooms with little labelled presence no longer learn thresholds that are far too
  sensitive.** Where only a few short periods were labelled Present – typically a hallway
  or landing, where people only pass through – Learn could lower thresholds into the
  empty room's own noise. It then triggered in most labelled Empty periods to allow for
  quiet presence that had never been labelled. Learn still leans towards catching quiet
  presence in such rooms, but no longer at the cost of false activity your Empty labels
  show. Learn such rooms again (overnight learning does this) and review the result
  before applying it.

## 1.47.1 - 2026-12-03

- **Labelling several rooms and radars now asks first.** **Label time range** on the
  **Label several rooms and radars** card shows what it is about to do before saving: every
  ticked room, zone and radar, the status, and the period. Cancelling saves nothing.
  Previously one click relabelled everything ticked, replacing overlapping labels.

## 1.47.0 - 2026-11-29

- **Label a room from its room page on the Overview.** With
  [Overview Extras](https://github.com/GarbledMess/ha-overview-extras) 0.6.0 or later, the
  page of each room with recording radars (tap into the room on Home Assistant's Overview)
  gets a duration picker and **Present** / **Empty** buttons. Positive durations (1 minute
  to 1 hour) label from now; negative ones label the last few minutes. These work exactly
  like room labels set in the panel. Without Overview Extras nothing changes; see
  [Labelling from room pages](README.md#labelling-from-room-pages).
- **New setting: who can label from room pages.** Configure now opens a menu with
  **Recorded history location** (unchanged) and **Labelling from room pages**: admins only
  (the default), everyone, or admins plus chosen users. Changing who can label applies at
  once, without reloading the integration. Everything else stays admin-only.
- **Labels can be removed from a time range.** **Label a time period**, the graph selection
  and the radar and room History editors now offer **Remove labels** next to the three
  statuses. It takes the manual labels off the range for everything chosen, trimming or
  splitting labels that cross its edges, and adds nothing in their place. Previously the
  only way to undo a range was to label it Unknown, which is a label in its own right
  (now called Exclude): it also stops automatic estimates being used there.
- **The Unknown label is now called Exclude**, to say what it does: it keeps the period
  out of learning. The **Presence now** choice that had been called Unknown is now
  **No label**, since choosing it ends the live label and saves no Exclude period.

## 1.46.1 - 2026-11-24

- **Fixed errors flooding the log for radars without range settings.** After 1.46.0, a radar
  without **Max Move Distance** and **Max Still Distance** settings logged
  `AttributeError: 'NoneType' object has no attribute 'lower'` on every gate reading. Such
  radars now keep every gate quietly, as intended.

## 1.46.0 - 2026-11-23

- **Gates beyond a radar's range are no longer recorded or graphed.** The tuner reads each
  radar's **Max Move Distance** and **Max Still Distance** settings. Move and still gates
  farther out are recorded as missing, and the radar and room graphs leave them out
  (including history recorded before). Changing a setting takes effect within a couple of
  seconds. A radar without those settings, or whose settings are unknown, keeps every gate.

## 1.45.0 - 2026-11-23

- **Far less load on Home Assistant from the radars.** The ESPHome package has a new
  **Combined Gate Report** switch, off by default. When it's on, a radar sends its 18
  gate energies as one **Gate Energies** state instead of 18 separate sensor changes, and
  the gate sensors refresh only every 5 minutes. In a 14-radar home, gate state changes
  dropped from about 21 a second to about 5, with the same readings. That means less work
  for Home Assistant's main loop, the recorder database and open dashboards. The tuner turns
  the switch on for the radars it includes and reads Gate Energies. It falls back to the
  gate sensors on older firmware, so packages and tuners can be updated in either order.
  Removing the integration turns the switches off again. See
  [Combined Gate Report](docs/esphome-recovery.md#combined-gate-report).
- **The package can report distances and summary energies only on presence change.**
  With `ld2410_summary_on_presence_change: "true"`, Moving/Still Distance, Moving/Still
  Energy and Detection Distance report once when the radar finds or loses presence and
  hold that reading. Off by default; the tuner does not use these sensors.

## 1.44.0 - 2026-11-22

- **Recorded history can live on a USB drive, SD card or network share.** Choose a folder
  under **Settings → Devices & services → LD2410 Tuner → Configure**. The existing
  history is moved there safely (copied and checked before the old copy is removed), and
  nothing is written while the drive or share is not mounted. Labels, settings and
  results stay in Home Assistant's storage. **Recorded data** shows where history is
  stored. See [Storage location](docs/storage.md#storage-location).

## 1.43.0 - 2026-11-21

- **LD2410C radars with Gate Rounding are supported.** The tuner recognises these
  radars by their Gate Rounding control. It keeps learning, showing and applying the
  radar's own threshold, offers only the values a rounded control can reach, and writes
  the control value that stores it. Radars without Gate Rounding are unchanged. The
  example ESPHome package shows each threshold as the band its radar threshold opens,
  and gains a name prefix, a Bluetooth setting (off by default) and a default timeout
  for first installs.
- **Pickers save with a button.** The presence priority, automatic Apply and automatic
  timeout pickers no longer save as soon as you pick. Each has a Save button, and an
  unsaved choice survives a panel refresh until you save it.
- **Timeout suggestions count each missed second once.** When a zone and its area were
  both labelled present over the same second, that second was counted twice. It now
  counts once, at the highest presence priority among the labels that miss it.
- **Presence lanes are easier to read.** Present is blue, Empty orange and Unknown
  grey, as solid bars. These colours stay distinct for colour-blind readers. Empty and
  Unknown used to be dashed and dotted, which made one long period look like many
  short ones.

## 1.42.0 - 2026-11-19

- **Background work makes room for Home Assistant.** The workers' memory limit used to be
  a fixed number. It now follows what Home Assistant can spare. A job starts only while
  Home Assistant has free memory beyond a reserve kept for it, and its limit is a share
  of that room. Learn waits for room as long as it takes, a chart gives up after 30
  seconds, and a save waits up to 5 minutes, then runs at its old limit.
- **Jobs pause while Home Assistant is busy.** A running job is paused while Home
  Assistant falls behind, and resumes once it has been responsive for a few seconds.
  Paused time does not count against the job's deadline. If memory runs short, a job is
  stopped and can run later; saves are paused but never stopped.
- **The Workers section shows each job's limits**, and when a job is waiting for free
  memory or paused.

## 1.41.5 - 2026-11-18

- **Background work survives a stuck temporary folder.** A worker temporary folder that
  could not be deleted closed the worker until a restart, taking charts, Learn and the
  recording pages with it. The folder is now left behind with a warning in the log.
- **Less work on Home Assistant's main loop during Learn.** Checking Learn's sources and
  finding a room's other radars for the timeout step copied every room-mate's labels just
  to read them. They are now read in place.
- **Faster Learn on large rooms.** A ranking pass whose result was always discarded is
  skipped. Results are unchanged.
- **Opening a room redraws once.** Opening a room or zone sometimes redrew the whole layout
  twice; now only rooms whose contents are out of date are redrawn.
- **A failed hourly cleanup is logged once**, not twice.

## 1.41.4 - 2026-11-18

- **The score explanation mentions presence priority.** "What the score means" said missed
  presence always costs 5 points. Where the scored room or zone has a presence priority
  other than 1, both missed-presence costs are multiplied by it, and the note now says so.

## 1.41.3 - 2026-11-18

- **Room Learn says what it does with timeouts.** The notes under a zone learning together
  and under linked zones said each radar keeps its own timeout and only thresholds are
  written. Room Learn also checks each member radar's timeout and, where automatic timeouts
  are on, sets the suggested one, shorter or longer. The notes now say so.

## 1.41.2 - 2026-11-18

- **A lighter panel, especially on phones.** The panel refreshes every 3 seconds, and each
  refresh rebuilt every radar card and room header, although rooms and zones start closed and
  almost all of that was out of sight. Cards and headers inside a closed room or zone are now
  left as they are and brought up to date when it opens. On a twelve-radar home with the CPU
  slowed to phone speed, a refresh took about 0.67 s of the page's time and now takes about
  0.08 s (0.11 s to 0.016 s on a desktop).
- **Smaller refreshes.** Each refresh no longer sends per-gate percentiles the panel never
  shows (the statistics export still has them): 117 KB to 78 KB on the same home, and about
  a fifth less work for Home Assistant per refresh.

## 1.41.1 - 2026-11-18

- **Storage keeps recording through failed cleanups.** A cleanup that failed for a
  passing reason (a worker timing out, a disk error, a refusal while backing off) paused
  recording on every radar until the next restart. Recording now pauses only when the
  ceiling cannot be met by the settings and saved results alone.
- **The daily cleanup finishes.** On a store large enough to be cleaned in batches, a batch
  was discarded whenever its radar recorded anything while it ran (which an active radar
  always does), then the cleanup backed off for one to seven days. Batches now apply while
  radars record. A radar's histograms are taken from the batch only if no labelled time
  was recorded meanwhile; otherwise they are counted again.
- **Size trims keep the age expiry and always finish.** A trim to the ceiling dropped the
  age-expiry cuts planned before it, and re-planning could loop without end. Cuts now only
  grow, so planning ends.
- **Headroom after an automatic size trim.** A save that finds the store over the ceiling
  now trims it to 90% of the ceiling, not to the ceiling itself, so the next save does not
  trim again. The headroom comes from automatic time only: human-labelled time goes only
  as far as the ceiling needs. Each step of the trim search no longer re-measures the
  whole JSON store and history folder.
- **Shorter backoff.** A failed cleanup is retried after an hour, doubling up to a day
  (was 12 hours doubling up to a week).
- **Leftover transaction folders are removed.** Private storage folders left by a restart
  during a transaction, or by a failed acceptance, are deleted at startup. Their hard
  links kept trimmed days on disk.

## 1.41.0 - 2026-11-17

- **Presence priority for each room and zone.** Choose how Learn trades missed presence
  against false presence, room by room: from **Avoid false presence** (a missed second
  costs as much as a false one) through **Balanced** (5×, the previous behaviour and the
  default) to **Never miss presence** (50×). The priority scales the missed-time cost, the
  presence price and floor, and the quiet-presence prior. A room that favours presence
  drops the guard against more mostly-false-active empty periods; a room that favours
  empty time drops the guard against more mostly-missed episodes. Radar-timeout
  suggestions price missed presence at the room's priority too. Reports show the
  missed-time cost each room actually used. Changing a priority marks the room's results
  out of date.

## 1.40.1 - 2026-11-17

- **Radar timeouts in rooms with several radars.** A room or zone's labelled presence now
  counts for each of its radars: it is missed only where none of them holds presence, and a
  room Learn tunes the room's radars together. A saving under 3% of the cost is treated as
  noise and keeps the shorter timeout. On the real recording, the two-radar living room
  (which got no suggestion before) would set one radar to 30 seconds and keep the other at
  1: across every Learn target, missed presence fell from 2.2 to 0.6 minutes and dark
  spells from 24 to 6, with labelled-empty false light unchanged (9.7 minutes), false
  starts 1,507 to 1,492, and confident-empty false light up from 249 to 273 minutes.

## 1.40.0 - 2026-11-17

- **Learn suggests each radar's timeout.** Every Learn (manual or overnight, one radar or a
  room) scores 1 to 30 seconds and the radar's own timeout on the radar's recordings at its
  live thresholds, priced as Learn prices missed presence against false light, and suggests
  the shortest timeout that keeps at least 80% (configurable, 50 to 100%) of the best
  timeout's improvement. The dark spells, missed time, false light and false starts of each
  show under **Radar timeout** in the radar's learning details. On a real eight-radar
  recording, the one radar it would change (1 to 8 seconds) took the dark spells in labelled
  presence from 45 to 34 and missed presence from 5.6 to 4.8 minutes, with no more false
  light in labelled or confidently empty time.
- **Automatic radar timeouts**, off by default: a global default in the learning settings
  (overnight learning only or every completed Learn) and a per-radar override. Where on,
  Learn sets the suggested timeout on the radar's timeout number and checks the radar
  reports it; the next Learn tunes the thresholds for it.

## 1.39.4 - 2026-11-16

- A range selected on a radar's graph is labelled like everywhere else: From, To and a
  Status dropdown, then **Label time range** (or **Cancel**). Choosing a status no longer
  labels the range at once.

## 1.39.3 - 2026-11-16

- Learn leaves out presence only move gates see without repeating the same interval work
  for every labelled period: on a real recording a two-radar room's cold Learn used 10%
  less CPU (about 98 to 88 seconds on a desktop), with identical thresholds.

## 1.39.2 - 2026-11-15

- One set of words for a presence status everywhere in the panel: **Present**, **Empty** and
  **Unknown** (instead of "Not present", "NOT PRESENT", "Not Present" and "Unknown /
  exclude" in different places).
- The card for labelling many rooms at once is now **Label a time period**, in two parts:
  the rooms and radars (with saved selections), then the period. Like the other label
  editors, the period has From, To and a Status dropdown, and nothing is labelled until
  **Label time range** is pressed. Its title sits beside the chevron like the other cards'.
- That card lists every radar under its own area. A radar that records nothing is not a
  member of its area's room, so it was listed (and ticked by default) as if it were in no
  room; it now shows under its area, marked "not recording", and is never ticked by
  default. An area with no recording radar shows its radars under its name.

## 1.39.1 - 2026-11-15

- The main worker no longer works on **Seen by** for rooms that are closed. While the panel
  was open, every room and zone re-attributed its last 72 hours every five minutes, though
  **Seen by** only shows inside an open room; now only the rooms open on the panel are
  attributed, and a closed room keeps its last result until it is opened again.

## 1.39.0 - 2026-11-15

- **Label several rooms and radars**, a new card, labels one period Present, Not present or
  Unknown on any mix of rooms, zones and radars at once, each at its own level (a room's
  Empty is Empty for each of its radars). Every room is ticked the first time; after that
  the last selection is remembered, and selections can be saved under a name.

## 1.38.0 - 2026-11-15

- Guesses a radar's labels prove uninformative no longer train Learn or decide room truth,
  for every radar. A radar records guesses against the references it had at the time, so
  guesses made before its labels existed could say present through every labelled empty hour
  and still count. Each guess source is now checked against the radar's own, zone and room
  labels (an empty room or zone is empty for each of its radars); one that is right no more
  often than chance is discarded, and in a room it no longer vetoes the other radars' Empty.
  On a real eight-radar recording, scored at each radar's own timeout with no other hold: a
  two-radar room's false light on confidently empty time fell from 78 to 10 minutes and its
  false starts from 421 to 118, for 36 more seconds of missed labelled presence over 16.7
  hours (1.5 to 2.1 minutes; 20 dark spells instead of 5, the longest 44 seconds instead of
  40); a single-radar room's missed labelled presence fell from 154 minutes to none, for 62
  minutes of false light and 62 false starts over 87 confidently empty hours; every other
  radar detects exactly as before. Cold Learn used the same or less CPU on every target (up
  to 54% less) with the same or less memory.

## 1.37.0 - 2026-11-15

- A radar can be excluded: **Exclude radar** on its card leaves it out of recording,
  learning, Apply and rooms until **Include again** under **Excluded radars** brings it back.
  Nothing stored for it is deleted, and the radar itself is not changed.

## 1.36.0 - 2026-11-14

- Learn gives move and still gates different roles. Move gates are no longer searched: each
  is set a third of the way between its empty-room noise and what real arrivals reach, and a
  move gate that does not rise at arrivals is turned off. The still search runs on still
  gates only. On a real eight-radar recording, move-caused false presence fell on every
  radar (one radar's move-caused false starts on unseen time fell from 81 to 0), a held-out
  human-labelled room had fewer false triggers with no extra missed presence, and cold
  Learn used 13% less CPU in total (up to 24% less per radar) with equal or lower memory.
  Where human empty labels contain the energy of a neighbouring zone, move gates rise above
  it, which can cost a little presence near that zone.

## 1.35.0 - 2026-11-13

- The day graphs in **Past presence labels** and **Room presence** can zoom into part of the
  day: zoom in and out, move earlier or later, zoom to the selected period, or return to the
  whole day. The shortest window is ten minutes. Zoomed windows load finer data, down to
  six-second buckets, and the label bar and selection follow the zoom so short periods can
  be labelled precisely. Windows of half an hour or less show seconds on the time axis.

## 1.34.6 - 2026-11-13

- **Download day CSV** is now written by Home Assistant in one pass and downloaded as a file,
  instead of the panel fetching the day in fifteen worker pages and assembling it. The file
  is byte for byte the same. For a day of 142,000 readings in a constrained test container,
  the export took 6 s instead of 15, used 1.3 s of Home Assistant CPU instead of 6.9, and
  Home Assistant's 95th-percentile response time during it was 48 ms instead of 177 ms.
- Both exports are written on the integration's own low-priority thread; no Home Assistant
  executor thread waits for them.

## 1.34.5 - 2026-11-13

- Learn for a single radar uses about a quarter less CPU and about 40% less memory, with
  identical results. On a synthetic 200,000-row history, a first Learn fell from 26.5 to
  20 CPU seconds and from 170 to 93 MiB, and a Learn after a label change from 12.5 to
  9.7 CPU seconds. Scoring now reads only the replayed detections it scores.
- Searching radars with known on/off timing counts each label's detections from its own
  part of the history, about 4.5 times faster per cost evaluation.
- Room Learns give identical results with about the same CPU.

## 1.34.4 - 2026-11-13

- The open panel's 3-second refresh no longer resends every room's whole label history. The
  panel says which labels it already has, and a room's labels are sent again only when their
  content changes, including a sensor label that is still growing. On a twelve-radar test
  home, each refresh fell from 562 KB to 116 KB and from about 16 ms to 11 ms of Home
  Assistant time.
- The recording poll finds the human label of each new reading through an index instead of
  scanning every saved label.
- Fixed: a radar's label list that storage maintenance replaced could be read stale by
  reference training until the next label edit.

## 1.34.3 - 2026-11-13

- Reading recent history no longer copies the whole day recorded so far. The 5-second
  recording poll, the room estimate and other live readers now copy only the rows they need.
  On a synthetic busy day of 700,000 readings, the poll's read fell from about 8.6 ms to
  1.3 ms, and refreshing a room estimate from about 0.8 s to 0.15 s, with identical results.

## 1.34.2 - 2026-11-13

- Recording no longer starts a worker process every few seconds. New readings are appended to
  the day's log directly; finishing, trimming and repairing days still run in protected
  workers. In a constrained test container with six busy radars, five minutes of recording
  used 0.1 s of CPU instead of 13 s, copied nothing instead of 482 MiB, and Home Assistant's
  95th-percentile response time while recording fell from 50 ms to 2 ms. A failed write leaves
  the log as it was and keeps the readings for the next attempt.
- A room with a camera, sensor or Bermuda source no longer saves all settings every few
  seconds while its label grows. The label is saved when it opens and closes, and with the
  regular five-minute state save in between.

## 1.34.1 - 2026-11-11

- Changing storage settings now completes while a radar records new readings. Trimming
  checks the finished days it replaces and refreshes live histogram counts before saving.
  Concurrent edits to affected labels and finished days remain protected.

## 1.34.0 - 2026-11-11

- The tuner panel now shows live status for the main, display, and history-save workers:
  current task and stage, elapsed time, queued work, and process memory and CPU when available.
  The card continues updating while a panel action is running.
- After two successful runs of the same task, the panel estimates remaining time from recent
  durations. It says when a job passes that estimate. A progress indicator is ready for measured
  percentages; until a worker supplies them, it says progress is unavailable.

## 1.33.5 - 2026-11-11

- History maintenance now keeps per-day retention and occupancy statistics beside unchanged
  days, so later batches avoid decoding and recounting them. Replacement days are staged on
  disk, and the worker does not retain a decoded-day cache while maintaining history.
- Maintenance reports time and current memory by stage. Its worker supervisor samples peak
  resident memory during the job; the inherited process high-water counter is no longer used
  as the maintenance memory result.
- Failed storage acceptance retains recovery files and the original error without closing
  unrelated workers. Backoff reports the preceding failure, and retry bookkeeping cannot
  hide the maintenance error.

## 1.33.0 - 2026-11-07

- Threshold fitting is replaced by a new engine. On a real home, a two-radar room's Learn
  used about 8 times less CPU than before, and an unchanged repeat is almost free. Single
  radars cost about the same as before. The first Learn after updating rebuilds its caches.
- Learn catches quiet presence better, with far less false activity. A fit now lowers its
  thresholds, together and then gate by gate, when that catches more presence for little
  false activity. Reports show errors per episode and flag suspicious stretches of labels.
- Learning sets now use all retained shared recordings, not just the last week. Automatic
  evidence is limited to 28 days and human evidence to the newest 400 labelled hours.
- Overnight learning skips a radar or learning set only when nothing it learns from has
  changed, and shows "Nothing new" for it. After a restart, the rest of the night continues
  about five minutes later the same day. Radars with your changes go first, and a Learn you
  start goes ahead of the rest of the night.
- The metadata check allows larger saved reference data, so it can't refuse graphs and Learn
  on a home with many labelled radars.
- Add an offline validator for private history exports. It writes anonymous accuracy and
  resource reports without changing the history or uploading recordings.

## 1.32.2 - 2026-11-05

- Learn no longer stops after two minutes of CPU on slower hardware. Fits may now use up to
  15 minutes of CPU at the lowest processor and disk priority, and saving recordings has its
  own queue, so a long fit cannot hold up a save or a graph.

## 1.32.1 - 2026-11-05

- Graphs, Learn and room assessments no longer fail with "Metadata node budget exceeded".
  Automatic room labels from Bermuda and other sensors pushed saved data over a fixed limit;
  the limit is higher, and those labels now expire with the recordings they describe.
- Home Assistant no longer reports "Something is blocking Home Assistant from wrapping up
  the start up phase" because of this integration. Seen by refreshes, the delayed save,
  overnight learning, room assessments and label timers now run as background work that
  start-up does not wait for.
- Saved radar results from the current learner are no longer labelled "Older learning model
  · learn again". The panel compared results against an outdated learner name, so no result
  could reach "Targets met".
- Recording no longer stops saving after a late or slow worker cleanup. One such event
  closed the worker service until Home Assistant restarted, while readings piled up in
  memory. Saves now continue, directly if the service really has to close.
- A recorded history save that fails is now logged, and the stall warning names a closed
  worker, the storage lock and what the save is waiting on.
- Labels and settings are no longer lost when storage maintenance fails or runs out of
  time, whether during normal use or at shutdown. They are now saved without it.
- History cleanup no longer runs out of CPU or memory on a large store. It works through
  small batches in the background, keeps its progress, and waits up to a week between
  retries after failures. Routine saves no longer start a worker or copy any history.
- The Bermuda section now names rooms it can't use and why: recording is off for the
  room's radar, or no radar is assigned to that Home Assistant area.
- Radar and room status charts now show labelled Human, Entity / sensor and Guessed
  evidence lanes. Each kind can be hidden with a remembered viewer preference. Room
  guesses stay separate per radar. Rendering clips and merges periods and batches
  SVG paths by state; toggling uses the loaded data without another request.

## 1.32.0 - 2026-10-27

- The Bermuda section is much simpler: one **Use this phone** switch per phone or watch,
  a switch and optional range per room, and a global **Only within** range that blank room
  ranges use. Each switched-on phone counts for every switched-on room.
- Bermuda only ever marks a room Present. Nobody's phone being in a room no longer means
  the room is empty; **Mark "Not Present"** is decided by on/off sources.
- Room presence sources (cameras, on/off entities, Bermuda) now train the radar of a room
  or zone that has a single radar, as manual room labels already did.
- On upgrade, existing Bermuda assignments convert automatically. A room keeps the widest
  range it had, and assignments that match no room are kept for recovery.
- Learning a room or zone no longer runs out of memory. On real history a seven-day fit
  of one radar needed about half the memory it did, and room learning no longer fails with
  "Invalid physical history window" when room labels start before the learning window.
- Cached results are no longer lost on Windows when another program briefly holds the
  cache file; the write is retried.

## 1.31.1 - 2026-10-26

- Recorded history is far harder to lose when saving stalls. On one install a save never
  finished, leaving five hours of readings in memory only, and the restart for an update
  lost them, with nothing in the log. Saves of recorded history can no longer be held back
  indefinitely by other work queued for the worker: once one has waited a minute, it runs
  as soon as the current job ends. At shutdown, readings still in memory are written
  straight to disk if the normal final save fails or takes over a minute.
- If recorded history still goes unsaved for 15 minutes, the panel shows a warning, and the
  log says so once with details of what saving is waiting for (and again when it resumes).

## 1.31.0 - 2026-10-25

- Much less work on Home Assistant's main loop and in the background, with exactly the
  same results. Measured on a real install (desktop; a Raspberry Pi takes longer, in
  proportion):
  - Refreshing which radars see each room ("Seen by") takes about 2 s instead of 30 s
    once warm (about 9 s the first time).
  - The daily cleanup takes about 20 s instead of 64 s.
  - A room assessment takes about 27 s instead of 80 s, and a room Learn about 420 s
    instead of 590 s.
  - A radar's Learn takes about a fifth less processor time: the threshold search skips
    windows with no labelled time, which cannot change a score.
  - Saving recorded history to disk holds the history store's lock only while taking
    the records, and encodes each record once (about 30% less work per save).
  - Learning references from live readings no longer rebuilds the radar's label index
    every minute; it is kept until the radar's labels change.
  - A save holds the main loop for about 37 ms instead of 267 ms.
  - Startup replays the day's log about a third faster.
  - Rebuilding references, sampling, charts, snapshots and comparisons each take
    roughly a quarter to two thirds less processor time.
- Room attribution is now worked out a day at a time, and finished days are kept beside
  the history (within the existing result budget), so later runs only redo the days
  that changed.
- The JSON export now downloads as a file instead of being shown in the panel. The
  download link is signed, admin-only and expires after 10 minutes.
- Recorded data now sits inside each radar's card instead of at the top of the panel.
- All Bermuda settings are now in one Bermuda section. For each tracked device, tick
  the radars, rooms and zones it should label, optionally with a range and an area
  other than the target's own (a zone's own area is any of its radars' areas). A
  room's Bermuda labels still use that room's presence-source confidence, absence and
  trim settings. Existing Bermuda sources in radar and room settings move into the
  section once, keeping their ranges and areas, and the radar and room source editors
  now offer only Boolean sources.
- Unloading the integration can no longer save after Home Assistant has shut it down.

## 1.30.1 - 2026-10-24

- Labelling history no longer freezes Home Assistant. Adding or editing a history period,
  changing the presence label or a label timing out recounted each day the label touched
  on Home Assistant's main loop, about 1 s per busy day on a desktop (more on a Raspberry
  Pi), and the labelled time in the reply took about as long again. Both now run in the
  background: the main loop is held for at most about 45 ms, and the label histograms
  follow about a second later, exactly as before.
- The first label after a restart or a cleanup applies at once instead of waiting about
  5 s for all of the radar's history to be counted; its histograms follow once counted.

## 1.30.0 - 2026-10-24

- Learn is much faster, with exactly the same results. On five real radars with about
  four weeks of history, a Learn takes about half the processor time it did once a
  radar has learnt before (19% less on the first run after its history or labels
  change). A radar's own Learn now rates each candidate threshold from the few
  stretches of history it changes, instead of re-adding all of them. What Learn works
  out from each finished day is kept beside that day, so the next Learn reads it
  instead of working it out again. It is worked out afresh whenever the day, its
  labels or the integration's code change, and has its own 32 MB disk budget.
- When there is no automatic weight, Learn no longer compares two policies that are
  the same.
- Recorded history takes about half the disk space. Finished days now store each
  reading's end beside the next reading's start (they almost always meet) and their
  time steps in a layout zlib packs better: on a real install, 24.6 MB of history
  became 13.4 MB, with every reading unchanged. Existing days are rewritten once at the
  next restart. Less space also means the storage limit trims history later.
- Day summaries are no longer saved to disk. They took about 0.8 MB per day (more than
  the history itself), loading one was slower than rebuilding it, and they did not fit
  their budget on real installs. Existing summary files are removed at the next
  restart, freeing up to 64 MB.
- The saved state is smaller: each radar keeps a count of its classification segments
  instead of the last 500 of them, which only the count was ever shown from (about a
  quarter of the saved device data). The count is no longer capped at 500.
- Bermuda presence sources: choose the target area from a list of your Home
  Assistant areas instead of typing it (areas already saved by name keep working),
  and optionally set a maximum distance. Within the area, the person then only counts
  as present within that distance of the area's scanner, read from Bermuda's own
  Distance sensor for that device; farther away counts as outside the area, and an
  unknown distance gives no label.
- Graphs, Learn and other history reads no longer fail on very busy days. A day of
  more than about 645,000 recorded changes (possible with 18 gates reporting every
  couple of seconds) was too big for the background worker's temporary-file limit
  on Linux, so its graph or Learn job failed. That limit now matches the size of day
  the worker already accepts.
- Newer evidence is kept when a radar's references are full. Each kind of reference
  evidence keeps its newest 24 periods, but newer direct observations could be
  dropped in favour of older room evidence. The oldest periods now go first.
- References now notice label edits on room-mates. A grouped radar's references
  depend on the other radars' labels in its room. Editing one of them now marks the
  room-mates' references out of date too, and a rebuild that was running during the
  edit is redone instead of installing a stale result.
- A gate that goes unavailable no longer carries its last reading into a new
  recording session; it is recorded as missing until it reports again.
- Just after midnight (UTC), the room estimate no longer briefly disagrees with
  itself before the new day starts recording. This also fixes a test that failed
  20-50 minutes after midnight.
- Exports are taken one at a time: another export request while one is running gets
  "busy, retry shortly" instead of queueing without limit.
- Startup checks the recording state handed back by its worker before using it.
- The learning schedule no longer reads time-zone files on Home Assistant's main
  loop.

## 1.29.1 - 2026-10-23

- Refresh today's graphs much faster. A day graph only recharts its newest few minutes
  when it reloads and keeps the rest; a busy radar-day takes about 2 ms of chart work
  instead of about 170 ms, with exactly the same result. Changing the bucket size,
  thinning, Trim or Clear charts the day afresh.
- Send graphs at less than half the size. Each point now carries only what the panel
  draws, so a busy radar-day reply drops from about 650 KB to about 290 KB, with less
  for Home Assistant to check and the browser to read. Home Assistant still checks
  every reply's exact shape.
- Graphs start faster: each chart's worker no longer loads Home Assistant-side
  machinery it never uses (about 0.07 s less per graph on a desktop, more on slower
  hardware). Home Assistant also checks each worker reply about 2.5 times faster.
- Stop Home Assistant freezing when a label changes before a radar's history is
  counted. After a restart or a cleanup, changing the presence label, pausing
  recording, a label timing out or a room label on a lone radar counted all of that
  radar's history on Home Assistant's main loop, about 3 s per week of history. The
  change now applies at once and the label histograms update in the background a
  few seconds later.
- The panel no longer breaks between a HACS update and the Home Assistant restart.
- The panel uses the full width on wide screens.
- ESPHome package: Presence Found Gates and the new Presence Lost Gates list each gate
  over threshold with its value and threshold. These replace the 36 per-gate "at
  Presence Found/Lost" sensors, which can be deleted in HA after reflashing.

The ESPHome package change needs a rebuild and reflash; the firmware has not been
compiled or tested on hardware yet.

Validation: 2,506 workspace tests passed with 96.97% coverage. The browser suite
passed, and the ESPHome package validated and generated C++ for 1 (with and without
overrides), 2, 3 and 12 radar nodes.

## 1.29.0 - 2026-10-23

- Load room graphs faster. A room's radars are now charted together in one background
  job, up to four radars at a time, instead of one job per radar, so each extra radar
  no longer pays for its own job start. The room graph now appears once its radars are
  ready, rather than one line at a time.
- Remember each gate's energy at the moment the radar finds or loses presence. The
  ESPHome package adds 36 Diagnostic sensors per radar, such as `G3 Move at Presence
Found` and `G3 Still at Presence Lost`, holding the raw gate energy from the radar
  frame where presence switched on or off. Home Assistant keeps every snapshot in its
  history.
- Name the gates behind each detection. A new Diagnostic text sensor, `Presence Found
Gates`, lists every gate over its threshold and within Max Move or Max Still
  Distance when presence is found, for example `G3 Move, G4 Move, G4 Still`.
- Show the per-gate threshold numbers as device configuration instead of dashboard
  controls.

The new sensors need the ESPHome package rebuilt and flashed; the firmware change has
not been compiled or tested on hardware yet. Engineering Mode must be on for the
snapshots and the gate list to update.

Validation: 2,470 workspace tests passed with 96.93% coverage (one test that reads the real
clock fails only in the 13 minutes before midnight UTC, before this release too;
it passed when rerun after midnight). The browser suite passed, and the ESPHome package
validated and generated C++ for 1, 2, 3 and 12 radar nodes.

## 1.28.1 - 2026-10-22

- Calculate room and radar graphs about ten times faster. Each graph point is now
  built from whole blocks of stored readings instead of one step per reading per
  gate, so a full-day room graph no longer slows down with every reading recorded.
  Graphs show the same values; a radar that reconnects at the instant it
  disconnected keeps the previous exact calculation.

Validation: 2,478 workspace tests passed with 96.97% coverage. One radar's full
86,400-reading synthetic day charted in 0.23 s instead of 2.33 s on a desktop; new
comparison tests match the previous calculation on random histories with gaps,
unreadable readings, long readings and same-instant reconnects.

## 1.28.0 - 2026-10-22

- A room or zone with exactly one recording radar now trains that radar with its manual
  labels; the radar's own labels still win where both exist, and **Seen by** keeps
  showing what the radar itself saw. That radar is labelled on its room's timeline,
  which lists any labels of its own (saved or live) and can open its editor; View
  radar opens its gate graph.
- Hide a zone that has exactly its room's radars and nothing of its own; the room
  names it, offers **Show**, and carries its Learn controls.
- Presence sources live on rooms and zones. A radar keeps its own sources form only
  outside every group or while it still has sources to move.
- Remove the History month calendar; choose days with the day picker.
- Hide empty results (score headlines, Radar on its own, snapshot outcomes, pattern
  comparison). Recommendations keeps the result picker, Learn/Apply and the outcome,
  with comparison, automatic Apply, timing and gate thresholds in one **Details**.
- Shorten help text to a line or two; the README keeps the detail.
- Disabled controls now say why next to them. Selection grips sit exactly on their
  boundaries at the ends of the day.

Validation: 2,424 workspace tests passed with 96.96% coverage. Desktop/mobile browser
checks passed locally and in the one-CPU Linux HA lab with real startup. With every
section open, the sample panel is 8,737 px tall instead of 14,102 px.

## 1.27.0 - 2026-10-22

- Load graphs in seconds instead of minutes. Graphs and recorded-data reads now run
  in their own low-priority worker, so they no longer wait behind Learn, reference
  or seen-by jobs. Each worker still runs one job at a time under CPU limits; the
  display worker has a smaller 256 MiB memory limit.
- Calculate charts from each gate's stored values directly instead of rebuilding
  every reading, about five times less work per radar-day with identical results.
- Redraw the room graph like the radar graph: every gate of the selected kind for
  each radar on one chart, with line style identifying the radar. G0–G8 buttons
  highlight a gate together with each radar's current threshold. The previous graph
  plotted each radar's strongest gate regardless of thresholds, so gates the radar
  ignores could dominate it.
- Add a **Recorded data** card showing the exact stored readings for each radar and
  day: millisecond UTC times, durations and gate values without averaging or
  rounding, actual file sizes and retained recovery files. Download a complete day
  as CSV with progress and cancellation; no partial file is saved.

Validation: 2,410 workspace tests passed with 96.95% coverage. Desktop/mobile
browser checks passed in the one-CPU Linux HA lab. A room graph over a dense
150,000-row day loaded in 2.4 s while a Learn job ran, with HA HTTP p95 of
24.5 ms. A complete 149,532-row supplied day exported with every value matching
storage exactly.

## 1.26.4 - 2026-10-22

- Preserve the last observed coverage of unchanged signals when flushing, so stable
  zero or 100 readings survive an abrupt restart. Persist unavailable transitions.
- Calculate room signals from simultaneous physical readings before downsampling.
  Preserve true step boundaries, outages, duration-weighted means and peak intervals.
- Share the radar graph's average line and recorded-range shading with room graphs.
  Show paused recording beside the graph. Keep successful radar results visible when
  another fails, publish completed results promptly, and retry only failed requests.
- Capture only the requested portion of mutable chart days. Return one compact
  room signal per radar rather than all gate series. Prioritise visible interactions
  while deferring automatic work in closed sections.
- Use lossless delta timestamps and coverage durations in finished day files, retaining
  readers for the original format. Existing files compact automatically in the protected
  startup transaction, one file at a time; every recorded change is retained.
  Older releases cannot read the new encoding; downgrades require restoring the
  corresponding history backup.
- Use two room columns when the panel has sufficient desktop width, retain a single
  mobile column and keep room, zone and radar cards within their owning cards.

Validation: 2,325 workspace tests passed, followed by 48 focused storage checks
including three additional malformed-file cases; combined coverage was 97.07%.
Desktop/mobile browser checks and real HA state-event acquisition through flush,
restart and chart retrieval passed in the one-CPU, 1,536 MiB lab. The protected
150,000-row workload retained every row; HA HTTP p95 was 21.650 ms (maximum
237.151 ms). All 122 supplied finished days round-tripped exactly, shrinking
from 24,287,325 to 14,621,437 bytes without removing any recorded change.

## 1.26.3 - 2026-10-21

- Fix normal multi-gate charts failing the worker result limit. Use bounded,
  compressed chart transport while preserving the full signal detail and gaps.
- Capture only the requested chart days instead of all retained history.
- Keep slow room graph requests alive across polling. Failed requests wait for an
  explicit refresh, retain any previous graph, and no longer report missing history.
- Populate room presence time fields by default and reset them when changing days.
- Replace floating History and Recommendations shortcuts with collapsible section
  headers beside their content. Replace the detached device triangle with a labelled
  disclosure immediately above the details it opens.
- Reduce oversized text and prevent wide graphs from enlarging their axis labels.
  Keep the room, zone and radar card hierarchy on desktop and mobile.

Validation: the full workspace Python suite passed 2,283 tests, followed by the
26 focused chart tests including two added transport boundary tests; combined
coverage was 97.05%. Desktop/mobile browser regressions passed in the constrained
Linux HA lab (one CPU, 1,536 MiB). A protected chart worker returned all 18 gates
and 3,636 points during the production job probe; HA HTTP p95 was 15.477 ms and
maximum 47.145 ms. Formatting, complexity, package, Bandit and offline workflow
security checks passed.

## 1.26.2 - 2026-10-21

- Stop rejecting valid history because of its size. Learning, references, charts and
  Seen-by no longer refuse a day above 131,072 rows or 4,096 guess runs, more than
  16 radars or 512 days, or more than 512 MiB of history files. Each decoded day is
  instead bounded by its actual memory (128 MiB) inside the unchanged mandatory limits.
- The resident day cache evicts or bypasses an oversized day instead of failing a job.
  Job day metadata is spooled to a private on-disk index rather than held in memory.
- Manual learning and other interactive jobs wait for a worker turn instead of
  failing when the worker is busy.
- Flushes write bounded prefixes of a large backlog and keep the rest pending for
  the next turn, preserving Clear generations and publication rollback.
- Storage transactions no longer refuse histories above 256 MiB or 8,192 files.
  Finished day and summary files are hard-linked into the private clone (with a
  copy fallback); only live logs are copied, and the refusal is now free disk space.
- Remove repeated characterisation runs and an obsolete source-text test.

Validation: the released suite passed 2,230 tests with 97.07% coverage; the workspace
suite passed with 97.06% coverage in constrained Home Assistant (one CPU, 1,536 MiB). Startup recovered 220,000 rows and 44,000 guess runs exactly
(HA p95 12.491 ms); the production worker probe answered 232 requests (p95 15.314 ms);
a protected child learned 86,400 rows in 5.071 CPU seconds. Browser regressions passed.
Jobs that exceed the 120-second CPU limit still fail; resumable work is not yet added.

## 1.26.1 - 2026-10-21

- Recover dense current-day history without rejecting normal per-second automatic
  guesses or multiple changes per second at startup.
- Apply coherent aggregate raw-buffer and estimated restored-memory budgets to
  startup, day rollover and storage maintenance. Keep the flush JSON limit separate.
- Allow storage children to write raw handoff files up to 64 MiB; retain the
  512 MiB address-space ceiling, 120-second CPU ceiling and lowest scheduling priority.
  Numerical children retain their 16 MiB file ceiling.
- Report actual counts and limits when a startup handoff cannot fit its budgets.

Validation: the full workspace Python suite passed with 97.07% coverage in constrained Home
Assistant. A real protected worker recovered 220,000 rows and 44,000 automatic
guess runs, then preserved the history exactly through append, flush and another
restart. HA answered 386 requests during this probe (p95 11.673 ms, maximum
32.072 ms); child peak RSS was 144,072 KiB. Further numerical optimizations remain
investigation-only.

## 1.26.0 - 2026-10-20

- Start every collapsible room, zone, device section and nested settings/help panel
  closed, with a short contents description on its heading. User choices persist
  during snapshot refreshes.
- Keep rooms, their zones and their radars inside nested cards, with consistent
  controls and layouts for desktop and narrow mobile screens.
- Add room signal graphs beside presence labelling, with day and signal controls,
  range selection and direct links to each radar's history.
- Put room assessment and configuration behind a labelled disclosure; add radar
  shortcuts for history and recommendations and reduce repeated explanations.
- Size individual radar plots, axis labels and touch-selection coordinates for
  each card's available width, including nested cards on mobile screens.
- Give live interaction the next available worker turn ahead of background jobs.
  Background learning, attribution and periodic storage work wait and resume;
  active operations keep ownership until their cleanup completes.
- Bound and coalesce chart requests, wait for worker admission, retry transient
  chart saturation and return useful WebSocket errors when admission is unavailable.
- Retain subprocess resource limits and low priority; numerical work stays outside
  Home Assistant's event loop.

Validation: the full Python suite passed with 97.06% coverage in constrained Home
Assistant. Production worker/recovery and dense legacy-history probes passed.
Full Linux browser regressions passed, including populated room graphs and
room/zone/radar containment at 320, 390, 768 and 1440 pixels.

## 1.25.1 - 2026-10-20

Fix regressions observed after the worker-isolation update.

- Remove history-directory scans from Home Assistant snapshots using a date
  inventory maintained by startup and storage publication.
- Accept dense legacy float history with bounded per-day decoding and a resident
  LRU, instead of treating all retained days as simultaneous memory usage.
- Restore derived-result reuse within each worker and account for physical day
  arrays retained by the summary cache.
- Save learned tuples and numeric mapping keys using HA-compatible JSON values,
  retaining strict worker protocol validation and source budgets.
- Wait for bounded worker admission for background Seen-by/reference refreshes,
  avoiding empty cached attribution caused by queue saturation.
- Dispatch scheduled learning only within 15 minutes of its configured start;
  restarting or enabling it later does not trigger a missed overnight run.
- Report CPU-budget exhaustion before the existing 120-second hard ceiling.
  The 512-MiB address-space limit and low process priority remain in place.
- Include parent-observed CPU/memory, wall time, shared OOM-counter changes,
  installed limits, operation/input counts and child milestones in worker failure
  diagnostics, including abrupt SIGKILL exits.

Validation: 2,204 tests passed with 97.04% coverage in constrained Home Assistant;
full browser regressions, dense legacy learning and live HTTP probes passed.

## 1.25.0 - 2026-10-20

Substantial performance and safety update. The existing HACS installation and
configuration remain supported; no separate app or manual dependency is needed.

- Run numerical learning, comparisons, room analysis, reference rebuilding,
  history recounts, charts and exports in bounded, low-priority subprocesses.
- Isolate heavy storage recovery, conversion, encoding, compression and trimming.
  Move commit and Clear filesystem work off Home Assistant's event loop.
- Preserve recordings and reject stale work across concurrent edits, cancellation,
  Clear, shutdown and worker failures. Retain pending saves when workers are busy.
- Report and record whole-percentage gate energies for package and non-package
  devices, while retaining compatibility with older fractional recordings.
- Reduce fitting overhead with direct byte columns, indexed collection and bounded
  cache retention. No NumPy dependency is added.

Workers require the mandatory Linux resource controls available in the tested
Home Assistant Container environment. Unsupported controls and oversized jobs
are refused rather than silently executed inside Home Assistant.

Validation: 2,155 tests passed with 97.02% coverage in constrained Home Assistant;
browser regressions and real learning/storage responsiveness checks passed.
The test VM uses Alpine Linux and official Home Assistant Container, not HAOS
or ARM emulation. Further timestamp, batching and compiled-kernel experiments
belong to the next iteration.
