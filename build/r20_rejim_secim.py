#!/usr/bin/env python3
"""r20 — (A) Cihaz rejimi ile yayımlanan noktalardan çıkarılan rejimin hata matrisi ve iki sınıflamaya göre km başına duruş;
(B) elenen seferlerin birinci aşamadaki (v1) duruş oranı: kalan / elenen / hepsi, cihaz rejimine göre.
Duruş tanımı r18 ve örnek 02 ile aynı (≤120 s, kontak açık). r18'in sefer başına ara dosyalarını kullanır.
Kullanım: python r20_rejim_secim.py RELEASE_V1 RELEASE_V3 R18_ARA R20_ARA CIKTI_JSON [SURE_S]"""
import sys, os, glob, json, time
import numpy as np, pandas as pd, pyarrow.parquet as pq
V1, V3, R18, ARA, OUT = sys.argv[1:6]; SURE = float(sys.argv[6]) if len(sys.argv) > 6 else 1e9
REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "github", "IstMinibus-2026")
sys.path.insert(0, REPO)
import istminibus as im
from istminibus.stops import derive, detect_stops
os.makedirs(ARA, exist_ok=True); T0 = time.time()
TR = pd.read_parquet(f"{V1}/trips.parquet")[["trip_id", "operator", "line", "sampling_regime", "length_km"]]
keep = set(pd.read_parquet(f"{V3}/trips.parquet", columns=["trip_id"]).trip_id)

# (B) elenen seferlerin v1 duruşları, operatör başına, kaldığı yerden
for f in sorted(glob.glob(f"{V1}/fixes/fixes_O*.parquet")):
    op = os.path.basename(f)[6:9]; o = f"{ARA}/rm_{op}.parquet"
    if os.path.exists(o): continue
    if time.time() - T0 > SURE: print("süre doldu; yeniden çalıştırın", flush=True); sys.exit(0)
    a = pq.read_table(f).to_pandas(); ids = TR.trip_id[(TR.operator == op) & ~TR.trip_id.isin(keep)]
    a = a[a.trip_id.isin(set(ids))]
    if "ignition" not in a: a["ignition"] = True
    if len(a):
        s = detect_stops(derive(a)); s = s[s.ignition & (s.duration_s <= 120)]; n = s.groupby("trip_id").size()
    else:
        n = pd.Series(dtype=float)
    pd.DataFrame({"v1_n": n.reindex(pd.Index(ids, name="trip_id")).fillna(0)}).reset_index().to_parquet(o)
    print("elenen", op, len(ids), round(time.time() - T0), "s", flush=True)

# (A) çıkarılan rejim (kaldığı yerden)
fs = f"{ARA}/sampling_v3.parquet"
if not os.path.exists(fs):
    if time.time() - T0 > SURE: print("süre doldu; yeniden çalıştırın", flush=True); sys.exit(0)
    im.trip_sampling(V3).to_parquet(fs); print("rejim çıkarıldı", round(time.time() - T0), "s", flush=True)
S = pd.read_parquet(fs)[["trip_id", "regime", "median_dt_s", "regular_share"]].rename(columns={"regime": "inferred"})
K = pd.concat([pd.read_parquet(x) for x in sorted(glob.glob(f"{R18}/O*.parquet"))])[["trip_id", "v1_n", "vs_n"]]
K = K.merge(TR, on="trip_id").merge(S, on="trip_id")
out = {"n_kept": int(len(K))}
cm = pd.crosstab(K.sampling_regime, K.inferred); out["confusion_device_rows_inferred_cols"] = cm.to_dict("index")
out["agreement"] = float((K.sampling_regime == K.inferred).mean())
def rate(g, c): return float(g[c].sum() / g.length_km.sum())
out["stops_km_release_by_device"] = {r: rate(g, "vs_n") for r, g in K.groupby("sampling_regime")}
out["stops_km_release_by_inferred"] = {r: rate(g, "vs_n") for r, g in K.groupby("inferred")}
out["cells"] = [dict(device=d, inferred=i, trips=int(len(g)), stops_km_release=rate(g, "vs_n"), median_dt=float(g.median_dt_s.median()),
                     regular_share_median=float(g.regular_share.median())) for (d, i), g in K.groupby(["sampling_regime", "inferred"])]
# operatör karışması: 15 s ve 10 s seferlerin kaç operatörden geldiği
out["operators_by_device_regime"] = K.groupby("sampling_regime").operator.nunique().to_dict()
out["lines_by_device_regime"] = K.groupby("sampling_regime").line.nunique().to_dict()
# (B) seçim: v1 duruş oranı kalan / elenen
RM = pd.concat([pd.read_parquet(x) for x in sorted(glob.glob(f"{ARA}/rm_O*.parquet"))]).merge(TR, on="trip_id")
out["n_removed"] = int(len(RM))
sel = {}
for r in sorted(TR.sampling_regime.unique()):
    k, m = K[K.sampling_regime == r], RM[RM.sampling_regime == r]; a = pd.concat([k[["v1_n", "length_km"]], m[["v1_n", "length_km"]]])
    sel[r] = dict(kept_trips=int(len(k)), removed_trips=int(len(m)), stops_km_v1_kept=rate(k, "v1_n"), stops_km_v1_removed=rate(m, "v1_n") if len(m) else None,
                  stops_km_v1_all=rate(a, "v1_n"), stops_km_release_kept=rate(k, "vs_n"))
out["selection_by_device_regime"] = sel
# aynı hat içinde kalan/elenen karşılaştırması (hat karışmasını ayırmak için): hat ağırlıklı oran
w = []
for r in sorted(TR.sampling_regime.unique()):
    k, m = K[K.sampling_regime == r], RM[RM.sampling_regime == r]
    lk = k.groupby("line").apply(lambda g: g.v1_n.sum() / g.length_km.sum()); lm = m.groupby("line").apply(lambda g: g.v1_n.sum() / g.length_km.sum())
    both = lk.index.intersection(lm.index)
    w.append(dict(regime=r, lines_both=int(len(both)), median_ratio_removed_to_kept_within_line=float((lm[both] / lk[both]).median()) if len(both) else None))
out["within_line"] = w
json.dump(out, open(OUT, "w"), indent=1, ensure_ascii=False); print(json.dumps(out, indent=1, ensure_ascii=False))
