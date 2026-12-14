# Data dictionary (release 3)

All files are UTF-8. Parquet files are compressed with Zstandard. Coordinates are WGS84. Times are local
(Europe/Istanbul).

## trips (`trips.parquet`, `trips.csv`) — one row per trip

| Column | Type | Description |
|---|---|---|
| `trip_id` | string | random identifier (keyed hash); not linkable to a vehicle |
| `operator` | string | operator code `O01`..`O23`; random order |
| `line` | string | line code `L001`..`L111`; random order |
| `start_time` | string | local start time (ISO 8601 with offset), **shifted per trip by a random offset within ±300 s and floored to the minute** |
| `day_type` | string | `weekday`, `saturday` or `sunday` (from the shifted start time) |
| `duration_s` | int | seconds from the line engine's *Started* to its *Completed* event |
| `length_km` | float | path length over the fixes of the trip before de-identification |
| `n_fixes` | int | number of released fixes of the trip |
| `n_checkpoints` | int | number of checkpoints that define the line |
| `n_subtrips` | int | completed trips of the same vehicle that overlap this trip |

The tracker's sampling regime (5, 10 or 15 s) is not a field; infer it from the spacing of the fixes
(`istminibus.trip_sampling`).

## fixes (`fixes/fixes_Oxx.parquet`) — one row per GNSS fix, sorted by `trip_id`, `t_s`

| Column | Type | Description |
|---|---|---|
| `trip_id` | string | trip of the fix |
| `t_s` | int32 | seconds since the trip's *Started* event, **rounded to a 5 s grid**; fixes that fell on the same grid time were merged (the first is kept) |
| `lat`, `lon` | float64 | position, rounded to 1e-5 degree (about 1 m) |
| `speed_kmh` | float32 | tracker speed, integer km/h (knot trackers converted). **Empty below 5 km/h for every tracker**, and empty whenever the tracker sent no speed; treat an empty speed as "slow or stopped", not as missing |
| `ignition` | bool | ignition state reported with the fix |

Trackers send extra fixes on heading changes and after a set distance besides their timer, so intervals
are irregular and fixes cluster at turns. The heading is not released (derive it from the positions).

## lines (`lines.csv`)

`line`, `operator`, `n_trips`, `n_vehicles` (distinct vehicles on the line in the month), `median_length_km`,
`median_duration_min`.

## checkpoints (`checkpoints.csv`)

`checkpoint_id`, `operator`, `lat`, `lon`, `radius_m`. The line engine recognises a trip when a vehicle passes
the ordered checkpoint circles of a line. Only circles of operators with released trips are listed. The
assignment of circles to lines is not released.

## subtrips (`subtrips.csv`)

The engine can complete several overlapping trips for one physical run. The longest is the main trip and
carries the fixes; the others are listed here. `parent_trip_id`, `line` (`L_other` if the line is not
released), `start_s`, `end_s` (seconds relative to the parent's start; may lie outside the parent), `length_km`.

## HARDENING.json and linkage_risk.json

`HARDENING.json` gives the settings and counts of the de-identification step. `linkage_risk.json` gives, for
matching radii of 250, 1000 and 2500 m and time shifts of 0 and 300 s, the outcome of the terminal-queue
chaining attack on the released trips. See `docs/ANONYMISATION.md`.

## What was removed

Fixes outside completed trips; vehicle, device, plate and driver identifiers; operator and line names; the
heading; speeds below 5 km/h; lines with fewer than three vehicles in the month; line-days with fewer than
three vehicles; trips of device groups (operator × line × regime × profile, and operator × regime × profile)
with fewer than five vehicles; trips whose device signature is shared by fewer than five vehicles.
