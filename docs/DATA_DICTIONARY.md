# Data dictionary

All files are UTF-8. Parquet files are compressed with Zstandard. Coordinates are WGS84.

## trips (`trips.parquet`, `trips.csv`) — one row per trip

| Column | Type | Description |
|---|---|---|
| `trip_id` | string | random identifier (keyed hash); not linkable to a vehicle |
| `operator` | string | operator code `O01`..`O23`; random order |
| `line` | string | line code `L001`..`L111`; random order |
| `start_time` | string | local start time (Europe/Istanbul, ISO 8601 with offset), **shifted per trip by a random offset within ±300 s and floored to the minute** |
| `day_type` | string | `weekday`, `saturday` or `sunday` (from the shifted start time) |
| `duration_s` | int | seconds from the line engine's *Started* to its *Completed* event |
| `length_km` | float | path length over the released fixes |
| `n_fixes` | int | number of fixes of the trip |
| `n_checkpoints` | int | number of checkpoints that define the line |
| `sampling_regime` | string | class of the tracker's median reporting interval: `5s`, `10s`, `15s` |
| `reporting_profile` | string | `continuous` (reports around the clock) or `ignition-gated` |
| `n_subtrips` | int | completed trips of the same vehicle that overlap this trip |

## fixes (`fixes/fixes_Oxx.parquet`) — one row per GNSS fix, sorted by `trip_id`, `t_s`

| Column | Type | Description |
|---|---|---|
| `trip_id` | string | trip of the fix |
| `t_s` | int32 | seconds since the trip's *Started* event; exact, not shifted |
| `lat`, `lon` | float64 | position, rounded to 1e-5 degree (about 1 m) |
| `speed_kmh` | float32 | tracker speed in km/h. Trackers that report knots were converted. **Empty when the tracker did not send a speed**: most firmware omits zero speeds, some omit speeds below about 9 km/h |
| `heading_deg` | float32 | heading reported by the tracker; may be empty |
| `ignition` | bool | ignition state reported with the fix |

Besides their timer, trackers send extra fixes on heading changes and after a set distance, so intervals
are irregular and fixes cluster at turns.

## lines (`lines.csv`)

`line`, `operator`, `n_trips`, `n_vehicles` (distinct vehicles on the line in the month), `median_length_km`,
`median_duration_min`, `n_checkpoints`.

## checkpoints (`checkpoints.csv`)

`checkpoint_id`, `operator`, `lat`, `lon`, `radius_m`. The line engine recognises a trip when a vehicle passes
the ordered checkpoint circles of a line. Only circles touched by at least one released fix are listed. The
assignment of circles to lines is not released.

## subtrips (`subtrips.csv`)

The engine can complete several overlapping trips for one physical run. The longest is the main trip and
carries the fixes; the others are listed here. `parent_trip_id`, `line` (`L_other` if the line is not
released), `start_s`, `end_s` (seconds relative to the parent's start; may lie outside the parent), `length_km`.

## SUMMARY.json and linkage_risk.json

`SUMMARY.json` gives the counts at every filtering step and the number of vehicles whose speeds were
converted from knots. `linkage_risk.json` gives, for every tested time shift `J_s` and matching radius `R_m`,
the outcome of the linkage attacks `nearest`, `fifo` and `single_candidate`: `precision`, `recall`,
`share_trips_linked`, chain-length statistics and candidate counts. See `docs/ANONYMISATION.md`.

## What was removed

Fixes outside completed trips; vehicle, device, plate and driver identifiers; operator and line names; lines
with fewer than three vehicles in the month; line-days with fewer than three vehicles.
