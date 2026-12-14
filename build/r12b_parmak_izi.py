#!/usr/bin/env python3
"""r12b — Parmak izi saldırısı: yayımlanan seferler cihaz/sürüş özellikleriyle araca göre gruplanabiliyor mu?

Saldırgan yalnız açık dosyaları görür (operatör kodu, hat kodu, örnekleme rejimi, raporlama profili, noktalar).
Gerçek araç kimliği yalnız değerlendirme için kullanılır (acik_veri/private/linkage_detail.parquet).

Kullanım: python r12b_parmak_izi.py [KOK=~/dolmus_eylul] [CIKTI=KOK/revizyon/cikti]
"""
import sys, os, json
import numpy as np, pandas as pd
KOK = os.path.expanduser(sys.argv[1]) if len(sys.argv) > 1 else os.path.expanduser("~/dolmus_eylul")
OUT = sys.argv[2] if len(sys.argv) > 2 else f"{KOK}/revizyon/cikti"
rng = np.random.default_rng(7)
# isteğe bağlı: 3. argüman özellik dosyası ya da feat_*.parquet klasörü, 4. argüman çıktı adı eki (ör. _v2)
FEAT = sys.argv[3] if len(sys.argv) > 3 else f"{KOK}/acik_veri/private/trip_features.parquet"; EK = sys.argv[4] if len(sys.argv) > 4 else ""
import glob as _g
L = pd.read_parquet(f"{KOK}/acik_veri/private/linkage_detail.parquet")
F = pd.concat([pd.read_parquet(x) for x in sorted(_g.glob(f"{FEAT}/feat_*.parquet"))], ignore_index=True) if os.path.isdir(FEAT) else pd.read_parquet(FEAT)
# gruplama alanları her zaman v1 seferlerinden alınır: v2'de bu alanlar yok, ama rejim nokta aralığından çıkarılabildiği için
# saldırganın bunları bildiği varsayılır (en kötü durum)
T = pd.read_parquet(f"{KOK}/acik_veri/release/trips.parquet")[["trip_id", "operator", "line", "start_time", "reporting_profile", "sampling_regime", "duration_s", "length_km"]]
D = L[["trip_id", "imei", "t0"]].merge(T, on="trip_id").merge(F, on="trip_id")  # iç birleşim: v2 ise yalnız tutulan seferler
D["gun"] = D.start_time.str[:10]; D["grp"] = D.operator + "|" + D.sampling_regime + "|" + D.reporting_profile
R = {"n_sefer": len(D), "n_arac": int(D.imei.nunique())}

# --- taban: saldırganın parmak izi olmadan bildiği anonimlik kümesi
def kume_buyuklugu(key):
    k = D.groupby(key).imei.nunique(); return D[key].map(k) if isinstance(key, str) else D.merge(k.rename("k").reset_index(), on=key).k
D["hatgrp"] = D.grp + "|" + D.line
for ad, key in [("operator_rejim_profil", "grp"), ("ayrica_hat", "hatgrp")]:
    k = D[key].map(D.groupby(key).imei.nunique())
    R[f"k_{ad}"] = dict(medyan=float(k.median()), p10=float(k.quantile(.1)), pay_k1=float((k == 1).mean()), pay_k_le2=float((k <= 2).mean()), pay_k_le4=float((k <= 4).mean()))

# --- 1) ayrık cihaz yapılandırma imzası (sefer başına hesaplanır)
sig = (D.dt_mod.round().astype(int).astype(str) + "|" + np.where(D.p_hiz_tam > 0.9, "tam", np.where(D.p_hiz_tam < 0.3, "ondalik", "karisik")) + "|"
       + np.where(D.p_hiz_bos < 0.02, "bos0", "bos+") + "|" + np.where(D.hiz_min_poz.fillna(0) >= 4, "taban5", "taban1") + "|"
       + np.where(D.p_dt_kisa > 0.03, "olay+", "olay0") + "|" + np.where(D.p_yon_bos > 0.05, "yonbos+", "yonbos0") + "|" + np.where(D.hiz_oran_med.fillna(1) < 0.75, "knotham", "kmh"))
D["sig"] = D.hatgrp + "|" + sig
k = D.sig.map(D.groupby("sig").imei.nunique())
R["k_imza"] = dict(sinif=int(D.sig.nunique()), medyan=float(k.median()), p10=float(k.quantile(.1)), pay_k1=float((k == 1).mean()), pay_k_le2=float((k <= 2).mean()), pay_k_le4=float((k <= 4).mean()))
# bir aracın seferleri kaç imzaya dağılıyor (imza kararlılığı)
ana = D.groupby("imei").sig.agg(lambda x: x.value_counts(normalize=True).iloc[0]); R["imza_kararlilik_medyan"] = float(ana.median())
_v = pd.DataFrame({"imei": D.imei, "t": (k == 1)}).groupby("imei").t.mean()
R["k_imza"].update(arac_tek_ge50=int((_v >= .5).sum()), arac_tek_gt0=int((_v > 0).sum()), arac_tek_max=float(_v.max()))
print(json.dumps({k_: R[k_] for k_ in R if k_.startswith("k_") or k_.startswith("imza")}, indent=1))

# --- 2) sürekli özelliklerle en yakın komşu: aynı operatör-rejim-profil-hat içinde, FARKLI gündeki en yakın sefer aynı araç mı?
OZ_C = ["p_dt_mod", "p_dt_arti1", "p_dt_eksi1", "p_dt_kisa", "p_dt_uzun", "p_hiz_bos", "p_hiz_tam", "hiz_min_poz", "p_yon_bos", "p_konum_ayni", "p_bos_ve_ayni", "p_bos_hareketli", "hiz_oran_med", "m_med"]
OZ_S = ["v50", "v90", "a10", "a90"]
def nn(cols, etiket, anahtar="hatgrp", K10=10):
    """En yakın komşu saldırısı. Her sefer için başka günlerin seferleri arasında en benzeri (top-1) ve en benzer 10'u (precision@10).
    Rastlantı: grubun içindeki araç paylarının karelerinin toplamı (rastgele seçilen bir seferin aynı araca ait olma olasılığı)."""
    rows = []; satir = []
    for key, g in D.groupby(anahtar):
        if g.imei.nunique() < 2 or len(g) < 20: continue
        X = g[cols].to_numpy(float); med = np.nanmedian(X, 0); X = np.where(np.isnan(X), med, X)
        lo, hi = np.percentile(X, 1, 0), np.percentile(X, 99, 0); X = np.clip(X, lo, hi); sd = X.std(0); sd[sd == 0] = 1; X = (X - X.mean(0)) / sd
        v = g.imei.to_numpy(); gun = g.gun.to_numpy(); n = len(g); op = g.operator.to_numpy()
        pay = pd.Series(v).value_counts(normalize=True); sans_g = float((pay ** 2).sum())
        for a in range(0, n, 1500):
            d2 = (X[a:a + 1500] ** 2).sum(1)[:, None] + (X ** 2).sum(1)[None, :] - 2 * X[a:a + 1500] @ X.T
            d2[gun[a:a + 1500, None] == gun[None, :]] = np.inf          # aynı günün seferleri dışlanır
            m = d2.shape[0]; kk = min(K10, n - 1)
            idx = np.argpartition(d2, kk - 1, axis=1)[:, :kk]
            dd = d2[np.arange(m)[:, None], idx]; order = np.argsort(dd, axis=1); idx = idx[np.arange(m)[:, None], order]; dd = dd[np.arange(m)[:, None], order]
            fin = np.isfinite(dd)
            same = (v[idx] == v[a:a + m, None]) & fin
            ok = fin[:, 0]
            p10 = same.sum(1) / np.maximum(fin.sum(1), 1)
            rows.append(pd.DataFrame({"veh": v[a:a + m], "op": op[a:a + m], "ok": ok, "top1": same[:, 0], "p10": p10, "sans": sans_g})[ok])
        satir.append((key, n, g.imei.nunique()))
    Q = pd.concat(rows); V = Q.groupby("veh").agg(n=("top1", "size"), acc=("top1", "mean"), p10=("p10", "mean"), sans=("sans", "mean"))
    V = V[V.n >= 20]
    O = Q.groupby("op").agg(acc=("top1", "mean"), sans=("sans", "mean"))
    r = dict(n_sefer=int(len(Q)), dogruluk=float(Q.top1.mean()), sans=float(Q.sans.mean()), precision_at_10=float(Q.p10.mean()), grup=len(satir),
             arac_n=int(len(V)), arac_dogruluk_medyan=float(V.acc.median()), arac_dogruluk_p90=float(V.acc.quantile(.9)), arac_dogruluk_max=float(V.acc.max()),
             arac_dogruluk_ge50=int((V.acc >= .5).sum()), arac_dogruluk_ge80=int((V.acc >= .8).sum()), arac_p10_max=float(V.p10.max()),
             operator_dogruluk_min=float(O.acc.min()), operator_dogruluk_max=float(O.acc.max()),
             ci95=[float(x) for x in np.percentile([Q.top1.to_numpy()[np.random.default_rng(i).integers(0, len(Q), len(Q))].mean() for i in range(200)], [2.5, 97.5])])
    print(etiket, r, flush=True); return r
R["nn_cihaz"] = nn(OZ_C, "NN cihaz özellikleri (hat içi)")
R["nn_surus"] = nn(OZ_S, "NN sürüş özellikleri (hat içi)")
R["nn_hepsi"] = nn(OZ_C + OZ_S, "NN hepsi (hat içi)")
R["nn_hepsi_hatsiz"] = nn(OZ_C + OZ_S, "NN hepsi (operatör-rejim-profil içi)", "grp")

# --- 3) denetimsiz kümeleme: hat içindeki seferleri k = araç sayısı (lines.csv'de yayımlanıyor) kümeye ayır
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score
sat = []
for key, g in D.groupby("hatgrp"):
    nv = g.imei.nunique()
    if nv < 2 or len(g) < 5 * nv: continue
    X = g[OZ_C + OZ_S].to_numpy(float); med = np.nanmedian(X, 0); X = np.where(np.isnan(X), med, X)
    lo, hi = np.percentile(X, 1, 0), np.percentile(X, 99, 0); X = np.clip(X, lo, hi); sd = X.std(0); sd[sd == 0] = 1; X = (X - X.mean(0)) / sd
    lab = KMeans(nv, n_init=2, random_state=7).fit_predict(X.astype(np.float32)); v = g.imei.to_numpy()
    ct = pd.crosstab(lab, v); saf = ct.max(axis=1).sum() / len(g)                       # küme saflığı
    # araç başına: en büyük kümesi seferlerinin ne kadarını topluyor ve o küme ne kadar saf
    yakala = (ct.max(axis=0) / ct.sum(axis=0)); kume_saf = ct.max(axis=0).to_numpy() / ct.loc[ct.idxmax(axis=0)].sum(axis=1).to_numpy()
    sat.append(dict(grup=key, n=len(g), arac=nv, ari=adjusted_rand_score(v, lab), saflik=saf, sans_saflik=float(pd.Series(v).value_counts(normalize=True).max()),
                    arac_tanindi=int(((yakala >= 0.5) & (kume_saf >= 0.8)).sum())))
K = pd.DataFrame(sat); K.to_csv(f"{OUT}/r12b_kumeleme{EK}.csv", index=False)
R["kumeleme"] = dict(grup=len(K), sefer=int(K.n.sum()), arac=int(K.arac.sum()), ari_agirlikli=float((K.ari * K.n).sum() / K.n.sum()), saflik_agirlikli=float((K.saflik * K.n).sum() / K.n.sum()),
                     sans_saflik=float((K.sans_saflik * K.n).sum() / K.n.sum()), arac_tanindi=int(K.arac_tanindi.sum()), arac_tanindi_pay=float(K.arac_tanindi.sum() / K.arac.sum()),
                     ari_medyan=float(K.ari.median()), ari_p90=float(K.ari.quantile(.9)))
print(R["kumeleme"])
json.dump(R, open(f"{OUT}/r12b_parmak_izi{EK}.json", "w"), ensure_ascii=False, indent=1)
