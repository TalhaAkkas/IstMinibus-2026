#!/usr/bin/env python3
"""Harden an IstMinibus-2026 release against device fingerprinting (release v2).

Applied to an existing release (built by build_open_dataset.py) together with its private files:
  1. k-anonymity of device groups: trips are kept only if their group (operator x line x sampling regime x
     reporting profile) contains at least K distinct vehicles over the month, and their (operator x regime x profile)
     group too. The regime is visible from the fix spacing, so it is part of the key even though the field is removed.
  2. The fields sampling_regime and reporting_profile are removed from trips.
  3. Fix times (seconds since trip start) are rounded to a GRID-second grid; fixes that fall on the same grid time
     within a trip are merged (the first is kept). This removes the +/-1 s reporting jitter and most event-triggered
     extra fixes, which identify devices.
  4. Speeds are rounded to integer km/h (removes the decimal grid of knot-reporting devices); headings to HSTEP degrees.
  5. lines.csv is recomputed; the linkage (chaining) attack is re-run on the kept trips.

Usage:
  python harden_release.py --release REL --private PRIV --out OUT [--k 5] [--grid 5] [--heading-step 10] [--max-seconds 0]
The private directory is read only; it is never written to OUT. --max-seconds > 0 stops after that time and resumes on
the next call (fix files already written are skipped).
"""
import argparse, os, json, glob, time, shutil
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq

p = argparse.ArgumentParser()
p.add_argument("--release", required=True); p.add_argument("--private", required=True); p.add_argument("--out", required=True)
p.add_argument("--k", type=int, default=5); p.add_argument("--grid", type=int, default=5); p.add_argument("--heading-step", type=int, default=10)
p.add_argument("--max-seconds", type=float, default=0)
# release 3 options: harmonise device behaviour, then drop trips of rare device signatures
p.add_argument("--resample", action="store_true", help="keep only fixes on the nominal grid (5/10/15 s) of the trip's tracker")
p.add_argument("--speed-floor", type=float, default=0, help="blank speeds below this value (km/h) for every tracker")
p.add_argument("--drop-heading", action="store_true", help="do not release the heading field")
p.add_argument("--exclude", default="", help="file with one trip_id per line to leave out (e.g. rare device signatures)")
A = p.parse_args(); T0 = time.time()
for bad in ("CloudStorage", "Google Drive", "GoogleDrive", "iCloud", "Dropbox"):
    if bad in os.path.abspath(A.out): raise SystemExit(f"refusing to write data into a synced folder: {A.out}")
REL, PRIV, OUT = A.release, A.private, A.out
os.makedirs(f"{OUT}/fixes", exist_ok=True)

# ---------------------------------------------------------------- 1. which trips are kept
TR = pd.read_parquet(f"{REL}/trips.parquet")
MP = pd.read_parquet(f"{PRIV}/mapping.parquet")[["trip_id", "op", "imei"]]
LD = pd.read_parquet(f"{PRIV}/linkage_detail.parquet")[["trip_id", "regime", "t0", "t1", "lat0", "lon0", "lat1", "lon1", "shift_u"]]
D = TR.merge(MP, on="trip_id").merge(LD, on="trip_id")
assert len(D) == len(TR), "private files do not match the release"
D["veh"] = D.op + "|" + D.imei
g1 = D.groupby(["operator", "line", "sampling_regime", "reporting_profile"]).veh.transform("nunique")
g2 = D.groupby(["operator", "sampling_regime", "reporting_profile"]).veh.transform("nunique")
D["keep"] = (g1 >= A.k) & (g2 >= A.k)
EXCL = set(open(A.exclude).read().split()) if A.exclude else set()
D["excluded"] = D.trip_id.isin(EXCL)
D["keep"] = D.keep & ~D.excluded
KEEP = set(D.trip_id[D.keep])
NOM = D.set_index("trip_id").sampling_regime.str.rstrip("s").astype(int).to_dict()
S = {"k": A.k, "grid_s": A.grid, "heading_step_deg": None if A.drop_heading else A.heading_step, "resample": A.resample, "speed_floor_kmh": A.speed_floor, "trips_excluded_signature": int(D.excluded.sum()), "trips_in": int(len(D)), "trips_kept": int(D.keep.sum()),
     "trips_removed_k": int((~D.keep).sum()), "vehicles_in": int(D.veh.nunique()), "vehicles_kept": int(D.veh[D.keep].nunique()),
     "lines_in": int(D.line.nunique()), "lines_kept": int(D.line[D.keep].nunique()), "operators_kept": int(D.operator[D.keep].nunique())}
print(json.dumps(S), flush=True)

# ---------------------------------------------------------------- 2-4. fixes
done = True
for f in sorted(glob.glob(f"{REL}/fixes/fixes_*.parquet")):
    o = f"{OUT}/fixes/{os.path.basename(f)}"
    if os.path.exists(o): continue
    if A.max_seconds and time.time() - T0 > A.max_seconds: done = False; break
    x = pq.read_table(f).to_pandas()
    x = x[x.trip_id.isin(KEEP)]
    if len(x):
        x["t_s"] = (np.round(x.t_s.to_numpy() / A.grid) * A.grid).astype("int32")
        x = x.drop_duplicates(["trip_id", "t_s"], keep="first")
        if A.resample:                                   # keep the fixes on the tracker's nominal grid, with the trip's own phase
            nom = x.trip_id.map(NOM).to_numpy()
            r = x.t_s.to_numpy() % nom
            vc = pd.DataFrame({"t": x.trip_id.to_numpy(), "r": r}).value_counts().reset_index(name="c")
            ph = vc.sort_values(["t", "c"]).drop_duplicates("t", keep="last").set_index("t").r
            first = x.trip_id.ne(x.trip_id.shift()).to_numpy()
            x = x[(r == x.trip_id.map(ph).to_numpy()) | first]
        sp = np.round(x.speed_kmh.to_numpy())
        if A.speed_floor > 0: sp = np.where(sp < A.speed_floor, np.nan, sp)
        x["speed_kmh"] = sp.astype("float32")
        if A.drop_heading:
            x = x.drop(columns=["heading_deg"])
        else:
            h = np.round(x.heading_deg.to_numpy() / A.heading_step) * A.heading_step
            x["heading_deg"] = np.where(h >= 360, h - 360, h).astype("float32")
    if len(x) == 0: print(os.path.basename(f), "no trips left, file not written", flush=True); continue
    pq.write_table(pa.Table.from_pandas(x.reset_index(drop=True), preserve_index=False), o + ".tmp", compression="zstd"); os.replace(o + ".tmp", o)
    print(os.path.basename(f), len(x), "fixes", round(time.time() - T0), "s", flush=True)
if not done: raise SystemExit("time limit reached; run again to continue")

# ---------------------------------------------------------------- trips, subtrips, lines, checkpoints
nf = {}
for f in sorted(glob.glob(f"{OUT}/fixes/fixes_*.parquet")):
    c = pq.read_table(f, columns=["trip_id"]).to_pandas().trip_id.value_counts(); nf.update(c.to_dict())
T2 = TR[TR.trip_id.isin(KEEP)].drop(columns=["sampling_regime", "reporting_profile"]).copy()
T2["n_fixes"] = T2.trip_id.map(nf).fillna(0).astype(int)
T2.to_parquet(f"{OUT}/trips.parquet", index=False); T2.to_csv(f"{OUT}/trips.csv", index=False)
SB = pd.read_csv(f"{REL}/subtrips.csv"); SB[SB.parent_trip_id.isin(KEEP)].to_csv(f"{OUT}/subtrips.csv", index=False)
DK = D[D.keep]
LN = DK.groupby(["line", "operator"]).agg(n_trips=("trip_id", "size"), n_vehicles=("veh", "nunique"),
                                          median_length_km=("length_km", "median"), median_duration_min=("duration_s", lambda s: s.median() / 60)).reset_index().round(2)
LN.to_csv(f"{OUT}/lines.csv", index=False)
CP = pd.read_csv(f"{REL}/checkpoints.csv"); CP[CP.operator.isin(set(T2.operator))].to_csv(f"{OUT}/checkpoints.csv", index=False)
S["fixes_kept"] = int(sum(nf.values())); S["lines_csv_rows"] = int(len(LN))

# ---------------------------------------------------------------- 5. linkage attack on the kept trips (same definition as v1)
W_S = 3600; WIN0 = int(pd.Timestamp("2026-09-01", tz="Europe/Istanbul").timestamp() * 1000); WIN1 = int(pd.Timestamp("2026-10-01", tz="Europe/Istanbul").timestamp() * 1000)
def hav(a1, o1, a2, o2):
    a1, o1, a2, o2 = map(np.radians, (a1, o1, a2, o2))
    return 2 * 6371000 * np.arcsin(np.sqrt(np.sin((a2 - a1) / 2) ** 2 + np.cos(a1) * np.cos(a2) * np.sin((o2 - o1) / 2) ** 2))
M = DK.sort_values(["veh", "t0"]).reset_index(drop=True)
def shifted(J):
    off = np.round((2 * M.shift_u.to_numpy() - 1) * J * 1000).astype("int64"); t = M.t0.to_numpy(); b = t + off
    o = (b < WIN0) | (b >= WIN1); b[o] = (t - off)[o]; return b
same = (M.veh.shift(-1) == M.veh).to_numpy(); gap = (M.t0.shift(-1) - M.t1).to_numpy() / 1000.0
succ = np.where(same & (gap <= W_S), np.arange(len(M)) + 1, -1); has = succ >= 0
veh_first = np.r_[True, ~same[:-1]]
LA0, LO0, LA1, LO1 = (M[c].to_numpy() for c in ("lat0", "lon0", "lat1", "lon1"))
GROUPS = [g.index.to_numpy() for _, g in M.groupby(["operator", "regime"])]
def chains(correct):
    out = []; n = 1
    for i in range(len(correct)):
        last = (i + 1 == len(correct)) or veh_first[i + 1]
        if correct[i] and not last: n += 1
        else: out.append(n); n = 1
    return np.array(out)
RISK = {"n_trips": int(len(M)), "n_true_successors": int(has.sum()), "settings": {}}
for R_ in (250.0, 1000.0, 2500.0):
    for J in (0, 300):
        b = shifted(J).astype(float) / 1000.0; e_ = b + (M.t1 - M.t0).to_numpy() / 1000.0
        pick = np.full(len(M), -1)
        for ix in GROUPS:
            ob = ix[np.argsort(b[ix], kind="stable")]; bs = b[ob]; taken = np.zeros(len(ob), bool)
            for i in ix[np.argsort(e_[ix], kind="stable")]:
                lo = np.searchsorted(bs, e_[i] - 2 * J - 1); hi = np.searchsorted(bs, e_[i] + W_S + 2 * J)
                if hi <= lo: continue
                c = np.arange(lo, hi); c = c[ob[c] != i]
                if not len(c): continue
                c = c[hav(LA1[i], LO1[i], LA0[ob[c]], LO0[ob[c]]) <= R_]; free = c[~taken[c]]
                if len(free): pick[i] = ob[free[0]]; taken[free[0]] = True
        correct = has & (pick == succ); ch = chains(correct)
        RISK["settings"][f"J{J}_R{R_:.0f}"] = dict(J_s=J, R_m=R_, fifo=dict(
            precision=float(correct.sum() / max((pick >= 0).sum(), 1)), share_trips_with_proposed_link=float((pick >= 0).mean()),
            share_trips_correctly_linked=float(correct.mean()), recall=float(correct.sum() / max(has.sum(), 1)),
            chain_max=int(ch.max()), share_trips_in_chains_ge10=float(ch[ch >= 10].sum() / ch.sum())))
        print("risk", R_, J, RISK["settings"][f"J{J}_R{R_:.0f}"]["fifo"], flush=True)
json.dump(RISK, open(f"{OUT}/linkage_risk.json", "w"), indent=1)
json.dump(S, open(f"{OUT}/HARDENING.json", "w"), indent=1)
for f in ("README.md",):
    if os.path.exists(f"{REL}/{f}"): shutil.copy(f"{REL}/{f}", f"{OUT}/{f}")
print("done", json.dumps(S))
