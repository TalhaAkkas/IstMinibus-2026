# IstMinibus-2026: De-identified GNSS Trips of Istanbul's Hail-and-Ride Minibuses

Data and code of **IstMinibus-2026: De-identified GNSS Trips of Istanbul's Hail-and-Ride Minibuses** (short name: IstMinibus-2026):
153,487 completed line trips on 108 lines of 22 operators, recorded in September 2026 by the mandated fleet trackers of
Istanbul's minibuses (release 3.1).

The release has **two tiers**:

| Tier | Where | Licence | Content |
|---|---|---|---|
| **Open** | `data/` of this repository; archived in Zenodo (version 3.1.0) | CC BY 4.0 | trip records (date, start hour, minutes, km, stops), sub-trips, lines, checkpoints, speeds and stops aggregated to cells, day types and hours |
| **Controlled** | restricted Zenodo record, on request | data use agreement (`docs/ACCESS.md`) | the de-identified trajectories: 38.1 million GNSS fixes of the same trips, start times to the minute |

Why two tiers: attacks with ground truth showed that single trajectories still let a well-informed adversary recognise
many vehicles across days, and that suppressing the most exposed vehicles does not remove this risk
(`docs/ANONYMISATION.md`). The trajectories are therefore shared only with researchers who accept the agreement.

- **Article**: M. T. Büyükakkaşlar, *IstMinibus-2026: De-identified GNSS Trips of Istanbul's Hail-and-Ride Minibuses*, submitted to
  *European Transport Research Review*, 2026. <!-- TODO: update on acceptance -->
- **Code licence**: MIT (`LICENSE`)

| Folder | Content |
|---|---|
| `data/` | open tier (15 MB): `trips.csv`, `subtrips.csv`, `speed_cells.csv`, `stop_cells.csv`, `lines.csv`, `checkpoints.csv` |
| `istminibus/` | small library: loading the trajectory tier, stop extraction, down-sampling experiment, hidden-stop test |
| `examples/` | `05_open_tier.py` runs on the open tier; `01`–`04` need the trajectory tier |
| `build/` | the scripts that built and de-identified the release and measured its risk |
| `docs/` | data dictionary, de-identification and risk, access and data use agreement |
| `tests/` | synthetic checks of the stop detector |

## Quick start (open tier)

```bash
git clone https://github.com/TalhaAkkas/IstMinibus-2026.git
cd IstMinibus-2026
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python examples/05_open_tier.py data
```

```python
import pandas as pd
trips = pd.read_csv("data/trips.csv")            # one row per trip
speed = pd.read_csv("data/speed_cells.csv")      # geohash-6 cell x day type x hour
stops = pd.read_csv("data/stop_cells.csv")       # geohash-7 cell x day type x hour
```

## The open tier in brief

| File | Rows | Content |
|---|---|---|
| `trips.csv` | 153,487 | operator and line codes, date, day type, start hour, minutes, km, checkpoints, sub-trips, inferred sampling regime, short stops, stopped minutes |
| `subtrips.csv` | 73,725 | overlapping completed trips: parent trip, line, km, minutes |
| `speed_cells.csv` | 18,960 | geohash-6 cell × day type × hour: observations, trips, median and 85th-percentile speed, share below 5 km/h |
| `stop_cells.csv` | 59,833 | geohash-7 cell × day type × hour: short stops, trips, median duration |
| `lines.csv` | 108 | trips, vehicles, median length and duration per line |
| `checkpoints.csv` | 345 | checkpoint circles of the line engine |

Cells are released only if at least five vehicles contribute to them (16% of the speed cells with 0.6% of the
observations, and 49% of the stop cells with 4.8% of the stops, are suppressed).

Three properties of the data matter for every analysis (details in `docs/DATA_DICTIONARY.md`):

1. **No vehicle identifier.** Trips of one vehicle are not linked. Vehicle-level statistics are not possible.
2. **Coarse times.** The open tier gives the hour of a trip's start only; headways and departures cannot be studied.
3. **Trackers differ.** The reporting interval (5, 10 or 15 s) changes which stops can be seen, and the
   de-identification removed low-stopping trips of 15 s trackers. Compare stop rates within a regime and as relative changes.

## Expected output

`examples/05_open_tier.py data` (open tier):

| Inferred regime | Trips | Short stops per km |
|---|---|---|
| 5 s | 55,614 | 3.33 |
| 10 s | 70,125 | 2.01 |
| 15 s | 27,748 | 2.05 |

The same figures result from `examples/02_stops_per_trip.py` on the trajectory tier. The 15 s figure is lower
than the 2.31 of Table 4 of the article because 2,252 trips of 10 s trackers with irregular reporting are inferred as 15 s.

Examples `03` (down-sampling recall: 44.0% of the 5 s stops remain at 15 s) and `04` (hidden-stop test: 71.2%
precision and 43.8% recall at ρ below 0.6) need the trajectory tier; see the article and `docs/ANONYMISATION.md`.

## Trajectory tier

Request access through the restricted Zenodo record (the DOI is given in the article and in `CITATION.cff`
once assigned) and accept the data use agreement in `docs/ACCESS.md`. The library and examples `01`–`04` then run on
the unpacked folder: `python examples/01_quickstart.py /path/to/trajectories`.

## De-identification and responsible use

See `docs/ANONYMISATION.md` for the rules and the risk of both tiers under the evaluated attacks. The open tier is licensed
CC BY 4.0, which does not allow additional conditions; please nevertheless do not attempt to re-identify vehicles,
drivers or operators. Two earlier versions, which published the trajectories openly, were withdrawn.

## Citation

Please cite the data set and the article (see `CITATION.cff`).

## Contact

Muhammet Talha Büyükakkaşlar — İstanbul Ticaret University and Mamtaş Bilişim A.Ş. — talhakkas@gmail.com
