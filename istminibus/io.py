"""Loading the released tables."""
from pathlib import Path
import pandas as pd


def load_trips(root):
    """One row per trip (trips.parquet)."""
    return pd.read_parquet(Path(root) / "trips.parquet")


def operators(root):
    """Operator codes that have a fix file, e.g. ['O01', 'O02', ...]."""
    return sorted(p.stem.split("_", 1)[1] for p in (Path(root) / "fixes").glob("fixes_O*.parquet"))


def load_fixes(root, operator, columns=None):
    """Fixes of one operator, sorted by trip_id and t_s."""
    return pd.read_parquet(Path(root) / "fixes" / f"fixes_{operator}.parquet", columns=columns)


def iter_fixes(root, trip_ids=None, columns=None):
    """Yield (operator, fixes) per operator file; optionally restricted to a set of trip_ids.

    The fix table has about 49 million rows, so analyses should work operator by operator
    and aggregate counts instead of concatenating everything.
    """
    keep = set(trip_ids) if trip_ids is not None else None
    for op in operators(root):
        f = load_fixes(root, op, columns)
        if keep is not None:
            f = f[f.trip_id.isin(keep)]
        if len(f):
            yield op, f


def trip_sampling(root, operators_=None):
    """Sampling regime of every trip, inferred from its fixes (release v2 has no regime field).

    Returns one row per trip with median_dt_s, regime ('5s', '10s', '15s'; thresholds 7.5 and 12.5 s, as in the
    article) and regular_share, the share of intervals equal to the trip's median interval. Trips of 5 s trackers
    with regular_share >= 0.9 serve as the high-rate reference in the sampling examples.
    """
    import numpy as np
    parts = []
    for op, f in iter_fixes(root, columns=["trip_id", "t_s"]):
        if operators_ is not None and op not in operators_:
            continue
        dt = f.t_s.diff().where(f.trip_id.eq(f.trip_id.shift()))
        g = pd.DataFrame({"trip_id": f.trip_id, "dt": dt}).dropna().groupby("trip_id").dt
        med = g.median()
        reg = (pd.DataFrame({"trip_id": f.trip_id, "dt": dt}).dropna().assign(m=lambda x: x.trip_id.map(med))
               .assign(eq=lambda x: x.dt == x.m).groupby("trip_id").eq.mean())
        parts.append(pd.DataFrame({"median_dt_s": med, "regular_share": reg}).assign(operator=op))
    out = pd.concat(parts).reset_index()
    out["regime"] = np.where(out.median_dt_s < 7.5, "5s", np.where(out.median_dt_s < 12.5, "10s", "15s"))
    return out
