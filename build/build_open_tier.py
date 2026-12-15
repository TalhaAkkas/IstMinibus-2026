#!/usr/bin/env python3
"""IstMinibus-2026 open tier: derived products of the controlled-access fixes (release 3).

Outputs (OUT):
  trips.csv        one row per trip: date, start hour, minutes, km, checkpoints, sub-trips, inferred sampling regime,
                   short stops and stopped minutes (no minute-level times, no positions)
  subtrips.csv     parent trip, line, length, minutes
  speed_cells.csv  geohash-6 cell x day type x hour: speeds implied by consecutive fixes (median, 85th percentile, share
                   below 5 km/h, observations, trips); cells seen by fewer than K vehicles are suppressed
  stop_cells.csv   geohash-7 cell x day type x hour: short stops (<=120 s, ignition on), median duration, trips; cells with
                   stops of fewer than K vehicles are suppressed
  lines.csv, checkpoints.csv  copied from release 3
Vehicle identifiers are used only to count vehicles per cell (private linkage file) and are not written.

Usage: python build_open_tier.py RELEASE_V3 PRIVATE_DIR WORK_DIR OUT [K=5] [MAX_SECONDS]"""
import sys, os, glob, json, time, shutil
import numpy as np, pandas as pd, pyarrow.parquet as pq
REL, PRIV, WORK, OUT = sys.argv[1:5]; K = int(sys.argv[5]) if len(sys.argv) > 5 else 5; SURE = float(sys.argv[6]) if len(sys.argv) > 6 else 1e9
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "github", "IstMinibus-2026"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.expanduser("~/dolmus_eylul/github/IstMinibus-2026"))
import istminibus as im
from istminibus.stops import derive, detect_stops
os.makedirs(WORK, exist_ok=True); os.makedirs(OUT, exist_ok=True); T0 = time.time()
B32 = np.array(list("0123456789bcdefghjkmnpqrstuvwxyz"))

def geohash(lat, lon, p):
    """Vectorised geohash of precision p."""
    lat = np.asarray(lat, float); lon = np.asarray(lon, float); nb = 5 * p
    lo_lat, hi_lat = np.full(lat.shape, -90.0), np.full(lat.shape, 90.0); lo_lon, hi_lon = np.full(lat.shape, -180.0), np.full(lat.shape, 180.0)
    code = np.zeros(lat.shape, np.int64)
    for b in range(nb):
        if b % 2 == 0:
            mid = (lo_lon + hi_lon) / 2; bit = lon >= mid; lo_lon = np.where(bit, mid, lo_lon); hi_lon = np.where(bit, hi_lon, mid)
        else:
            mid = (lo_lat + hi_lat) / 2; bit = lat >= mid; lo_lat = np.where(bit, mid, lo_lat); hi_lat = np.where(bit, hi_lat, mid)
        code = (code << 1) | bit
    out = B32[(code >> (5 * (p - 1))) & 31]
    for i in range(1, p): out = np.char.add(out, B32[(code >> (5 * (p - 1 - i))) & 31])
    return out

def gh(lat, lon, p):
    out = geohash(lat, lon, p)
    return np.asarray(out)

TR = pd.read_parquet(f"{REL}/trips.parquet")
TR["t0"] = pd.to_datetime(TR.start_time.str[:16])
LK = pd.read_parquet(f"{PRIV}/linkage_detail.parquet", columns=["trip_id", "imei"])
VEH = dict(zip(LK.trip_id, LK.imei))

for f in sorted(glob.glob(f"{REL}/fixes/fixes_O*.parquet")):
    op = os.path.basename(f)[6:9]; o = f"{WORK}/{op}_trip.parquet"
    if os.path.exists(o): continue
    if time.time() - T0 > SURE: print("time limit; run again", flush=True); sys.exit(0)
    x = pq.read_table(f).to_pandas()
    if "ignition" not in x: x["ignition"] = True
    x = derive(x)
    t = TR.set_index("trip_id").loc[x.trip_id.unique(), ["t0", "day_type"]]
    x = x.join(t, on="trip_id"); x["hour"] = (x.t0 + pd.to_timedelta(x.t_s, unit="s")).dt.hour
    x["veh"] = x.trip_id.map(VEH)
    # speed cells: speed of the segment ending at each fix, assigned to the cell of that fix
    v = x[(x.dt_s > 0) & (x.dt_s <= 60) & x.v_prev.notna() & (x.v_prev < 130)].copy()
    v["cell"] = gh(v.lat.to_numpy(), v.lon.to_numpy(), 6)
    v[["cell", "day_type", "hour", "trip_id", "veh", "v_prev"]].to_parquet(f"{WORK}/{op}_speed.parquet")
    # stops
    s = detect_stops(x); s = s[s.ignition & (s.duration_s <= 120)].copy()
    s = s.join(TR.set_index("trip_id")[["t0", "day_type"]], on="trip_id")
    s["hour"] = (s.t0 + pd.to_timedelta(s.t_first, unit="s")).dt.hour; s["veh"] = s.trip_id.map(VEH)
    s["cell"] = gh(s.lat.to_numpy(), s.lon.to_numpy(), 7)
    s[["cell", "day_type", "hour", "trip_id", "veh", "duration_s"]].to_parquet(f"{WORK}/{op}_stops.parquet")
    g = s.groupby("trip_id"); pd.DataFrame({"n_short_stops": g.size(), "stopped_s": g.duration_s.sum()}).reindex(x.trip_id.unique()).fillna(0).rename_axis("trip_id").reset_index().to_parquet(o)
    print(op, len(x), "fixes", round(time.time() - T0), "s", flush=True)

if time.time() - T0 > SURE: print("time limit; run again", flush=True); sys.exit(0)
# --- trips
REBUILD = not os.path.exists(f"{OUT}/trips.csv")
ST = pd.concat([pd.read_parquet(x) for x in sorted(glob.glob(f"{WORK}/O*_trip.parquet"))])
SM = im.trip_sampling(REL)[["trip_id", "regime"]] if not os.path.exists(f"{WORK}/sampling.parquet") else pd.read_parquet(f"{WORK}/sampling.parquet")
SM.to_parquet(f"{WORK}/sampling.parquet")
T = TR.merge(ST, on="trip_id", how="left").merge(SM, on="trip_id", how="left")
T = pd.DataFrame({"trip_id": T.trip_id, "operator": T.operator, "line": T.line, "date": T.start_time.str[:10], "day_type": T.day_type,
                  "start_hour": T.t0.dt.hour, "duration_min": (T.duration_s / 60).round().astype(int), "length_km": T.length_km.round(1),
                  "n_checkpoints": T.n_checkpoints, "n_subtrips": T.n_subtrips, "sampling_regime": T.regime,
                  "n_short_stops": T.n_short_stops.fillna(0).astype(int), "stopped_min": (T.stopped_s.fillna(0) / 60).round(1)})
T.sort_values(["date", "operator", "line", "start_hour", "trip_id"]).to_csv(f"{OUT}/trips.csv", index=False)
S = pd.read_csv(f"{REL}/subtrips.csv")
pd.DataFrame({"parent_trip_id": S.parent_trip_id, "line": S.line, "length_km": S.length_km.round(1),
              "duration_min": ((S.end_s - S.start_s) / 60).round().astype(int)}).to_csv(f"{OUT}/subtrips.csv", index=False)
# --- cells (duckdb: the speed table has tens of millions of rows)
import duckdb
con = duckdb.connect(); con.execute("PRAGMA threads=4"); con.execute(f"PRAGMA temp_directory='{WORK}/duck_tmp'")
C = con.execute(f"""SELECT cell, day_type, hour, count(*) AS n_obs, count(DISTINCT trip_id) AS n_trips, count(DISTINCT veh) AS n_veh,
    round(median(v_prev), 1) AS v_median_kmh, round(quantile_cont(v_prev, 0.85), 1) AS v_p85_kmh, round(avg(CASE WHEN v_prev < 5 THEN 1 ELSE 0 END), 3) AS share_below_5kmh
    FROM read_parquet('{WORK}/O*_speed.parquet') GROUP BY ALL ORDER BY cell, day_type, hour""").df()
n_all = len(C); n_obs_all = int(C.n_obs.sum()); C = C[C.n_veh >= K].drop(columns="n_veh")
C.to_csv(f"{OUT}/speed_cells.csv", index=False)
Q = con.execute(f"""SELECT cell, day_type, hour, count(*) AS n_stops, count(DISTINCT trip_id) AS n_trips, count(DISTINCT veh) AS n_veh,
    round(median(duration_s)) AS median_duration_s FROM read_parquet('{WORK}/O*_stops.parquet') GROUP BY ALL ORDER BY cell, day_type, hour""").df()
q_all = len(Q); q_stops = int(Q.n_stops.sum()); Q = Q[Q.n_veh >= K].drop(columns="n_veh")
Q.to_csv(f"{OUT}/stop_cells.csv", index=False)
for n in ("lines.csv", "checkpoints.csv"): shutil.copy(f"{REL}/{n}", f"{OUT}/{n}")
info = dict(k_vehicles=K, trips=int(len(T)), subtrips=int(len(S)), speed_cells=int(len(C)), speed_cells_suppressed=int(n_all - len(C)),
            speed_obs_kept=int(C.n_obs.sum()), speed_obs_all=n_obs_all, stop_cells=int(len(Q)), stop_cells_suppressed=int(q_all - len(Q)),
            stops_kept=int(Q.n_stops.sum()), stops_all=q_stops, geohash_speed=6, geohash_stops=7,
            regime_counts=T.sampling_regime.value_counts().to_dict(), seconds=round(time.time() - T0))
json.dump(info, open(f"{OUT}/BUILD.json", "w"), indent=1); print(json.dumps(info, indent=1))
