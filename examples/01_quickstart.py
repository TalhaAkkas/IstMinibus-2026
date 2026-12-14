#!/usr/bin/env python3
"""Load the data set and print an overview. Usage: python examples/01_quickstart.py /path/to/IstMinibus-2026"""
import sys
sys.path.insert(0, ".")
import istminibus as im

root = sys.argv[1]
trips = im.load_trips(root)
print(f"{len(trips):,} trips, {trips.operator.nunique()} operators, {trips.line.nunique()} lines")
print(f"{trips.length_km.sum():,.0f} km, {trips.duration_s.sum() / 3600:,.0f} h, {trips.n_fixes.sum():,} fixes")
print("\nTrips by day type:")
print(trips.day_type.value_counts().to_string())
print("\nMedian trip by line (ten busiest lines):")
top = trips.groupby("line").agg(trips=("trip_id", "size"), km=("length_km", "median"),
                                minutes=("duration_s", lambda s: s.median() / 60)).sort_values("trips", ascending=False).head(10)
print(top.round(1).to_string())

op = im.operators(root)[0]
fixes = im.load_fixes(root, op)
one = fixes[fixes.trip_id == fixes.trip_id.iloc[0]]
print(f"\nFirst trip of {op}: {len(one)} fixes, speed empty in {one.speed_kmh.isna().mean():.0%} of them")
print(one.head(8).to_string(index=False))
