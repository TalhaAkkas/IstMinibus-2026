# IstMinibus-2026: De-identified GNSS Trips of Istanbul's Hail-and-Ride Minibuses

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25194944.svg)](https://doi.org/10.5281/zenodo.25194944)

Data and code of **IstMinibus-2026: De-identified GNSS Trips of Istanbul's Hail-and-Ride Minibuses** (short name: IstMinibus-2026), an open data set of
153,487 completed line trips (38.1 million GNSS fixes, 108 lines, 22 operators; release 3) recorded in September 2026 by
the mandated fleet trackers of Istanbul's minibuses.

- **Data**: in `data/` of this repository (CC BY 4.0, see `data/LICENSE.md`); archived in Zenodo, https://doi.org/10.5281/zenodo.25194944 (version 2.0.1).
- **Article**: M. T. Büyükakkaşlar, *IstMinibus-2026: De-identified GNSS Trips of Istanbul's Hail-and-Ride Minibuses*, submitted to
  *European Transport Research Review*, 2026. <!-- TODO: update on acceptance -->
- **Code licence**: MIT (`LICENSE`)

The repository contains

| Folder | Content |
|---|---|
| `data/` | the data set, release 3: trips, fixes (one Parquet file per operator), sub-trips, lines, checkpoints, chaining risk (185 MB) |
| `istminibus/` | small library: loading the tables, stop extraction, down-sampling experiment, hidden-stop test |
| `examples/` | four scripts that reproduce trip-level results of the article from the public data |
| `build/` | the scripts that built the data set from the private archive (release 1) and hardened it (releases 2 and 3), including the risk assessments |
| `docs/` | data dictionary, de-identification rules and measured residual risk |
| `tests/` | synthetic checks of the stop detector |

Cloning the repository downloads the data (185 MB). No file is larger than 25 MB, so Git LFS is not needed.

## Quick start

```bash
git clone https://github.com/TalhaAkkas/IstMinibus-2026.git
cd IstMinibus-2026
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python tests/test_stops.py
python examples/01_quickstart.py data
```

```python
import istminibus as im

root = "data"
trips = im.load_trips(root)                       # one row per trip
fixes = im.load_fixes(root, "O01")                # fixes of one operator
stops = im.detect_stops(im.derive(fixes))         # stop extraction of the article
```

The fix table has 38 million rows. The examples therefore work operator by operator
(`im.iter_fixes`) and sum counts; each runs in well under a minute on a laptop.

## The data in brief

| Table | Rows | Content |
|---|---|---|
| `trips.parquet` / `.csv` | 153,487 | codes, shifted start time, day type, duration, length |
| `fixes/fixes_Oxx.parquet` | 38,078,386 | seconds since trip start (5 s grid), position, speed, ignition |
| `subtrips.csv` | 73,725 | overlapping completed trips as intervals of their main trip |
| `lines.csv` | 108 | trips, vehicles, median length and duration per line |
| `checkpoints.csv` | 345 | checkpoint circles of the line engine touched by released fixes |

Three properties of the data matter for every analysis (details in `docs/DATA_DICTIONARY.md`):

1. **No vehicle identifier.** Trips of one vehicle are not linked. Vehicle-level statistics are not possible.
2. **Empty speeds are not missing data.** Most trackers do not send a speed at standstill, and some omit
   speeds below about 9 km/h. Treat an empty `speed_kmh` as "slow or stopped" and decide with the positions.
3. **Trackers differ.** The reporting interval (5 s, 10 s, 15 s) changes what can be detected. It is not a field;
   infer it with `im.trip_sampling(root)` and compare like with like.

## Examples and expected output

Numbers below were produced with release 3 and this code. The sampling regime is inferred from the spacing of the fixes.

`examples/02_stops_per_trip.py` — short stops (up to 120 s, ignition on) per trip:

| Inferred regime | Trips | Stops per km | Median stops per trip |
|---|---|---|---|
| 5 s | 55,614 | 3.33 | 25 |
| 10 s | 70,125 | 2.01 | 13 |
| 15 s | 27,748 | 2.05 | 11 |

All trips: median 16 short stops, one every 396 m.

`examples/03_downsampling_recall.py` — recall (%) of the stops visible at 5 s after thinning
(54,233 trips with regular 5 s reporting, 11 operators; 1,442,327 reference stops):

| Interval | <10 s | 10-20 s | 20-30 s | 30-60 s | 60-120 s | all ≤120 s |
|---|---|---|---|---|---|---|
| 10 s | 6.8 | 71.0 | 97.2 | 99.7 | 100.0 | 62.1 |
| 15 s | 4.4 | 30.3 | 92.6 | 99.0 | 100.0 | 44.0 |
| 30 s | 3.3 | 7.9 | 32.0 | 87.0 | 99.7 | 25.4 |
| 60 s | 2.6 | 5.1 | 12.6 | 32.8 | 90.3 | 14.2 |

`examples/04_hidden_stops.py` — hidden-stop test validated on 5 s tracks thinned to 15 s
(3,379,088 pairs with both ends moving, 8.3% with a stop in between):

| ρ below | Precision (%) | Recall (%) |
|---|---|---|
| 0.5 | 82.3 | 22.8 |
| 0.6 | 71.2 | 43.8 |
| 0.7 | 59.6 | 63.7 |

Applied to the 15 s trackers: 1,844,604 pairs with both ends moving, 5.1% flagged as hidden stops.
On the continuous vehicle tracks of the whole fleet the article's supplement reports 75.1% precision and 50.2% recall at ρ below 0.6.

### Why these differ from the article

The article analyses continuous vehicle tracks; the public data contain completed trips only, cut at the
trip boundaries, and the release rounds fix times to a 5 s grid, blanks speeds below 5 km/h and leaves the regime to be inferred from the fixes.
Stops per kilometre and recall after thinning are close to the article's values. The hidden-stop test
loses recall (43.8% against 50.2% at ρ below 0.6), because the 5 s time grid blurs the intervals the test
relies on; precision is almost unchanged (71.2% against 75.1%). Do not expect vehicle-hours, ignition-off stops, the congestion
index or any vehicle-level figure to be reproducible from the public data.

## De-identification and responsible use

The release removes vehicle identity rather than location and is de-identified, not anonymous; see
`docs/ANONYMISATION.md` for the rules, the measured chaining and fingerprinting risk and what remains possible. Please do not attempt to re-identify vehicles, drivers or
operators.

## Citation

Please cite the data set and the article (see `CITATION.cff`).

## Contact

Muhammet Talha Büyükakkaşlar — İstanbul Ticaret University and Mamtaş Bilişim A.Ş. — talhakkas@gmail.com
