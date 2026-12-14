#!/usr/bin/env python3
"""r14 — Nadir cihaz imzası sınıflarındaki seferleri belirle (yayın v3 için eleme listesi).

İmza, r12b'deki ayrık cihaz imzasıyla aynıdır; saldırganın rejimi ve profili bildiği varsayılır (en kötü durum).
Grup = operatör × rejim × profil × hat × imza; grubu K'dan az araç içeren seferler elenir.
Kullanım: python r14_imza_eleme.py OZELLIK_KLASORU K CIKTI_LISTESI [KOK=~/dolmus_eylul]
"""
import sys, os, glob
import numpy as np, pandas as pd
FEAT, K, OUT = sys.argv[1], int(sys.argv[2]), sys.argv[3]
KOK = os.path.expanduser(sys.argv[4]) if len(sys.argv) > 4 else os.path.expanduser("~/dolmus_eylul")
L = pd.read_parquet(f"{KOK}/acik_veri/private/linkage_detail.parquet")[["trip_id", "imei", "op"]]
F = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{FEAT}/feat_*.parquet"))], ignore_index=True)
T = pd.read_parquet(f"{KOK}/acik_veri/release/trips.parquet")[["trip_id", "operator", "line", "reporting_profile", "sampling_regime"]]
D = L.merge(T, on="trip_id").merge(F, on="trip_id"); D["veh"] = D.op + "|" + D.imei
sig = (D.operator + "|" + D.sampling_regime + "|" + D.reporting_profile + "|" + D.line + "|" + D.dt_mod.round().astype(int).astype(str) + "|"
       + np.where(D.p_hiz_tam > 0.9, "tam", np.where(D.p_hiz_tam < 0.3, "ondalik", "karisik")) + "|" + np.where(D.p_hiz_bos < 0.02, "bos0", "bos+") + "|"
       + np.where(D.hiz_min_poz.fillna(0) >= 4, "taban5", "taban1") + "|" + np.where(D.p_dt_kisa > 0.03, "olay+", "olay0") + "|"
       + np.where(D.p_yon_bos > 0.05, "yonbos+", "yonbos0") + "|" + np.where(D.hiz_oran_med.fillna(1) < 0.75, "knotham", "kmh"))
D["k"] = sig.map(D.groupby(sig).veh.nunique())
for kk in (2, 3, 5):
    x = D.k < kk; v = pd.DataFrame({"veh": D.veh, "x": x}).groupby("veh").x.mean()
    print(f"K={kk}: elenecek sefer {x.sum()} (%{100 * x.mean():.2f}), etkilenen araç {(v > 0).sum()}, seferlerinin >=%50'si elenen araç {(v >= .5).sum()}")
tek = D.k == 1; v = pd.DataFrame({"veh": D.veh, "t": tek}).groupby("veh").t.mean()
print(f"eleme öncesi tek araçlı: {tek.sum()} sefer, >=%50'si tanınan araç {(v >= .5).sum()}")
ex = D.trip_id[D.k < K]
open(OUT, "w").write("\n".join(ex) + "\n"); print("yazıldı", OUT, len(ex))
