#!/usr/bin/env python3
"""r21 — Açık katmanın (open tier) yeniden bağlama riski. Saldırgan yalnız açık trips.csv'yi görür.
(1) Zincirleme: aynı operatör ve gün, başlangıç saati önceki seferin bitiş saatinde ya da bir sonraki saatte olan seferler
    arasından rastgele seçim (dakika ve konum yayımlanmadığı için daha iyi bir sıra kuralı yok). İki aday tanımı: aynı hat; operatörün tüm hatları.
(2) Parmak izi: hat × örnekleme rejimi içinde, başka gündeki en benzer sefer (süre, km, kısa duruş, duruş dakikası, kontrol noktası,
    başlangıç saati) aynı araç mı; ve plaka gözlemli etiketli saldırı (ilk 3 gün eğitim, rastgele orman).
Kullanım: python r21_acik_katman_risk.py OPEN_DIR PRIVATE_DIR CIKTI_JSON"""
import sys, json, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
OPEN, PRIV, OUT = sys.argv[1:4]
T = pd.read_csv(f"{OPEN}/trips.csv"); L = pd.read_parquet(f"{PRIV}/linkage_detail.parquet", columns=["trip_id", "imei", "successor"])
T = T.merge(L, on="trip_id"); rel = set(T.trip_id)
T["end_hour"] = T.start_hour + (T.start_hour * 60 + T.duration_min) // 60 - T.start_hour
R = {"trips": int(len(T))}
# (1) zincirleme
has = T.successor.isin(rel); R["trips_with_released_successor"] = float(has.mean())
st = T.set_index("trip_id")
for ad, key in (("same_line", ["operator", "date", "line"]), ("operator", ["operator", "date"])):
    cnt = T.groupby(key + ["start_hour"]).size()
    def adaylar(r):
        k = tuple(r[c] for c in key)
        return sum(cnt.get(k + (h,), 0) for h in (r.end_hour, r.end_hour + 1))
    sub = T[has].copy()
    sub["n_cand"] = sub.apply(adaylar, axis=1)
    s = st.loc[sub.successor]
    inC = np.ones(len(sub), bool)
    for c in key: inC &= (s[c].to_numpy() == sub[c].to_numpy())
    inC &= np.isin(s.start_hour.to_numpy() - sub.end_hour.to_numpy(), [0, 1])
    exp_correct = np.where(inC, 1 / np.maximum(sub.n_cand, 1), 0)
    R[f"chain_{ad}"] = dict(successor_in_candidates=float(inC.mean()), median_candidates=float(sub.n_cand.median()),
                            expected_correct_share_of_all_trips=float(exp_correct.sum() / len(T)),
                            expected_correct_among_linkable=float(exp_correct.mean()))
    print(ad, R[f"chain_{ad}"], flush=True)
# (2) parmak izi
OZ = ["duration_min", "length_km", "n_short_stops", "stopped_min", "n_checkpoints", "start_hour"]
T["grp"] = T.operator + "|" + T.line + "|" + T.sampling_regime.fillna("na")
def olcek(g):
    X = g[OZ].to_numpy(float); sd = X.std(0); sd[sd == 0] = 1; return (X - X.mean(0)) / sd
rows = []
for k, g in T.groupby("grp"):
    if g.imei.nunique() < 2 or len(g) < 20: continue
    X = olcek(g); v = g.imei.to_numpy(); d = g.date.to_numpy(); pay = pd.Series(v).value_counts(normalize=True)
    for a in range(0, len(g), 2000):
        D2 = ((X[a:a + 2000, None, :] - X[None, :, :]) ** 2).sum(-1) if False else (X[a:a + 2000] ** 2).sum(1)[:, None] + (X ** 2).sum(1)[None, :] - 2 * X[a:a + 2000] @ X.T
        D2[d[a:a + 2000, None] == d[None, :]] = np.inf
        j = D2.argmin(1); ok = np.isfinite(D2[np.arange(len(j)), j])
        rows.append(pd.DataFrame({"veh": v[a:a + 2000], "op": g.operator.to_numpy()[a:a + 2000], "top1": v[j] == v[a:a + 2000], "sans": float((pay ** 2).sum())})[ok])
Q = pd.concat(rows); V = Q.groupby("veh").agg(n=("top1", "size"), acc=("top1", "mean")); V = V[V.n >= 20]
R["nn_trip_summary"] = dict(trips=int(len(Q)), accuracy=float(Q.top1.mean()), chance=float(Q.sans.mean()), vehicles=int(len(V)),
                            veh_ge50=int((V.acc >= .5).sum()), veh_ge80=int((V.acc >= .8).sum()), veh_max=float(V.acc.max()), veh_p90=float(V.acc.quantile(.9)))
print("nn", R["nn_trip_summary"], flush=True)
from sklearn.ensemble import RandomForestClassifier
gun = sorted(T.date.unique())[:3]; rows = []
for k, g in T.groupby("grp"):
    tr = g[g.date.isin(gun)]; te = g[~g.date.isin(gun) & g.imei.isin(set(tr.imei))]
    if tr.imei.nunique() < 2 or len(te) == 0: continue
    m = RandomForestClassifier(200, min_samples_leaf=2, n_jobs=-1, random_state=7).fit(tr[OZ].to_numpy(float), tr.imei.to_numpy())
    p = m.predict(te[OZ].to_numpy(float)); pay = te.imei.value_counts(normalize=True)
    rows.append(pd.DataFrame({"veh": te.imei.to_numpy(), "top1": p == te.imei.to_numpy(), "sans": float((pay ** 2).sum())}))
Q = pd.concat(rows); V = Q.groupby("veh").agg(n=("top1", "size"), acc=("top1", "mean")); V = V[V.n >= 20]
R["labelled_trip_summary"] = dict(trips=int(len(Q)), accuracy=float(Q.top1.mean()), chance=float(Q.sans.mean()), vehicles=int(len(V)),
                                  veh_ge50=int((V.acc >= .5).sum()), veh_ge80=int((V.acc >= .8).sum()), veh_max=float(V.acc.max()), veh_p90=float(V.acc.quantile(.9)))
print("etiketli", R["labelled_trip_summary"], flush=True)
json.dump(R, open(OUT, "w"), indent=1)
