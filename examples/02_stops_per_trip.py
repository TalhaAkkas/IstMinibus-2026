#!/usr/bin/env python3
"""Stops per trip and per kilometre by sampling regime. Usage: python examples/02_stops_per_trip.py /path/to/IstMinibus-2026"""
import sys
sys.path.insert(0, ".")
import pandas as pd
import istminibus as im

root = sys.argv[1]
trips = im.load_trips(root).merge(im.trip_sampling(root)[["trip_id", "regime"]], on="trip_id").set_index("trip_id")
parts = []
for op, f in im.iter_fixes(root):
    s = im.detect_stops(im.derive(f))
    s = s[s.ignition & (s.duration_s <= 120)]                       # short stops with the ignition on
    parts.append(s.groupby("trip_id").agg(n_stops=("duration_s", "size"), stopped_s=("duration_s", "sum")))
    print(f"{op}: {len(s):,} short stops", flush=True)
n = pd.concat(parts).reindex(trips.index).fillna(0)
trips = trips.join(n)
g = trips.groupby("regime")
out = pd.DataFrame({"trips": g.size(), "stops_per_km": g.n_stops.sum() / g.length_km.sum(),
                    "median_stops_per_trip": g.n_stops.median(),
                    "median_share_of_time_stopped": (trips.stopped_s / trips.duration_s).groupby(trips.regime).median()})
print("\n" + out.loc[["5s", "10s", "15s"]].round(3).to_string())
print(f"\nAll trips: median {trips.n_stops.median():.0f} short stops, one every "
      f"{trips.length_km.sum() * 1000 / trips.n_stops.sum():.0f} m")
