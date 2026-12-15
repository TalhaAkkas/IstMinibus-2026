# IstMinibus-2026 — open tier (release 3.1)

Derived products of the de-identified trajectories of 153,487 completed minibus line trips (108 lines, 22 operators,
Istanbul, September 2026). Licence: CC BY 4.0 (`LICENSE.md`).

| File | Rows | Content |
|---|---|---|
| `trips.csv` | 153,487 | codes, date, day type, start hour, minutes, km, checkpoints, sub-trips, inferred sampling regime, short stops, stopped minutes |
| `subtrips.csv` | 73,725 | overlapping completed trips: parent trip, line, km, minutes |
| `speed_cells.csv` | 18,960 | geohash-6 cell × day type × hour: speed quantiles, share below 5 km/h, observations, trips |
| `stop_cells.csv` | 59,833 | geohash-7 cell × day type × hour: short stops, trips, median duration |
| `lines.csv` | 108 | trips, vehicles, median length and duration per line |
| `checkpoints.csv` | 345 | checkpoint circles of the line engine |
| `BUILD.json` | — | settings and counts of the build |

Field definitions: `../docs/DATA_DICTIONARY.md`. De-identification and risk: `../docs/ANONYMISATION.md`.
The trajectories (GNSS fixes) of the same trips are shared under a data use agreement: `../docs/ACCESS.md`.

Please cite the data set and the article (see `../CITATION.cff`). Please do not attempt to re-identify vehicles,
drivers or operators; this is a request, not a condition of the licence.
