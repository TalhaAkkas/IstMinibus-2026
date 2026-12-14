"""Hidden-stop test: did the vehicle stop between two fixes at which it was moving?

For two consecutive fixes with speeds v1, v2 and time difference dt, a vehicle that kept moving would
cover about d0 = (v1 + v2) / 2 * dt. With d the distance actually covered and eps a GNSS allowance,
rho = (d + eps) / d0. A small rho means that the vehicle covered much less ground than its end speeds
imply, i.e. that it slowed down, stopped and accelerated again in between.
"""
import numpy as np
import pandas as pd
from .stops import derive, haversine_m
from .sampling import thin, _BIG

V_MIN = 3.0      # km/h; both end fixes must be at least this fast
EPS_M = 5.0      # m; GNSS allowance
RHO_MAX = 0.6    # default decision threshold


def pairs(f):
    """Consecutive ignition-on fixes of the same trip, 0 < dt <= 60 s."""
    f = f[f.ignition].sort_values(["trip_id", "t_s"])
    g = f.groupby("trip_id")
    c = pd.DataFrame({"trip_id": f.trip_id, "t1": g.t_s.shift(), "t2": f.t_s,
                      "v1": g.speed_kmh.shift().fillna(0), "v2": f.speed_kmh.fillna(0),
                      "lat1": g.lat.shift(), "lon1": g.lon.shift(), "lat2": f.lat, "lon2": f.lon})
    c = c[c.t1.notna()].copy()
    c["dt"] = c.t2 - c.t1
    c["d"] = haversine_m(c.lat1, c.lon1, c.lat2, c.lon2)
    return c[(c.dt > 0) & (c.dt <= 60)]


def score_pairs(c, rho_max=RHO_MAX):
    """Add rho, moving (both ends >= V_MIN) and hidden_stop (moving and rho < rho_max)."""
    v1, v2 = c.v1 / 3.6, c.v2 / 3.6
    moving = (c.v1 >= V_MIN) & (c.v2 >= V_MIN)
    rho = (c.d + EPS_M) / ((v1 + v2) / 2 * c.dt)
    return c.assign(rho=rho, moving=moving, hidden_stop=moving & (rho < rho_max))


def validate_hidden_stops(f5, step=3, dt_range=(14, 16), thresholds=(0.3, 0.4, 0.5, 0.6, 0.7, 0.8), base_interval_s=5):
    """Validate the test on 5 s tracks thinned to 15 s; the skipped fixes give the truth.

    Returns one row per threshold with n_pairs, n_truth, tp, fp, fn (sum over operators, then
    precision = tp / (tp + fp), recall = tp / (tp + fn)).
    """
    f5 = f5[f5.ignition]
    f5 = derive(f5.assign(trip_id=pd.factorize(f5.trip_id)[0]))
    f5["stationary"] = (f5.speed_kmh.fillna(0) <= V_MIN) & (f5.v_prev.fillna(99) <= 5)
    c = score_pairs(pairs(thin(f5, step)))
    c = c[c.moving & c.dt.between(*dt_range)]
    key = f5.trip_id.to_numpy() * _BIG + f5.t_s.to_numpy()
    cs = np.concatenate([[0], np.cumsum(f5.stationary.to_numpy())])
    i1 = np.searchsorted(key, c.trip_id.to_numpy() * _BIG + c.t1.to_numpy(), side="right")
    i2 = np.searchsorted(key, c.trip_id.to_numpy() * _BIG + c.t2.to_numpy(), side="left")
    truth = (cs[i2] - cs[i1]) > 0
    rows = []
    for r in thresholds:
        p = (c.rho < r).to_numpy()
        rows.append(dict(rho_max=r, n_pairs=int(len(c)), n_truth=int(truth.sum()), tp=int((p & truth).sum()),
                         fp=int((p & ~truth).sum()), fn=int((~p & truth).sum())))
    return pd.DataFrame(rows)
