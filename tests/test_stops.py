"""Synthetic checks of the stop detector and the hidden-stop score. Run: python -m pytest tests  (or python tests/test_stops.py)"""
import sys
sys.path.insert(0, ".")
import numpy as np
import pandas as pd
import istminibus as im


def synthetic_trip(stop_at=(100, 130), n=60, dt=5, v_kmh=36.0):
    """A vehicle driving north at v_kmh, standing still between stop_at[0] and stop_at[1] seconds."""
    t = np.arange(n) * dt
    moving = ~((t >= stop_at[0]) & (t <= stop_at[1]))
    dist = np.concatenate([[0], np.cumsum(np.where(moving[1:], v_kmh / 3.6 * dt, 0.0))])
    return pd.DataFrame({"trip_id": "t1", "t_s": t, "lat": 41.0 + dist / 111_195.0, "lon": 29.0,
                         "speed_kmh": np.where(moving, v_kmh, np.nan), "heading_deg": 0.0, "ignition": True})


def test_one_stop_found():
    s = im.detect_stops(im.derive(synthetic_trip()))
    assert len(s) == 1
    assert 30 <= s.duration_s.iloc[0] <= 40


def test_short_stop_lost_at_15s():
    f = synthetic_trip(stop_at=(100, 104))
    assert len(im.detect_stops(im.derive(f))) == 1
    assert len(im.detect_stops(im.derive(im.thin(f, 3)))) == 0


def test_hidden_stop_flagged():
    f = im.thin(synthetic_trip(stop_at=(95, 104)), 3)       # stationary at 95 and 100 s; the 15 s track keeps 90 and 105 s
    c = im.score_pairs(im.pairs(f))
    assert c.hidden_stop.sum() == 1


if __name__ == "__main__":
    test_one_stop_found(); test_short_stop_lost_at_15s(); test_hidden_stop_flagged(); print("ok")
