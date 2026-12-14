#!/usr/bin/env python3
"""Print the open-data numbers quoted in the article from release/SUMMARY.json and release/linkage_risk.json.
Usage: python build/print_paper_values.py <release folder>"""
import json, sys
K = sys.argv[1].rstrip("/")
S = json.load(open(f"{K}/SUMMARY.json")); R = json.load(open(f"{K}/linkage_risk.json")); Y = S["released"]
print("INPUT   :", S["input"])
print("RULES   :", "lines removed", S["rule_min_vehicles_per_line"]["n_lines_removed"], "| trips removed (line)",
      S["rule_min_vehicles_per_line"]["n_trips_removed"], "| trips removed (line-day)", S["rule_min_vehicles_per_line_day"]["n_trips_removed"])
print(f"RELEASED: {Y['n_trips']:,} trips | {Y['n_operators']} operators | {Y['n_lines']} lines | {Y['n_fixes']:,} fixes | "
      f"{Y['km_total'] / 1e6:.2f} M km | {Y['hours_total']:,.0f} h")
print(f"          median {Y['km_median']:.1f} km, {Y['minutes_median']:.1f} min, {Y['fixes_median']:.0f} fixes | sub-trips {Y['n_subtrips']:,} | "
      f"checkpoints {Y['n_checkpoints']} | {Y['size_mb']} MB")
print(f"          regime {Y['sampling_regime']} | continuous {100 * Y['reporting_profile'].get('continuous', 0) / Y['n_trips']:.1f}% | "
      f"speed empty {100 * Y['share_speed_empty']:.1f}% | days {Y['first_day']}..{Y['last_day']}")
print(f"SUCCESSOR: median gap {R['median_gap_s'] / 60:.1f} min | within 250 m {100 * R['share_successors_within_250m']:.1f}% | "
      f"median distance {R['median_successor_distance_m']:.0f} m | true successors {R['n_true_successors']:,}")
print("\nTable (fifo):   R    J  precision  linked%  chains>=10%  longest  p99 | nearest linked% | no candidate%")
for D in R["settings"].values():
    f, n = D["fifo"], D["nearest"]
    print(f"            {D['R_m']:>5.0f} {D['J_s']:>4}   {f['precision']:.2f}     {100 * f['share_trips_linked']:5.1f}     "
          f"{100 * f['share_trips_in_chains_ge10']:4.1f}       {f['chain_max']:>3}     {f['chain_p99']:.0f}  |  "
          f"{100 * n['share_trips_linked']:5.1f}  |  {100 * D['candidates']['share_none']:.0f}")
