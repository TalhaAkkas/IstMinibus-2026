#!/usr/bin/env python3
"""Recall of 5 s reference stops after thinning to 10, 15, 30 and 60 s.
Usage: python examples/03_downsampling_recall.py /path/to/IstMinibus-2026"""
import sys
sys.path.insert(0, ".")
import pandas as pd
import istminibus as im

root = sys.argv[1]
trips = im.load_trips(root)
smp = im.trip_sampling(root)
ref = smp[(smp.regime == "5s") & (smp.regular_share >= 0.9)]          # regular 5 s tracks as reference
print(f"{len(ref):,} trips with regular 5 s reporting ({ref.operator.nunique()} operators)")
parts = []
for op, f in im.iter_fixes(root, trip_ids=ref.trip_id):
    parts.append(im.recall_after_thinning(f)); print(op, f"{len(f):,} fixes", flush=True)
r = pd.concat(parts).groupby(["interval_s", "duration_class"], sort=False).sum()
r["recall_pct"] = 100 * r.n_found / r.n_ref
print("\nReference stops per class:", r.xs(10, level="interval_s").n_ref.to_dict())
print("\nRecall (%) by sampling interval and stop duration:")
print(r.recall_pct.unstack("duration_class").round(1).to_string())
