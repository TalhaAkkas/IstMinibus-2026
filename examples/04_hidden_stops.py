#!/usr/bin/env python3
"""Validate the hidden-stop test on 5 s tracks thinned to 15 s, then apply it to the 15 s trackers.
Usage: python examples/04_hidden_stops.py /path/to/IstMinibus-2026"""
import sys
sys.path.insert(0, ".")
import pandas as pd
import istminibus as im

root = sys.argv[1]
trips = im.load_trips(root)
smp = im.trip_sampling(root)
ref = smp[(smp.regime == "5s") & (smp.regular_share >= 0.9)]          # regular 5 s tracks as reference
parts = [im.validate_hidden_stops(f) for _, f in im.iter_fixes(root, trip_ids=ref.trip_id)]
v = pd.concat(parts).groupby("rho_max").sum()
v["precision_pct"] = 100 * v.tp / (v.tp + v.fp); v["recall_pct"] = 100 * v.tp / (v.tp + v.fn)
print(f"Validation pairs: {int(v.n_pairs.iloc[0]):,}; with a stop in between: {100 * v.n_truth.iloc[0] / v.n_pairs.iloc[0]:.1f}%")
print(v[["precision_pct", "recall_pct"]].round(1).to_string())

coarse = smp[smp.regime == "15s"]
n_pairs = n_flag = 0
for _, f in im.iter_fixes(root, trip_ids=coarse.trip_id):
    c = im.score_pairs(im.pairs(f)); c = c[c.moving]
    n_pairs += len(c); n_flag += int(c.hidden_stop.sum())
print(f"\n15 s trackers: {n_pairs:,} pairs with both ends moving, {n_flag:,} flagged as hidden stops ({100 * n_flag / max(n_pairs, 1):.1f}%)")
