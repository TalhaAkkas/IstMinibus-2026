#!/usr/bin/env python3
"""r12a — Yayımlanan noktalardan sefer başına cihaz/sürüş parmak izi özellikleri (yalnız açık dosyalar kullanılır).

Kullanım: python r12a_parmak_izi_ozellik.py [RELEASE=~/dolmus_eylul/acik_veri/release] [CIKTI_KLASOR] [SURE_S=150]
Çıktı: CIKTI_KLASOR/feat_Oxx.parquet (kaldığı yerden sürer). Sonuçlar r12b tarafından kullanılır.
"""
import sys, os, glob, time
import numpy as np, pandas as pd, pyarrow.parquet as pq
REL = os.path.expanduser(sys.argv[1]) if len(sys.argv) > 1 else os.path.expanduser("~/dolmus_eylul/acik_veri/release")
OUT = sys.argv[2] if len(sys.argv) > 2 else "r12_ozellik"; SURE = float(sys.argv[3]) if len(sys.argv) > 3 else 150
os.makedirs(OUT, exist_ok=True); T0 = time.time()
def ozellik(d):
    d = d.reset_index(drop=True)
    k, uniq = pd.factorize(d.trip_id); n = len(uniq); ilk = np.r_[True, k[1:] != k[:-1]]
    dt = np.r_[0, np.diff(d.t_s.to_numpy())].astype(float); dt[ilk] = np.nan
    lat, lon = np.radians(d.lat.to_numpy()), np.radians(d.lon.to_numpy())
    dl = np.r_[0, np.diff(lat)]; dn = np.r_[0, np.diff(lon)]
    m = 2 * 6371000 * np.arcsin(np.sqrt(np.sin(dl / 2) ** 2 + np.cos(lat) * np.cos(np.r_[lat[0], lat[:-1]]) * np.sin(dn / 2) ** 2)); m[ilk] = np.nan
    v = np.where(dt > 0, m / dt * 3.6, np.nan)
    s = d.speed_kmh.to_numpy(float); hd = d.heading_deg.to_numpy(float) if "heading_deg" in d else np.full(len(d), np.nan)
    F = pd.DataFrame({"k": k, "dt": dt, "m": m, "v": v, "s": s, "hd": hd})
    g = F.groupby("k", sort=True)
    R = pd.DataFrame({"trip_id": uniq, "n": g.size().to_numpy()})
    mod = F.dropna(subset=["dt"]).assign(dtr=lambda x: x.dt.round()).groupby(["k", "dtr"]).size().reset_index(name="c").sort_values(["k", "c"]).groupby("k").tail(1).set_index("k").dtr
    R["dt_mod"] = mod.reindex(range(n)).to_numpy(); F["dm"] = F.dt - R.dt_mod.to_numpy()[k]
    say = lambda mask: pd.Series(mask.astype(float)).groupby(k).sum().reindex(range(n), fill_value=0).to_numpy()
    nd = say(~np.isnan(dt)); ns = say(~np.isnan(s))
    R["p_dt_mod"] = say(F.dm.to_numpy() == 0) / nd; R["p_dt_arti1"] = say(F.dm.to_numpy() == 1) / nd; R["p_dt_eksi1"] = say(F.dm.to_numpy() == -1) / nd
    R["p_dt_kisa"] = say(F.dm.to_numpy() < -1) / nd; R["p_dt_uzun"] = say(F.dm.to_numpy() > 1) / nd
    R["p_hiz_bos"] = 1 - ns / R.n.to_numpy()
    with np.errstate(invalid="ignore"):
        tam = np.abs(s - np.round(s)) < 0.005; kn = s / 1.852; knot = (np.abs(kn - np.round(kn)) < 0.004) & (s > 0)
        R["p_hiz_tam"] = say(tam & ~np.isnan(s)) / np.maximum(ns, 1); R["p_hiz_knot"] = say(knot) / np.maximum(say(s > 0), 1)
        R["p_hiz_sifir"] = say(s == 0) / np.maximum(ns, 1)
        R["hiz_min_poz"] = pd.Series(np.where(s > 0, s, np.nan)).groupby(k).min().reindex(range(n)).to_numpy()
        R["p_yon_tam"] = say(np.abs(hd - np.round(hd)) < 0.005) / np.maximum(say(~np.isnan(hd)), 1); R["p_yon_bos"] = say(np.isnan(hd)) / R.n.to_numpy()
        R["p_yon_sifir"] = say(hd == 0) / R.n.to_numpy()
        R["p_konum_ayni"] = say(m == 0) / nd; R["p_bos_ve_ayni"] = say(np.isnan(s) & (m == 0)) / np.maximum(say(np.isnan(s) & ~np.isnan(m)), 1)
        R["p_bos_hareketli"] = say(np.isnan(s) & (v > 5)) / np.maximum(say(v > 5), 1)
        # raporlanan / türetilen hız oranı (hareketli parçalar): cihazın hız ölçeği ve gecikmesi
        or_ = np.where((v > 10) & (s > 0), s / np.where(v > 0, v, np.nan), np.nan)
        R["hiz_oran_med"] = pd.Series(or_).groupby(k).median().reindex(range(n)).to_numpy()
    q = F[F.v > 5].groupby("k").v.quantile([0.5, 0.9]).unstack()
    R["v50"] = q[0.5].reindex(range(n)).to_numpy(); R["v90"] = q[0.9].reindex(range(n)).to_numpy()
    # hızlanma dağılımı (ardışık türetilen hız farkı / dt): sürüş tarzı göstergesi
    a = np.r_[np.nan, np.diff(v)] / np.where(dt > 0, dt, np.nan); a[ilk] = np.nan
    qa = pd.DataFrame({"k": k, "a": a}).dropna().groupby("k").a.quantile([0.1, 0.9]).unstack()
    R["a10"] = qa[0.1].reindex(range(n)).to_numpy(); R["a90"] = qa[0.9].reindex(range(n)).to_numpy()
    R["m_med"] = pd.Series(np.where(v > 5, m, np.nan)).groupby(k).median().reindex(range(n)).to_numpy()
    return R
for f in sorted(glob.glob(f"{REL}/fixes/fixes_O*.parquet")):
    o = f"{OUT}/feat_{os.path.basename(f)[6:9]}.parquet"
    if os.path.exists(o): continue
    if time.time() - T0 > SURE: print("süre doldu; yeniden çalıştırın"); break
    t = time.time(); cols = [c for c in ["trip_id", "t_s", "lat", "lon", "speed_kmh", "heading_deg"] if c in pq.read_schema(f).names]; d = pq.read_table(f, columns=cols).to_pandas()
    if len(d) == 0: print(os.path.basename(f), "boş (tüm seferler elenmiş), atlandı", flush=True); continue
    R = ozellik(d); R.to_parquet(o + ".tmp"); os.replace(o + ".tmp", o)
    print(os.path.basename(f), len(d), "nokta", len(R), "sefer", round(time.time() - t, 1), "s", flush=True)
print("bitti")
