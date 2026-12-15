# Data dictionary (release 3.1)

All files are UTF-8. Times are local (Europe/Istanbul). Coordinates are WGS84. Geohash cells use the standard
base-32 geohash: precision 6 is about 1.2 × 0.6 km, precision 7 about 150 × 150 m in Istanbul.

# Open tier (`data/`, CC BY 4.0)

## `trips.csv` — one row per trip

| Column | Type | Description |
|---|---|---|
| `trip_id` | string | random identifier (keyed hash); not linkable to a vehicle; the same as in the trajectory tier |
| `operator` | string | operator code `O01`..`O23`; random order |
| `line` | string | line code `L001`..`L111`; random order |
| `date` | string | local date of the (shifted) start |
| `day_type` | string | `weekday`, `saturday` or `sunday` |
| `start_hour` | int | hour of the (shifted) start, 0–23 |
| `duration_min` | int | minutes from the line engine's *Started* to its *Completed* event, rounded |
| `length_km` | float | path length over the fixes before de-identification, 0.1 km |
| `n_checkpoints` | int | number of checkpoints that define the line |
| `n_subtrips` | int | completed trips of the same vehicle that overlap this trip |
| `sampling_regime` | string | `5s`, `10s` or `15s`, inferred from the median interval of the released fixes (thresholds 7.5 and 12.5 s); agrees with the tracker's configured regime for 97.4% of the trips |
| `n_short_stops` | int | stops of up to 120 s with the ignition on, found in the released fixes by the detector of `istminibus.stops` |
| `stopped_min` | float | total duration of these stops, minutes |

## `subtrips.csv`

The engine can complete several overlapping trips for one physical run. The longest is the main trip; the others
are listed here: `parent_trip_id`, `line` (`L_other` if the line is not released), `length_km`, `duration_min`.

## `speed_cells.csv` — geohash-6 cell × day type × hour

Speeds implied by consecutive fixes of the trajectory tier (distance over time between two fixes of one trip at most
60 s apart, below 130 km/h), assigned to the cell and local hour of the later fix. **Standing is included**, so cells
at terminals have low medians.

| Column | Description |
|---|---|
| `cell`, `day_type`, `hour` | geohash-6 cell, day type, local hour |
| `n_obs`, `n_trips` | segment speeds and distinct trips |
| `v_median_kmh`, `v_p85_kmh` | median and 85th percentile of the segment speeds |
| `share_below_5kmh` | share of segment speeds below 5 km/h |

Rows to which fewer than five vehicles contribute are not released (16% of the rows, 0.6% of the observations).

## `stop_cells.csv` — geohash-7 cell × day type × hour

Short stops (up to 120 s, ignition on) at their median position and the local hour of their start:
`cell`, `day_type`, `hour`, `n_stops`, `n_trips`, `median_duration_s`. Rows to which fewer than five vehicles
contribute are not released (49% of the rows, 4.8% of the stops).

## `lines.csv`, `checkpoints.csv`

`lines.csv`: `line`, `operator`, `n_trips`, `n_vehicles` (distinct vehicles on the line in the month),
`median_length_km`, `median_duration_min`. `checkpoints.csv`: `checkpoint_id`, `operator`, `lat`, `lon`,
`radius_m`; the circles through which the line engine recognises trips. The assignment of circles to lines is not released.

## `BUILD.json`

Settings and counts of `build/build_open_tier.py`.

# Trajectory tier (controlled access, see `ACCESS.md`)

## `trips.parquet`, `trips.csv`

As in the open tier, but with `start_time` (ISO 8601 with offset; shifted per trip by a uniform offset within ±300 s
and floored to the minute), `duration_s`, `length_km` (m precision) and `n_fixes`, and without the derived columns.

## `fixes/fixes_Oxx.parquet` — one row per GNSS fix, sorted by `trip_id`, `t_s`

| Column | Type | Description |
|---|---|---|
| `trip_id` | string | trip of the fix |
| `t_s` | int32 | seconds since the trip's *Started* event, **rounded to a 5 s grid**; fixes that fell on the same grid time were merged (the first is kept) |
| `lat`, `lon` | float64 | position, rounded to 1e-5 degree (about 1 m) |
| `speed_kmh` | float32 | tracker speed, integer km/h (knot trackers converted). **Empty below 5 km/h for every tracker**, and empty whenever the tracker sent no speed; treat an empty speed as "slow or stopped", not as missing |
| `ignition` | bool | ignition state reported with the fix |

Trackers send extra fixes on heading changes and after a set distance besides their timer, so intervals are irregular
and fixes cluster at turns. The heading is not released.

## Caveats for both tiers

- **Stop rates depend on the reporting interval.** Compare within a regime and as relative changes. The
  de-identification removed low-stopping trips of 15 s trackers, so their released stop rates are too high for all
  15 s trips; and 15 s trips come from five operators and 27 lines, so differences between regimes are confounded
  with lines and operators.
- **No vehicle identifier.** Trips of one vehicle are not linked.

## What was removed

Fixes outside completed trips; vehicle, device, plate and driver identifiers; operator and line names; the heading;
speeds below 5 km/h; lines with fewer than three vehicles in the month; line-days with fewer than three vehicles; trips
of device groups with fewer than five vehicles; trips whose device signature is shared by fewer than five vehicles. In
the open tier also positions, minute-level times and cells of fewer than five vehicles.
