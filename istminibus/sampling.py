"""Down-sampling experiment: how many stops of a 5 s track survive at a coarser sampling interval?"""
import numpy as np
import pandas as pd
from .stops import derive, detect_stops

CLASSES = [(0, 10, "<10 s"), (10, 20, "10-20 s"), (20, 30, "20-30 s"), (30, 60, "30-60 s"), (60, 120, "60-120 s")]
_BIG = 10_000_000      # larger than any t_s; builds a key that orders stops by trip and time


def thin(f, step):
    """Keep every step-th fix of each trip (step 3 turns a 5 s track into a 15 s track)."""
    f = f.sort_values(["trip_id", "t_s"])
    return f[f.groupby("trip_id").cumcount() % step == 0]


def recall_after_thinning(f, steps=(2, 3, 6, 12), base_interval_s=5):
    """Counts of reference stops (full track) that are still found after thinning.

    f: fixes of trips recorded at the base interval. A reference stop counts as found if a stop of the
    thinned track overlaps its interval, widened by half a sampling interval on both sides.
    Returns one row per (interval, duration class) with n_ref and n_found, so that results of several
    operators can be summed before the recall is computed.
    """
    codes, _ = pd.factorize(f.trip_id)
    f = f.assign(trip_id=codes)                       # integer trip codes, shared by reference and thinned tracks
    ref = detect_stops(derive(f)); ref = ref[ref.ignition].reset_index(drop=True)
    a0 = ref.t_first - ref.dt_before.fillna(0) / 2
    a1 = ref.t_last + ref.dt_after.fillna(0) / 2
    rows = []
    for step in steps:
        d = detect_stops(derive(thin(f, step))); d = d[d.ignition]
        found = np.zeros(len(ref), bool)
        if len(d) and len(ref):
            k0 = d.trip_id.to_numpy() * _BIG + d.t_first.to_numpy()
            o = np.argsort(k0); k0 = k0[o]; s1 = d.t_last.to_numpy()[o]; tr = d.trip_id.to_numpy()[o]
            j = np.searchsorted(k0, ref.trip_id.to_numpy() * _BIG + a1.to_numpy(), side="right") - 1
            jj = np.clip(j, 0, None)
            found = (j >= 0) & (tr[jj] == ref.trip_id.to_numpy()) & (s1[jj] >= a0.to_numpy())
        for lo, hi, name in CLASSES + [(0, 120.000001, "all <=120 s")]:
            sel = ((ref.duration_s >= lo) & (ref.duration_s < hi)).to_numpy()
            rows.append(dict(interval_s=base_interval_s * step, duration_class=name,
                             n_ref=int(sel.sum()), n_found=int(found[sel].sum())))
    return pd.DataFrame(rows)
