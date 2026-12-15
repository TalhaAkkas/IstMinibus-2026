"""Open tier: short stops per km by inferred sampling regime, weekday stopping by hour, and the slowest speed cells.
Usage: python examples/05_open_tier.py /path/to/data"""
import sys
import pandas as pd

root = sys.argv[1] if len(sys.argv) > 1 else "data"
trips = pd.read_csv(f"{root}/trips.csv")
print(f"{len(trips):,} trips, {trips.line.nunique()} lines, {trips.operator.nunique()} operators")

g = trips.groupby("sampling_regime")
print("\nShort stops (<=120 s, ignition on) per km by inferred regime")
print(pd.DataFrame({"trips": g.size(), "stops_per_km": (g.n_short_stops.sum() / g.length_km.sum()).round(2)}).to_string())

wd = trips[trips.day_type == "weekday"]
h = wd.groupby("start_hour")
print("\nWeekday trips and short stops per km by start hour (5 s trips only, to compare like with like)")
w5 = wd[wd.sampling_regime == "5s"].groupby("start_hour")
print(pd.DataFrame({"trips": h.size(), "stops_per_km_5s": (w5.n_short_stops.sum() / w5.length_km.sum()).round(2)}).loc[6:21].to_string())

speed = pd.read_csv(f"{root}/speed_cells.csv")
pk = speed[(speed.day_type == "weekday") & (speed.hour == 8) & (speed.n_trips >= 30)]
print(f"\nWeekday 08:00: {len(pk)} cells with at least 30 trips; median of cell medians {pk.v_median_kmh.median():.1f} km/h")
print("Slowest ten:")
print(pk.nsmallest(10, "v_median_kmh")[["cell", "n_trips", "v_median_kmh", "v_p85_kmh", "share_below_5kmh"]].to_string(index=False))

stops = pd.read_csv(f"{root}/stop_cells.csv")
top = stops.groupby("cell").n_stops.sum().nlargest(5)
print(f"\nStop cells: {len(stops):,} rows, {stops.n_stops.sum():,} short stops; cells with most stops:")
print(top.to_string())
