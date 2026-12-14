#!/usr/bin/env python3
"""r15 — Birleşik saldırı: zincirleme + parmak izi, ve zaman kaydırmasının farklı gerçekleşmeleri.

1) FIFO zincirleme, kaydırma tohumu 0..4 (her tohum yeni bir ±J ötelemesi üretir): doğru bağlanan pay, kesinlik.
2) Birleşik: aynı aday penceresinde (operatör × rejim, R, ±J, 60 dk) cihaz+sürüş özellikleri en benzer aday seçilir.
Gerçek ardıl = aynı aracın yayımlanmış bir sonraki seferi (≤ 60 dk sonra). Saldırgan yalnız yayımlanan dosyaları kullanır.
Kullanım: python r15_birlesik_saldiri.py RELEASE OZELLIK_KLASORU CIKTI_JSON [KOK=~/dolmus_eylul]
"""
import sys, os, glob, json
import numpy as np, pandas as pd
REL, FEAT, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
KOK = os.path.expanduser(sys.argv[4]) if len(sys.argv) > 4 else os.path.expanduser("~/dolmus_eylul")
W = 3600; J = 300
WIN0 = int(pd.Timestamp("2026-09-01", tz="Europe/Istanbul").timestamp() * 1000); WIN1 = int(pd.Timestamp("2026-10-01", tz="Europe/Istanbul").timestamp() * 1000)
keep = set(pd.read_parquet(f"{REL}/trips.parquet", columns=["trip_id"]).trip_id)
L = pd.read_parquet(f"{KOK}/acik_veri/private/linkage_detail.parquet"); L = L[L.trip_id.isin(keep)]
F = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{FEAT}/feat_*.parquet"))], ignore_index=True)
OZ = ["p_dt_mod", "p_dt_arti1", "p_dt_eksi1", "p_dt_kisa", "p_dt_uzun", "p_hiz_bos", "hiz_min_poz", "p_konum_ayni", "p_bos_ve_ayni", "p_bos_hareketli", "hiz_oran_med", "m_med", "v50", "v90", "a10", "a90"]
M = L.merge(F[["trip_id"] + OZ], on="trip_id", how="left")
M["veh"] = M.op + "|" + M.imei; M = M.sort_values(["veh", "t0"]).reset_index(drop=True)
same = (M.veh.shift(-1) == M.veh).to_numpy(); gap = (M.t0.shift(-1) - M.t1).to_numpy() / 1000
succ = np.where(same & (gap <= W), np.arange(len(M)) + 1, -1); has = succ >= 0
LA0, LO0, LA1, LO1 = (M[c].to_numpy() for c in ("lat0", "lon0", "lat1", "lon1"))
def hav(a1, o1, a2, o2):
    a1, o1, a2, o2 = map(np.radians, (a1, o1, a2, o2))
    return 2 * 6371000 * np.arcsin(np.sqrt(np.sin((a2 - a1) / 2) ** 2 + np.cos(a1) * np.cos(a2) * np.sin((o2 - o1) / 2) ** 2))
GROUPS = [g.index.to_numpy() for _, g in M.groupby(["op", "regime"])]
X = M[OZ].to_numpy(float).copy()
for ix in GROUPS:                                   # özellikleri grup içinde standartlaştır
    x = X[ix]; med = np.nanmedian(x, 0); x = np.where(np.isnan(x), med, x)
    lo, hi = np.nanpercentile(x, 1, 0), np.nanpercentile(x, 99, 0); x = np.clip(x, lo, hi); sd = x.std(0); sd[sd == 0] = 1; X[ix] = (x - x.mean(0)) / sd
veh_first = np.r_[True, ~same[:-1]]
def chains(correct):
    out = []; n = 1
    for i in range(len(correct)):
        last = (i + 1 == len(correct)) or veh_first[i + 1]
        if correct[i] and not last: n += 1
        else: out.append(n); n = 1
    return np.array(out)
def attack(u, R, mode):
    off = np.round((2 * u - 1) * J * 1000).astype("int64"); t = M.t0.to_numpy(); b = t + off
    o = (b < WIN0) | (b >= WIN1); b[o] = (t - off)[o]; b = b / 1000.0; e = b + (M.t1 - M.t0).to_numpy() / 1000.0
    pick = np.full(len(M), -1)
    for ix in GROUPS:
        ob = ix[np.argsort(b[ix], kind="stable")]; bs = b[ob]; taken = np.zeros(len(ob), bool)
        for i in ix[np.argsort(e[ix], kind="stable")]:
            lo = np.searchsorted(bs, e[i] - 2 * J - 1); hi = np.searchsorted(bs, e[i] + W + 2 * J)
            if hi <= lo: continue
            c = np.arange(lo, hi); c = c[ob[c] != i]
            if not len(c): continue
            c = c[hav(LA1[i], LO1[i], LA0[ob[c]], LO0[ob[c]]) <= R]; free = c[~taken[c]]
            if not len(free): continue
            if mode == "fifo": f = free[0]
            else: f = free[np.argmin(((X[ob[free]] - X[i]) ** 2).sum(1))]   # birleşik: en benzer parmak izi
            pick[i] = ob[f]; taken[f] = True
    corr = has & (pick == succ); ch = chains(corr)
    return dict(proposed=float((pick >= 0).mean()), correct=float(corr.mean()), precision=float(corr.sum() / max((pick >= 0).sum(), 1)),
                chains_ge10=float(ch[ch >= 10].sum() / ch.sum()), longest=int(ch.max()))
R_ = {"n_trips": int(len(M)), "fifo_seeds": {}, "combined": {}}
for R in (250.0, 1000.0):
    rs = []
    for seed in range(5):
        u = M.shift_u.to_numpy() if seed == 0 else np.random.default_rng(seed).random(len(M))
        r = attack(u, R, "fifo"); rs.append(r); print("fifo", R, seed, r, flush=True)
    R_["fifo_seeds"][f"R{R:.0f}"] = dict(runs=rs, correct_min=min(r["correct"] for r in rs), correct_max=max(r["correct"] for r in rs))
    r = attack(M.shift_u.to_numpy(), R, "combined"); R_["combined"][f"R{R:.0f}"] = r; print("birlesik", R, r, flush=True)
json.dump(R_, open(OUT, "w"), indent=1); print("yazıldı", OUT)
