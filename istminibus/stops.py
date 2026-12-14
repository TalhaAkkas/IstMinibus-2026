"""Stop extraction as used in the article, applied trip by trip.

A fix is stationary if (a) the tracker speed is empty or at most V_DEVICE and (b) the slower of the two
speeds implied by the neighbouring positions is at most V_DERIVED. Consecutive stationary fixes form a
stop; a gap longer than MAX_GAP, a change of ignition state or a new trip ends it. The duration is the
span between the first and last stationary fix plus half of the adjacent sampling intervals.

Difference from the article: the article runs the detector on continuous vehicle tracks. Here every trip
is processed on its own, so a stop that begins before the trip's first fix or ends after its last fix is
cut at the trip boundary.
"""
import numpy as np
import pandas as pd

V_DEVICE = 3.0     # km/h; trackers omit zero speeds, an empty speed counts as zero
V_DERIVED = 5.0    # km/h; at least one neighbouring segment must be slower than this
MAX_GAP = 60       # s; a longer gap splits a stop


def haversine_m(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = (np.asarray(x, float) for x in (lat1, lon1, lat2, lon2))
    p1, p2 = np.radians(lat1), np.radians(lat2)
    h = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6_371_000.0 * np.arcsin(np.sqrt(h))


def derive(f):
    """Add dt_s, v_prev, v_next and dt_next (speeds implied by neighbouring fixes of the same trip)."""
    f = f.sort_values(["trip_id", "t_s"]).reset_index(drop=True)
    new = f.trip_id.ne(f.trip_id.shift())
    dt = f.t_s.diff().astype(float).where(~new)
    d = pd.Series(haversine_m(f.lat.shift(), f.lon.shift(), f.lat, f.lon)).where(~new)
    f["dt_s"] = dt
    f["v_prev"] = (d / dt * 3.6).where(dt > 0)
    last = f.trip_id.ne(f.trip_id.shift(-1))
    f["v_next"] = f.v_prev.shift(-1).where(~last)
    f["dt_next"] = f.dt_s.shift(-1).where(~last)
    return f


def detect_stops(f):
    """Stops of the fixes returned by derive(). One row per stop."""
    f = f.copy()
    device = f.speed_kmh.isna() | (f.speed_kmh <= V_DEVICE)
    derived = np.fmin(f.v_prev.fillna(np.inf), f.v_next.fillna(np.inf)) <= V_DERIVED
    f["stationary"] = device & derived
    new = f.trip_id.ne(f.trip_id.shift())
    broken = new | (f.dt_s > MAX_GAP)
    f["seg"] = (f.stationary.ne(f.stationary.shift()) | f.ignition.ne(f.ignition.shift()) | broken).cumsum()
    g = f[f.stationary].groupby("seg")
    s = pd.DataFrame({
        "trip_id": g.trip_id.first(), "t_first": g.t_s.first(), "t_last": g.t_s.last(),
        "dt_before": g.dt_s.first(), "dt_after": g.dt_next.last(),
        "lat": g.lat.median(), "lon": g.lon.median(), "n_fixes": g.size(), "ignition": g.ignition.first(),
    })
    pad_before = s.dt_before.where(s.dt_before <= MAX_GAP, 0).fillna(0) / 2
    pad_after = s.dt_after.where(s.dt_after <= MAX_GAP, 0).fillna(0) / 2
    span = (s.t_last - s.t_first).astype(float)
    s["duration_s"] = span + pad_before + pad_after
    s["lower_s"] = span
    s["upper_s"] = span + 2 * (pad_before + pad_after)
    return s.reset_index(drop=True)
