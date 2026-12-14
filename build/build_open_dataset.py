#!/usr/bin/env python3
"""Build the IstMinibus-2026 open data set and measure its linkage risk.

This script documents exactly how the public files were produced. It needs the PRIVATE input
(per-operator fix and trip tables with vehicle identifiers, see build/README.md), so it cannot be
re-run from the public data; it is published for transparency and for reuse on other fleets.

Input  : <root>/<cluster>_<operator>/{tam_sefer,konum,profil,daire}.parquet and ozet/sefer_ana.parquet
Output : <out>/release/  -> files that are published (trips, fixes/, lines, checkpoints, subtrips,
                            README.md, SUMMARY.json, linkage_risk.json)
         <out>/private/  -> NEVER published (secret key, trip-to-vehicle mapping, linkage detail)

Anonymisation rules
  1. Only completed trips (engine events Started -> Completed). Of overlapping completed trips of one
     vehicle, only the MAIN trip (the longest) contributes fixes; the others are listed as intervals.
     Nothing outside a trip is released (no garage, home or overnight parking). Trip ends are not trimmed.
  2. No vehicle or device identifier. trip_id is a keyed hash (the key stays in private/); files are
     ordered by trip_id, so file order carries no vehicle information.
  3. Operator and line names are replaced by codes (O01.., L001..) in random order.
  4. Lines with fewer than K vehicles in the month are removed, and so are the trips of line-days with
     fewer than K vehicles.
  5. Time: fix times are seconds since the trip start (t_s, exact). The trip start is shifted per trip
     by a random offset within +-JITTER seconds and floored to the minute.
  6. Positions are rounded to 1e-5 degree. Speeds are harmonised to km/h: some firmware reports knots.
     Trackers on a 0.54 grid were converted upstream; the others are tested here per vehicle by the ratio
     of reported speed to the speed implied by consecutive positions. Speeds that the tracker did not
     send (standstill and very low speeds) stay empty.
The risk of chaining consecutive trips of one vehicle is measured for several shift levels and
matching radii and written to release/linkage_risk.json.

Usage: python build_open_dataset.py --root DIR --out DIR [--min-vehicles-line 3]
                                    [--min-vehicles-line-day 3] [--jitter 300] [--operators NAME ...]
"""
import argparse, glob, hashlib, json, os, secrets, sys, time
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq

TZ = "Europe/Istanbul"
J_LIST = [0, 60, 120, 300, 600]          # time-shift amplitudes tested in the risk assessment (s)
R_LIST = [250.0, 1000.0, 2500.0]         # end-to-start matching radii tested (m)
W_S = 3600                               # longest gap to a successor trip (s)
R_BASE = 250.0                           # radius of the descriptive statistics (m)

ap = argparse.ArgumentParser()
ap.add_argument("--root", required=True, help="folder with one sub-folder per operator (private input)")
ap.add_argument("--out", required=True, help="output folder; release/ and private/ are created inside")
ap.add_argument("--min-vehicles-line", type=int, default=3)
ap.add_argument("--min-vehicles-line-day", type=int, default=3)
ap.add_argument("--jitter", type=int, default=300)
ap.add_argument("--operators", nargs="*", default=None, help="only these input folders (for testing)")
A = ap.parse_args()
ROOT = os.path.expanduser(A.root); OUT = os.path.abspath(os.path.expanduser(A.out))
for banned in ("CloudStorage", "Google Drive", "GoogleDrive", "iCloud", "Dropbox"):
    if banned.lower() in OUT.lower():
        sys.exit(f"ERROR: the output folder must not be inside a cloud-synced location ({banned}).")
REL = f"{OUT}/release"; PRIV = f"{OUT}/private"
os.makedirs(f"{REL}/fixes", exist_ok=True); os.makedirs(PRIV, exist_ok=True)
T0 = time.time()
log = lambda *a: print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)

# ---------------------------------------------------------------- secret key
SALT_FILE = f"{PRIV}/salt.txt"
if not os.path.exists(SALT_FILE):
    with open(SALT_FILE, "w") as f: f.write(secrets.token_hex(32))
    os.chmod(SALT_FILE, 0o600)
SALT = bytes.fromhex(open(SALT_FILE).read().strip())


def keyed(label, s, n=8):
    return hashlib.blake2b(f"{label}|{s}".encode(), key=SALT, digest_size=n).hexdigest()


def unit(label, s):
    """Deterministic pseudo-random number in [0, 1) that depends on the secret key."""
    return int(keyed(label, s, 8), 16) / 2.0 ** 64


def hav(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2); dp = p2 - p1
    dl = np.radians(np.asarray(lon2, float) - np.asarray(lon1, float))
    h = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * 6_371_000.0 * np.arcsin(np.sqrt(h))


def regime(dt):
    dt = np.asarray(dt, float)
    return np.where(dt <= 7.5, "5s", np.where(dt <= 12.5, "10s", "15s"))


# ---------------------------------------------------------------- pass 1: trips
NEEDED = ("tam_sefer.parquet", "ozet/sefer_ana.parquet", "konum.parquet")
dirs = sorted(d for d in glob.glob(f"{ROOT}/*_*") if all(os.path.exists(f"{d}/{f}") for f in NEEDED))
if A.operators: dirs = [d for d in dirs if os.path.basename(d) in A.operators]
if not dirs: sys.exit("ERROR: no usable operator folder found (tam_sefer, ozet/sefer_ana and konum are required).")
TL = []
for d in dirs:
    t = pd.read_parquet(f"{d}/tam_sefer.parquet")                     # completed trips after length/duration filters
    if not len(t): continue
    a = pd.read_parquet(f"{d}/ozet/sefer_ana.parquet")                # main / sub-trip flag of the overlap rule
    t = t.merge(a, on="sid", how="left", validate="one_to_one")
    if t.ana.isna().any(): sys.exit(f"ERROR: {d} has trips without a main/sub flag; run the overlap rule first.")
    p = pd.read_parquet(f"{d}/profil.parquet")                        # per-vehicle sampling profile
    pidx = p["imei"].astype(str) if "imei" in p.columns else p.index.astype(str)
    t["regime"] = t.imei.astype(str).map(pd.Series(regime(p.dt_medyan.to_numpy()), index=pidx))
    t["device_profile"] = t.imei.astype(str).map(pd.Series(p.profil.to_numpy(), index=pidx))
    t["op"] = os.path.basename(d)
    TL.append(t[["op", "imei", "hat_ad", "sid", "ust_sid", "ana", "t0", "t1", "km", "dk", "n_kontrol",
                 "regime", "device_profile"]])
T = pd.concat(TL, ignore_index=True)
T["t0"] = T.t0.astype("int64"); T["t1"] = T.t1.astype("int64")
T["day"] = pd.to_datetime(T.t0, unit="ms", utc=True).dt.tz_convert(TZ).dt.strftime("%Y-%m-%d")
T["linekey"] = T.op + "|" + T.hat_ad.astype(str)
S = {"input": dict(n_operators=int(T.op.nunique()), n_completed_trips=int(len(T)), n_main_trips=int(T.ana.sum()),
                   n_subtrips=int((~T.ana).sum()), n_lines=int(T[T.ana].linekey.nunique()),
                   n_vehicles=int(T[T.ana].imei.nunique()))}
M = T[T.ana].copy()
# rule 4a: at least K vehicles per line in the month
nv = M.groupby("linekey").imei.nunique()
M["line_vehicles"] = M.linekey.map(nv)
K1, K2 = A.min_vehicles_line, A.min_vehicles_line_day
S["rule_min_vehicles_per_line"] = dict(k=K1, n_lines_removed=int((nv < K1).sum()),
                                       n_trips_removed=int((M.line_vehicles < K1).sum()))
M = M[M.line_vehicles >= K1].copy()
# rule 4b: at least K vehicles per line-day
nd = M.groupby(["linekey", "day"]).imei.transform("nunique")
S["rule_min_vehicles_per_line_day"] = dict(k=K2, n_trips_removed=int((nd < K2).sum()),
                                           n_trips_removed_if_k2=int((nd < 2).sum()),
                                           n_trips_removed_if_k3=int((nd < 3).sum()),
                                           n_trips_removed_if_k5=int((nd < 5).sum()))
M = M[nd >= K2].copy()
# codes in random order
ops = sorted(M.op.unique(), key=lambda s: keyed("op", s))
OPC = {s: f"O{i + 1:02d}" for i, s in enumerate(ops)}
lines = sorted(M.linekey.unique(), key=lambda s: keyed("hat", s))
LINEC = {h: f"L{i + 1:03d}" for i, h in enumerate(lines)}
M["operator"] = M.op.map(OPC); M["line"] = M.linekey.map(LINEC)
M["key"] = M.op + "|" + M.sid.astype(str)
M["trip_id"] = [keyed("sefer", s) for s in M.key]
if M.trip_id.duplicated().any(): sys.exit("ERROR: trip_id collision.")
M["shift_u"] = [unit("kaydir", s) for s in M.key]              # in [0,1) -> (2u-1)*J for every J
log(f"trips: {len(T)} completed, {S['input']['n_main_trips']} main -> {len(M)} after the rules, "
    f"{M.linekey.nunique()} lines, {M.op.nunique()} operators")

# ---------------------------------------------------------------- pass 2: fixes
COLS = ["imei", "eventTime", "latitude", "longitude", "speed", "heading", "kontak", "hiz_birim"]
SCHEMA = pa.schema([("trip_id", pa.string()), ("t_s", pa.int32()), ("lat", pa.float64()), ("lon", pa.float64()),
                    ("speed_kmh", pa.float32()), ("heading_deg", pa.float32()), ("ignition", pa.bool_())])
TID = np.sort(M.trip_id.to_numpy()); M["rank"] = np.searchsorted(TID, M.trip_id.to_numpy()).astype("int32")   # rank = trip_id order
ends = {}        # rank -> (n, lat0, lon0, lat1, lon1, km)
CIRCLES = []; n_fixes_total = 0; n_speed_empty = 0
UNIT = dict(vehicles_km_h=0, vehicles_knots_converted_upstream=0, vehicles_knots_converted_here=0, vehicles_too_few_samples=0)
KNOT_RATIO, KNOT_MIN_N = 0.75, 200      # a vehicle reports knots if median(reported / implied speed) is below 0.75 (knots give 0.54)
for d in dirs:
    name = os.path.basename(d); m = M[M.op == name]
    if not len(m): continue
    veh = {}; upstream = set()
    veh_of_rank = pd.Series(m.imei.astype(str).to_numpy(), index=m["rank"].to_numpy())
    for imei, g in m.sort_values("t0").groupby("imei"):
        veh[str(imei)] = (g.t0.to_numpy(), g.t1.to_numpy(), g["rank"].to_numpy())
    pf = pq.ParquetFile(f"{d}/konum.parquet"); have = set(pf.schema_arrow.names); parts = []
    for rg in range(pf.metadata.num_row_groups):
        k = pf.read_row_group(rg, columns=[c for c in COLS if c in have]).to_pandas()
        k = k[k.imei.astype(str).isin(veh.keys())]
        if not len(k): continue
        for imei, g in k.groupby(k.imei.astype(str), sort=False):
            b, e, rk = veh[imei]; et = g.eventTime.to_numpy()
            i = np.searchsorted(b, et, side="right") - 1
            ok = (i >= 0) & (et <= e[np.clip(i, 0, len(e) - 1)])
            if not ok.any(): continue
            g = g[ok]; i = i[ok]
            v = g.speed.to_numpy(float)
            # "knot→km/h" marks trackers whose speeds the preprocessing already converted to km/h
            if "hiz_birim" in g and g.hiz_birim.astype(str).str.startswith("knot").any(): upstream.add(imei)
            parts.append(pd.DataFrame({
                "rank": rk[i], "t_s": ((g.eventTime.to_numpy() - b[i]) // 1000).astype("int32"),
                "lat": np.round(g.latitude.to_numpy(float), 5), "lon": np.round(g.longitude.to_numpy(float), 5),
                "speed_kmh": v.astype("float32"), "heading_deg": g.heading.to_numpy("float32"),
                "ignition": g.kontak.to_numpy(bool) if "kontak" in g else True}))
    if not parts: continue
    F = pd.concat(parts, ignore_index=True); del parts
    F = F.drop_duplicates(["rank", "t_s"]).sort_values(["rank", "t_s"], kind="stable")
    F = F[F.lat.between(-90, 90) & F.lon.between(-180, 180)]
    gb = F.groupby("rank", sort=False)
    step = hav(F.lat.to_numpy(), F.lon.to_numpy(), gb.lat.shift().to_numpy(), gb.lon.shift().to_numpy())
    km = pd.Series(np.nan_to_num(step), index=F["rank"].to_numpy()).groupby(level=0, sort=False).sum() / 1000.0
    o = gb.agg(n=("t_s", "size"), lat0=("lat", "first"), lon0=("lon", "first"), lat1=("lat", "last"), lon1=("lon", "last"))
    o["km"] = km.reindex(o.index).to_numpy()
    # speed unit per vehicle: reported speed against the speed implied by consecutive positions
    dt = (F.t_s - gb.t_s.shift()).to_numpy(float); sp = F.speed_kmh.to_numpy(float)
    with np.errstate(divide="ignore", invalid="ignore"): vd = np.where(dt > 0, step / dt * 3.6, np.nan)
    fv = F["rank"].map(veh_of_rank).to_numpy()
    sel = (sp > 15) & (vd > 15) & (vd < 150) & (dt <= 20)
    med = pd.DataFrame({"veh": fv[sel], "r": sp[sel] / vd[sel]}).groupby("veh").r.agg(["median", "size"])
    knots = set(med.index[(med["size"] >= KNOT_MIN_N) & (med["median"] < KNOT_RATIO)]) - upstream
    is_kn = pd.Series(fv).isin(knots).to_numpy()
    F["speed_kmh"] = np.round(np.where(is_kn, sp * 1.852, sp), 1).astype("float32")
    seen = set(fv)
    UNIT["vehicles_knots_converted_upstream"] += len(upstream & seen); UNIT["vehicles_knots_converted_here"] += len(knots)
    UNIT["vehicles_too_few_samples"] += len(seen - upstream - set(med.index[med["size"] >= KNOT_MIN_N]))
    UNIT["vehicles_km_h"] += len(seen - upstream - knots)
    o = o[o.n >= 2]; F = F[F["rank"].isin(o.index)]
    for r in o.itertuples(): ends[r.Index] = (r.n, r.lat0, r.lon0, r.lat1, r.lon1, r.km)
    tb = pa.table({"trip_id": pa.DictionaryArray.from_arrays(pa.array(F["rank"].to_numpy(), pa.int32()), pa.array(TID)).cast(pa.string()),
                   "t_s": pa.array(F.t_s.to_numpy(), pa.int32()), "lat": pa.array(F.lat.to_numpy()), "lon": pa.array(F.lon.to_numpy()),
                   "speed_kmh": pa.array(F.speed_kmh.to_numpy(), pa.float32(), from_pandas=True),
                   "heading_deg": pa.array(F.heading_deg.to_numpy(), pa.float32(), from_pandas=True),
                   "ignition": pa.array(F.ignition.to_numpy(bool))}, schema=SCHEMA)
    pq.write_table(tb, f"{REL}/fixes/fixes_{OPC[name]}.parquet", compression="zstd"); del tb
    n_speed_empty += int(F.speed_kmh.isna().sum())
    n_fixes_total += len(F)
    # checkpoint circles: the operator's own, not deleted, and touched by at least one released fix
    if os.path.exists(f"{d}/daire.parquet"):
        c = pd.read_parquet(f"{d}/daire.parquet")
        operator_id = name.split("_", 1)[1]
        c = c[(c.company.astype(str) == operator_id) & (~c.deleted.fillna(False).astype(bool))]
        la, lo = F.lat.to_numpy(), F.lon.to_numpy()
        for r in c.itertuples():
            box = (np.abs(la - r.lat) < 0.01) & (np.abs(lo - r.lon) < 0.015)
            if box.any() and (hav(la[box], lo[box], r.lat, r.lon) <= r.radius_m).any():
                CIRCLES.append(dict(operator=OPC[name], lat=round(float(r.lat), 5), lon=round(float(r.lon), 5), radius_m=float(r.radius_m)))
    log(f"{name} -> {OPC[name]}: {len(o)} trips, {len(F)} fixes, knots: {len(upstream & seen)} upstream + {len(knots)} here")
    del F

U = pd.DataFrame.from_dict(ends, orient="index", columns=["n_fixes", "lat0", "lon0", "lat1", "lon1", "km_fixes"])
S["trips_without_fixes"] = int((~M["rank"].isin(U.index)).sum())
S["speed_unit"] = UNIT
M = M[M["rank"].isin(U.index)].join(U, on="rank")

# ---------------------------------------------------------------- published tables
_g = pd.to_datetime(M.t0, unit="ms", utc=True).dt.tz_convert(TZ)
WIN0 = int(_g.min().floor("D").timestamp() * 1000)                                  # first local midnight of the window
WIN1 = int((_g.max().floor("D") + pd.Timedelta(days=1)).timestamp() * 1000)        # end of the last day


def shifted_start(m, J):
    """Shifted trip start (ms) for amplitude J seconds. A shift that would leave the window is mirrored."""
    off = np.round((2 * m.shift_u.to_numpy() - 1) * J * 1000).astype("int64"); t = m.t0.to_numpy()
    b = t + off; out = (b < WIN0) | (b >= WIN1); b[out] = (t - off)[out]
    return b


sub = T[~T.ana].merge(M[["op", "sid", "trip_id", "t0"]].rename(columns={"sid": "ust_sid", "t0": "parent_t0"}), on=["op", "ust_sid"])
sub["line"] = sub.linekey.map(LINEC).fillna("L_other")
SUB = pd.DataFrame({"parent_trip_id": sub.trip_id, "line": sub.line,
                    "start_s": ((sub.t0 - sub.parent_t0) // 1000).astype(int), "end_s": ((sub.t1 - sub.parent_t0) // 1000).astype(int),
                    "length_km": sub.km.round(3)}).sort_values(["parent_trip_id", "start_s"])
st = pd.to_datetime(shifted_start(M, A.jitter), unit="ms", utc=True).tz_convert(TZ).floor("min")
TR = pd.DataFrame({
    "trip_id": M.trip_id.to_numpy(), "operator": M.operator.to_numpy(), "line": M.line.to_numpy(),
    "start_time": st.strftime("%Y-%m-%dT%H:%M%z"),
    "day_type": np.where(st.dayofweek < 5, "weekday", np.where(st.dayofweek == 5, "saturday", "sunday")),
    "duration_s": ((M.t1 - M.t0) // 1000).to_numpy().astype(int),
    "length_km": M.km_fixes.round(3).to_numpy(), "n_fixes": M.n_fixes.to_numpy().astype(int),
    "n_checkpoints": M.n_kontrol.to_numpy().astype(int),
    "sampling_regime": M.regime.to_numpy(),
    # the platform labels ignition-gated trackers "kontak açıkken"
    "reporting_profile": np.where(M.device_profile.astype(str).str.contains("kontak"), "ignition-gated", "continuous"),
    "n_subtrips": M.trip_id.map(SUB.groupby("parent_trip_id").size()).fillna(0).astype(int).to_numpy(),
}).sort_values("trip_id")
TR.to_parquet(f"{REL}/trips.parquet", index=False); TR.to_csv(f"{REL}/trips.csv", index=False)
SUB.to_csv(f"{REL}/subtrips.csv", index=False)
LN = M.groupby(["line", "operator"]).agg(n_trips=("trip_id", "size"), n_vehicles=("imei", "nunique"),
                                         median_length_km=("km_fixes", "median"), median_duration_min=("dk", "median"),
                                         n_checkpoints=("n_kontrol", "median")).reset_index().round(2)
LN.to_csv(f"{REL}/lines.csv", index=False)
CP = pd.DataFrame(CIRCLES).drop_duplicates() if CIRCLES else pd.DataFrame(columns=["operator", "lat", "lon", "radius_m"])
CP.insert(0, "checkpoint_id", [f"C{i + 1:04d}" for i in range(len(CP))]); CP.to_csv(f"{REL}/checkpoints.csv", index=False)
# private mapping, NEVER published (needed for data-subject requests, withdrawal and audits)
M[["trip_id", "op", "imei", "hat_ad", "sid", "t0", "t1", "operator", "line", "shift_u"]].to_parquet(f"{PRIV}/mapping.parquet", index=False)
json.dump({"operator": OPC, "line": LINEC}, open(f"{PRIV}/codes.json", "w"), ensure_ascii=False, indent=1)

# ---------------------------------------------------------------- linkage (chaining) risk
# True successor: the next released trip of the same vehicle (gap <= W_S). The adversary sees only released data:
# the last fix of every trip, the first fix of every trip, shifted times, the operator code and the sampling regime.
#   nearest          : among candidates starting within R of the end, the one closest in time
#   fifo             : terminal-queue assumption; ends are processed in time order, each takes the earliest unassigned candidate
#   single_candidate : strategy-free lower bound; exactly one candidate exists and it is the true successor
M = M.sort_values(["op", "imei", "t0"]).reset_index(drop=True)
same = ((M.imei.shift(-1) == M.imei) & (M.op.shift(-1) == M.op)).to_numpy()
gap = (M.t0.shift(-1) - M.t1).to_numpy() / 1000.0
succ = np.where(same & (gap <= W_S), np.arange(len(M)) + 1, -1)          # row number of the successor, -1 if none
succ_m = np.where(succ >= 0, hav(M.lat1.to_numpy(), M.lon1.to_numpy(), M.lat0.shift(-1).to_numpy(), M.lon0.shift(-1).to_numpy()), np.nan)
M["successor"] = np.where(succ >= 0, M.trip_id.shift(-1), None)
M[["trip_id", "op", "imei", "line", "regime", "t0", "t1", "lat0", "lon0", "lat1", "lon1", "successor", "shift_u"]].to_parquet(f"{PRIV}/linkage_detail.parquet", index=False)
LA0, LO0, LA1, LO1 = (M[c].to_numpy() for c in ("lat0", "lon0", "lat1", "lon1"))
GROUPS = [g.index.to_numpy() for _, g in M.groupby(["op", "regime"])]
veh_first = np.r_[True, ~same[:-1]]


def chains(correct):
    """Lengths (in trips) of the chains that consecutive correct links form, per vehicle."""
    out = []; n = 1
    for i in range(len(correct)):
        last = (i + 1 == len(correct)) or veh_first[i + 1]
        if correct[i] and not last: n += 1
        else: out.append(n); n = 1
    return np.array(out)


RISK = {"definition": "The adversary uses only the released files. Candidates of a trip: trips of the same operator and sampling regime "
                      f"that start within R metres of its last fix, between 2J before and {W_S} s + 2J after its shifted end. "
                      "nearest: candidate closest in time; fifo: terminal queue (ends in time order, earliest unassigned candidate); "
                      "single_candidate: exactly one candidate and it is correct. Correct = the next released trip of the same vehicle.",
        "n_trips": int(len(M)), "n_true_successors": int((succ >= 0).sum()),
        "share_successors_within_250m": float(np.nanmean(succ_m[succ >= 0] <= R_BASE)) if (succ >= 0).any() else None,
        "median_successor_distance_m": float(np.nanmedian(succ_m[succ >= 0])) if (succ >= 0).any() else None,
        "median_gap_s": float(np.nanmedian(gap[same])) if same.any() else None, "settings": {}}
for J, R_ in [(j, r) for r in R_LIST for j in J_LIST]:
    b = shifted_start(M, J).astype(float) / 1000.0; e_ = b + (M.t1 - M.t0).to_numpy() / 1000.0
    pick_n = np.full(len(M), -1); pick_f = np.full(len(M), -1); n_cand = np.zeros(len(M), int)
    for ix in GROUPS:
        order_b = ix[np.argsort(b[ix], kind="stable")]; bs = b[order_b]
        taken = np.zeros(len(order_b), bool)
        for i in ix[np.argsort(e_[ix], kind="stable")]:
            lo_i = np.searchsorted(bs, e_[i] - 2 * J - 1); hi_i = np.searchsorted(bs, e_[i] + W_S + 2 * J)
            if hi_i <= lo_i: continue
            c = np.arange(lo_i, hi_i); c = c[order_b[c] != i]
            if not len(c): continue
            c = c[hav(LA1[i], LO1[i], LA0[order_b[c]], LO0[order_b[c]]) <= R_]
            n_cand[i] = len(c)
            if not len(c): continue
            pick_n[i] = order_b[c[np.argmin(np.abs(bs[c] - e_[i]))]]
            free = c[~taken[c]]
            if len(free): pick_f[i] = order_b[free[0]]; taken[free[0]] = True
    has = succ >= 0; D = {"J_s": J, "R_m": R_}
    for name_, pick in (("nearest", pick_n), ("fifo", pick_f), ("single_candidate", np.where(n_cand == 1, pick_n, -1))):
        correct = has & (pick == succ); ch = chains(correct)
        D[name_] = dict(precision=float(correct.sum() / max((pick >= 0).sum(), 1)), recall=float(correct.sum() / max(has.sum(), 1)),
                        share_trips_linked=float(correct.mean()), chain_median=float(np.median(ch)), chain_p90=float(np.percentile(ch, 90)),
                        chain_p99=float(np.percentile(ch, 99)), chain_max=int(ch.max()),
                        share_trips_in_chains_ge10=float(ch[ch >= 10].sum() / ch.sum()))
    D["candidates"] = dict(share_none=float((n_cand == 0).mean()), share_one=float((n_cand == 1).mean()), mean=float(n_cand.mean()),
                           median_nonzero=float(np.median(n_cand[n_cand > 0])) if (n_cand > 0).any() else 0.0)
    RISK["settings"][f"J{J}_R{R_:.0f}"] = D
    log(f"risk R={R_:>4.0f} m J={J:>3} s | nearest prec/rec {D['nearest']['precision']:.2f}/{D['nearest']['recall']:.2f} | fifo "
        f"{D['fifo']['precision']:.2f}/{D['fifo']['recall']:.2f} | linked (fifo) {D['fifo']['share_trips_linked']:.3f} | "
        f"chain p99/max (fifo) {D['fifo']['chain_p99']:.0f}/{D['fifo']['chain_max']}")
RISK["selected_jitter_s"] = A.jitter
json.dump(RISK, open(f"{REL}/linkage_risk.json", "w"), ensure_ascii=False, indent=1)

# ---------------------------------------------------------------- summary + README
size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(REL) for f in fs)
days = pd.to_datetime(TR.start_time.str[:10])
S["released"] = dict(n_operators=int(TR.operator.nunique()), n_lines=int(TR.line.nunique()), n_trips=int(len(TR)),
                     n_subtrips=int(len(SUB)), n_fixes=int(n_fixes_total), n_vehicles=int(M.imei.nunique()),
                     n_checkpoints=int(len(CP)), km_total=float(TR.length_km.sum()), hours_total=float(TR.duration_s.sum() / 3600),
                     km_median=float(TR.length_km.median()), minutes_median=float(TR.duration_s.median() / 60),
                     fixes_median=float(TR.n_fixes.median()), first_day=str(days.min().date()), last_day=str(days.max().date()),
                     sampling_regime=TR.sampling_regime.value_counts().to_dict(), reporting_profile=TR.reporting_profile.value_counts().to_dict(),
                     day_type=TR.day_type.value_counts().to_dict(), share_speed_empty=float(n_speed_empty / max(n_fixes_total, 1)),
                     size_mb=round(size / 1e6, 1), min_vehicles_line=K1, min_vehicles_line_day=K2, jitter_s=A.jitter)
json.dump(S, open(f"{REL}/SUMMARY.json", "w"), ensure_ascii=False, indent=1)
Y = S["released"]
open(f"{REL}/README.md", "w", encoding="utf-8").write(f"""# IstMinibus-2026: De-identified GNSS Trips of Istanbul's Hail-and-Ride Minibuses

GNSS tracks of **completed line trips** of Istanbul's hail-and-ride minibuses (minibüs/dolmuş), recorded by the
vehicles' mandated fleet trackers between {Y['first_day']} and {Y['last_day']}.

| | |
|---|---|
| Operators | {Y['n_operators']} (coded) |
| Lines | {Y['n_lines']} (coded) |
| Trips | {Y['n_trips']:,} main trips (+ {Y['n_subtrips']:,} overlapping sub-trips, intervals only) |
| Fixes | {Y['n_fixes']:,} |
| Distance / time | {Y['km_total']:,.0f} km / {Y['hours_total']:,.0f} h |
| Checkpoint circles | {Y['n_checkpoints']} |

## Files
- `trips.parquet`, `trips.csv` — one row per trip.
- `fixes/fixes_Oxx.parquet` — one row per GNSS fix, one file per operator, sorted by `trip_id`, `t_s`.
- `lines.csv` — one row per line. `checkpoints.csv` — the line engine's checkpoint circles touched by released fixes.
- `subtrips.csv` — completed trips that overlap a longer trip of the same vehicle (see the article), as intervals of the parent trip.
- `linkage_risk.json` — measured risk of chaining consecutive trips of one vehicle, for several time shifts and matching radii.
- `SUMMARY.json` — counts at every filtering step.

## Data dictionary
**trips** — `trip_id` random identifier, not linkable to a vehicle · `operator`, `line` codes (random order) ·
`start_time` local time (Europe/Istanbul), shifted per trip by a random offset within ±{A.jitter} s and floored to the minute ·
`day_type` weekday/saturday/sunday · `duration_s` from the engine's *Started* to *Completed* event ·
`length_km` path length over the released fixes · `n_fixes` · `n_checkpoints` checkpoints of the line ·
`sampling_regime` median reporting interval class of the tracker (5s/10s/15s) ·
`reporting_profile` continuous or ignition-gated · `n_subtrips`.

**fixes** — `trip_id` · `t_s` seconds since the trip's *Started* event (exact, not shifted) · `lat`, `lon` WGS84, rounded to 1e-5° ·
`speed_kmh` tracker speed in km/h (trackers that report knots are converted); **empty when the tracker omitted the value, which most firmware does at standstill and some below about 9 km/h** ·
`heading_deg` · `ignition`.

**lines** — `line`, `operator`, `n_trips`, `n_vehicles` (distinct vehicles in the month), medians of length and duration, `n_checkpoints`.
**checkpoints** — `checkpoint_id`, `operator`, `lat`, `lon`, `radius_m`.
**subtrips** — `parent_trip_id`, `line` (`L_other` if the line is not released), `start_s`, `end_s` relative to the parent's start, `length_km`.

## Anonymisation
1. Only completed trips are released; movements outside trips (garage, home, overnight parking) are not in the data.
2. No vehicle, device, plate or driver identifier. Trips of one vehicle are not linked.
3. Lines served by fewer than {K1} vehicles in the month and line-days with fewer than {K2} vehicles are removed.
4. Trip start times are shifted (±{A.jitter} s) so that consecutive trips cannot be chained by matching end and start times; timing within a trip is exact.
5. Line geometry is public knowledge; operator and line codes are labels, not a privacy measure. The operators consented in writing to the release.
Residual risk is quantified in `linkage_risk.json` and discussed in the article.

## Code
The script that built these files and example analyses: see the GitHub repository named on the record page.

## Licence and citation
CC BY 4.0. Please cite the article and this data set (DOI on the repository page).
""")
log(f"DONE -> {REL}  ({Y['n_trips']} trips, {Y['n_fixes']} fixes, {Y['size_mb']} MB)")
print(json.dumps({k: S[k] for k in ("input", "rule_min_vehicles_per_line", "rule_min_vehicles_per_line_day", "trips_without_fixes")}, indent=1))
