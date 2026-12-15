# How the data set was built

`build_open_dataset.py` produced every published file. It reads the **private** tracking archive, so it
cannot be re-run from the public data. It is published so that the anonymisation and the linkage-risk
assessment can be inspected line by line and reused for other fleets.

```
python build/build_open_dataset.py --root <private input> --out <output folder> \
       --min-vehicles-line 3 --min-vehicles-line-day 3 --jitter 300
```

`<output folder>/release/` holds the published files. `<output folder>/private/` holds the secret key
(`salt.txt`), the trip-to-vehicle mapping and the detailed linkage table; it must never be published.
Running the script again with the same `salt.txt` reproduces the same trip identifiers, codes and shifts.

## Private input

One folder per operator, named `<cluster>_<operator id>`, written by the fleet platform's export and the
preprocessing of the article. Column names are those of the platform (Turkish).

| File | Columns used | Meaning |
|---|---|---|
| `konum.parquet` | `imei`, `eventTime` (ms), `latitude`, `longitude`, `speed`, `heading`, `kontak`, `hiz_birim` | fixes; `imei` is the vehicle key, `kontak` the ignition state, `hiz_birim` the speed unit of the firmware (km/h or knots) |
| `tam_sefer.parquet` | `imei`, `hat_ad`, `sid`, `t0`, `t1` (ms), `km`, `dk`, `n_kontrol` | completed trips (*Started* to *Completed*) of at least 1 km and 3 min; `hat_ad` line name, `n_kontrol` checkpoints of the line |
| `ozet/sefer_ana.parquet` | `sid`, `ana`, `ust_sid` | overlap rule: `ana` marks the main (longest) trip of a set of overlapping trips, `ust_sid` its identifier |
| `profil.parquet` | `imei`, `dt_medyan`, `profil` | median reporting interval and reporting profile of each tracker |
| `daire.parquet` | `lat`, `lon`, `radius_m`, `company`, `deleted` | checkpoint circles of the line engine |

## Linkage-risk assessment

After the tables are written, the script attacks its own output. The true successor of a trip (the next
released trip of the same vehicle within 60 min) is known from the private data. The adversary uses only
released information: last and first fix of every trip, shifted times, operator code and sampling regime.

- `nearest`: of the trips that start within `R` metres of a trip's last fix, pick the one closest in time.
- `fifo`: terminal queue; trip ends are processed in time order and each takes the earliest candidate not yet assigned.
- `single_candidate`: exactly one candidate exists and it is the true successor (strategy-free lower bound).

Each setting (`R` of 250, 1000, 2500 m; shift `J` of 0 to 600 s) reports precision, recall, the share of all
trips whose successor is found, and the length of the chains that correct links form.
`print_paper_values.py` prints the numbers quoted in the article from `SUMMARY.json` and `linkage_risk.json`.

## Release 3 (published)

`harden_release.py` turns the output of `build_open_dataset.py` into the published release. It also needs the
private files, because the rules count vehicles.

```
# 1. harmonise device behaviour, group rule (k = 5)
python build/harden_release.py --release <out>/release --private <out>/private --out <tmp> --speed-floor 5 --drop-heading
# 2. compute device features of <tmp> and list the trips of device signatures shared by fewer than 5 vehicles
#    (build/r12a_parmak_izi_ozellik.py, then build/r14_imza_eleme.py; comments are in Turkish)
# 3. rebuild without those trips
python build/harden_release.py --release <out>/release --private <out>/private --out <release3> \
       --speed-floor 5 --drop-heading --exclude <private>/v3_exclude_signature_k5.txt
```

The script re-runs the chaining attack on the kept trips and writes `linkage_risk.json` and `HARDENING.json`.
The fingerprint attacks (`build/r12b_parmak_izi.py`) and the combined and multi-seed chaining attacks
(`build/r15_birlesik_saldiri.py`) need the private trip-to-vehicle mapping as ground truth; their results are in
`docs/ANONYMISATION.md`.

## Release 3.1: two tiers

Release 3.1 keeps the trajectories of release 3 but shares them only under a data use agreement, and publishes
derived products openly.

```
python build/build_open_tier.py <release_3 folder> <private folder> <work folder> <out folder> 5
```

writes `trips.csv`, `subtrips.csv`, `speed_cells.csv` and `stop_cells.csv` (cells of at least five vehicles; the
private trip-to-vehicle mapping is used only for this count) and copies `lines.csv` and `checkpoints.csv`. It needs
`duckdb` for the cell aggregation.

Risk and validation scripts of release 3.1:

| Script | What it measures |
|---|---|
| `r19_arac_eleme_senaryo.py` | matching attack after suppressing the most exposed vehicles (12, 44, their matched trips, repeated suppression); vehicle- and operator-cluster bootstrap intervals; random forest trained on trips of the first three days labelled with their vehicle |
| `r20_rejim_secim.py` | confusion of configured and inferred sampling regime; stop rates of released and removed trips per regime |
| `r21_acik_katman_risk.py` | chaining and fingerprint attacks on the open tier |
