#!/usr/bin/env python3
"""r19 — En çok açıkta kalan araçlar için fayda–risk: eleme senaryoları, araç kümeli güven aralıkları, ayarlamada kullanılmamış
etiketli saldırı (plaka gözlemi). Parmak izi saldırısı r12b ile aynıdır (cihaz özellikleri, hat grubu içinde, başka gün).

Senaryolar:  S0 hiç eleme yok (yayın 3.0)
             S1 tanınma ≥ %80 olan araçları çıkar
             S2 tanınma ≥ %50 olan araçları çıkar
             S3 bu araçların yalnız doğru eşleşen seferlerini çıkar
             S2i S2'yi ≥ %50 araç kalmayana dek tekrarla (en fazla 4 tur)
Her senaryo için: kaybedilen sefer/araç, etkilenen operatör ve hat, tamamen kaybolan hat, yarıdan fazlasını kaybeden hat,
saldırının yeniden çalıştırılmış sonucu (genel, araç dağılımı, operatör aralığı, araç ve operatör kümeli %95 GA).
Etiketli saldırı: saldırgan ayın ilk 3 gününde terminalde plakaları görüp seferleri etiketliyor; rastgele orman ile sonraki
günlerin seferlerini aynı hat grubunda araçlara atıyor. Bu saldırı korumanın ayarlanmasında kullanılmadı.

Kullanım: python r19_arac_eleme_senaryo.py KOK FEAT_DIR CIKTI_JSON [BOLUM: hepsi|temel|yineleme|etiketli]
Bölümler sonuçları aynı JSON dosyasına ekler (kısa süreli oturumlarda parça parça çalıştırmak için)."""
import sys, os, glob, json, time
import numpy as np, pandas as pd
KOK, FEAT, OUT = os.path.expanduser(sys.argv[1]), sys.argv[2], sys.argv[3]; BOL = sys.argv[4] if len(sys.argv) > 4 else "hepsi"
T0 = time.time()
L = pd.read_parquet(f"{KOK}/acik_veri/private/linkage_detail.parquet")[["trip_id", "imei"]]
F = pd.concat([pd.read_parquet(x) for x in sorted(glob.glob(f"{FEAT}/feat_*.parquet"))], ignore_index=True)
T = pd.read_parquet(f"{KOK}/acik_veri/release/trips.parquet")[["trip_id", "operator", "line", "start_time", "reporting_profile", "sampling_regime"]]
D0 = L.merge(T, on="trip_id").merge(F, on="trip_id")
D0["gun"] = D0.start_time.str[:10]; D0["hatgrp"] = D0.operator + "|" + D0.sampling_regime + "|" + D0.reporting_profile + "|" + D0.line
OZ_C = ["p_dt_mod", "p_dt_arti1", "p_dt_eksi1", "p_dt_kisa", "p_dt_uzun", "p_hiz_bos", "p_hiz_tam", "hiz_min_poz", "p_yon_bos", "p_konum_ayni",
        "p_bos_ve_ayni", "p_bos_hareketli", "hiz_oran_med", "m_med"]
OZ_S = ["v50", "v90", "a10", "a90"]
LINE_ALL = D0.groupby("line").size()

def olcek(g, cols):
    X = g[cols].to_numpy(float); med = np.nanmedian(X, 0); med = np.where(np.isnan(med), 0, med); X = np.where(np.isnan(X), med, X)
    lo, hi = np.percentile(X, 1, 0), np.percentile(X, 99, 0); X = np.clip(X, lo, hi); sd = X.std(0); sd[sd == 0] = 1
    return (X - X.mean(0)) / sd

def nn_trips(D, cols=OZ_C, K10=10):
    rows = []
    for key, g in D.groupby("hatgrp"):
        if g.imei.nunique() < 2 or len(g) < 20: continue
        X = olcek(g, cols); v = g.imei.to_numpy(); gun = g.gun.to_numpy(); n = len(g)
        pay = pd.Series(v).value_counts(normalize=True); sans = float((pay ** 2).sum())
        for a in range(0, n, 1500):
            d2 = (X[a:a + 1500] ** 2).sum(1)[:, None] + (X ** 2).sum(1)[None, :] - 2 * X[a:a + 1500] @ X.T
            d2[gun[a:a + 1500, None] == gun[None, :]] = np.inf
            m = d2.shape[0]; kk = min(K10, n - 1)
            idx = np.argpartition(d2, kk - 1, axis=1)[:, :kk]; dd = d2[np.arange(m)[:, None], idx]
            o = np.argsort(dd, 1); idx = idx[np.arange(m)[:, None], o]; dd = dd[np.arange(m)[:, None], o]
            fin = np.isfinite(dd); same = (v[idx] == v[a:a + m, None]) & fin; ok = fin[:, 0]
            rows.append(pd.DataFrame({"trip_id": g.trip_id.to_numpy()[a:a + m], "veh": v[a:a + m], "op": g.operator.to_numpy()[a:a + m],
                                      "top1": same[:, 0], "p10": same.sum(1) / np.maximum(fin.sum(1), 1), "sans": sans})[ok])
    return pd.concat(rows, ignore_index=True)

def kume_ga(Q, birim, B=500):
    """Birim (araç ya da operatör) üzerinden küme bootstrap'i: birimler yerine konarak çekilir, sefer ağırlıklı ortalama."""
    s = Q.groupby(birim).top1.agg(["sum", "size"]).to_numpy(float); rng = np.random.default_rng(11); r = []
    for _ in range(B):
        i = rng.integers(0, len(s), len(s)); r.append(s[i, 0].sum() / s[i, 1].sum())
    return [float(x) for x in np.percentile(r, [2.5, 97.5])]

def ozet(Q):
    V = Q.groupby("veh").agg(n=("top1", "size"), acc=("top1", "mean")); V20 = V[V.n >= 20]
    O = Q.groupby("op").top1.mean()
    return dict(trips=int(len(Q)), accuracy=float(Q.top1.mean()), chance=float(Q.sans.mean()), precision_at_10=float(Q.p10.mean()),
                ci_trip=[float(x) for x in np.percentile([Q.top1.to_numpy()[np.random.default_rng(i).integers(0, len(Q), len(Q))].mean() for i in range(200)], [2.5, 97.5])],
                ci_vehicle_cluster=kume_ga(Q, "veh"), ci_operator_cluster=kume_ga(Q, "op"),
                vehicles_ge20=int(len(V20)), veh_median=float(V20.acc.median()), veh_p90=float(V20.acc.quantile(.9)), veh_max=float(V20.acc.max()),
                veh_ge50=int((V20.acc >= .5).sum()), veh_ge80=int((V20.acc >= .8).sum()), veh_ge30=int((V20.acc >= .3).sum()),
                operator_min=float(O.min()), operator_max=float(O.max()), operator_median=float(O.median())), V

def ozet_hizli(Q):
    V = Q.groupby("veh").agg(n=("top1", "size"), acc=("top1", "mean")); return None, V

def kayip(D, Dk):
    lk = Dk.groupby("line").size().reindex(LINE_ALL.index).fillna(0); lb = D.groupby("line").size().reindex(LINE_ALL.index).fillna(0)
    rm = lb - lk; aff = rm > 0
    ob = D.groupby("operator").size(); ok_ = Dk.groupby("operator").size().reindex(ob.index).fillna(0)
    return dict(trips_removed=int(len(D) - len(Dk)), share_removed=float(1 - len(Dk) / len(D)), vehicles_removed=int(D.imei.nunique() - Dk.imei.nunique()),
                trips_kept=int(len(Dk)), vehicles_kept=int(Dk.imei.nunique()),
                operators_affected=int((ok_ < ob).sum()), operators_fully_removed=int((ok_ == 0).sum()), max_operator_loss=float((1 - ok_ / ob).max()),
                lines_affected=int(aff.sum()), lines_fully_removed=int(((lk == 0) & (lb > 0)).sum()), lines_lose_ge50=int(((rm / lb.where(lb > 0)) >= .5).sum()),
                lines_lose_ge20=int(((rm / lb.where(lb > 0)) >= .2).sum()), median_loss_affected_lines=float((rm[aff] / lb[aff]).median()) if aff.any() else 0.0)

R = json.load(open(OUT)) if os.path.exists(OUT) else {}
def kaydet(): json.dump(R, open(OUT, "w"), indent=1, ensure_ascii=False, default=str)
Q0 = nn_trips(D0); s0, V0 = ozet(Q0); V0 = V0[V0.n >= 20]
sen = {"S1_drop_ge80": set(V0.index[V0.acc >= .8]), "S2_drop_ge50": set(V0.index[V0.acc >= .5])}
R["vehicle_sets"] = {k: len(v) for k, v in sen.items()}
if BOL in ("hepsi", "temel"):
    R["S0"] = s0; R["S0"].update(kayip(D0, D0)); print("S0", R["S0"], round(time.time() - T0), flush=True)
    R["S0_driving"] = ozet(nn_trips(D0, OZ_S))[0]
    for ad, vs in sen.items():
        Dk = D0[~D0.imei.isin(vs)]; Q = nn_trips(Dk); R[ad], _ = ozet(Q); R[ad].update(kayip(D0, Dk)); print(ad, R[ad], round(time.time() - T0), flush=True)
    bad = set(Q0.trip_id[Q0.veh.isin(sen["S2_drop_ge50"]) & Q0.top1])
    Dk = D0[~D0.trip_id.isin(bad)]; Q = nn_trips(Dk); R["S3_drop_matched_trips"], _ = ozet(Q); R["S3_drop_matched_trips"].update(kayip(D0, Dk))
    print("S3", R["S3_drop_matched_trips"], round(time.time() - T0), flush=True); kaydet()
if BOL in ("hepsi", "yineleme"):
    Dk = D0.copy(); turlar = []
    for t in range(4):
        Q = nn_trips(Dk); _, V = ozet_hizli(Q); V = V[V.n >= 20]; yuksek = set(V.index[V.acc >= .5]); turlar.append(dict(round=t, ge50=len(yuksek), trips=int(len(Dk))))
        print("tur", turlar[-1], round(time.time() - T0), flush=True)
        if not yuksek: break
        Dk = Dk[~Dk.imei.isin(yuksek)]
    Q = nn_trips(Dk); R["S2i_iterative"], _ = ozet(Q); R["S2i_iterative"].update(kayip(D0, Dk)); R["S2i_iterative"]["rounds"] = turlar
    print("S2i", R["S2i_iterative"], round(time.time() - T0), flush=True); kaydet()
R["seconds"] = round(time.time() - T0)
json.dump(R, open(OUT, "w"), indent=1, ensure_ascii=False, default=str); print("bitti", R["seconds"], "s")

# etiketli saldırı (plaka gözlemi, ilk 3 gün eğitim), S0 ve S2 üzerinde — korumanın ayarlanmasında kullanılmadı
def etiketli(D, gun_n=3):
    from sklearn.ensemble import RandomForestClassifier
    gunler = sorted(D.gun.unique())[:gun_n]; rows = []
    for key, g in D.groupby("hatgrp"):
        tr = g[g.gun.isin(gunler)]; te = g[~g.gun.isin(gunler) & g.imei.isin(set(tr.imei))]
        if tr.imei.nunique() < 2 or len(te) == 0: continue
        X = olcek(g, OZ_C + OZ_S); itr = g.index.get_indexer(tr.index); ite = g.index.get_indexer(te.index)
        m = RandomForestClassifier(200, min_samples_leaf=2, n_jobs=-1, random_state=7).fit(X[itr], tr.imei.to_numpy())
        p = m.predict(X[ite]); pay = te.imei.value_counts(normalize=True)
        rows.append(pd.DataFrame({"veh": te.imei.to_numpy(), "op": te.operator.to_numpy(), "top1": p == te.imei.to_numpy(),
                                  "sans": float((pay ** 2).sum()), "p10": 0.0}))
    Q = pd.concat(rows, ignore_index=True); s, V = ozet(Q); s.pop("precision_at_10"); s["train_days"] = gunler; return s
if BOL in ("hepsi", "etiketli"):
    R["labelled_S0"] = etiketli(D0); print("etiketli S0", R["labelled_S0"], flush=True); kaydet()
    R["labelled_S2"] = etiketli(D0[~D0.imei.isin(sen["S2_drop_ge50"])]); print("etiketli S2", R["labelled_S2"], flush=True); kaydet()
print("bitti", round(time.time() - T0), "s")
