"""Helpers for the IstMinibus-2026 open data set (IstMinibus-2026: De-identified GNSS Trips of Istanbul's Hail-and-Ride Minibuses)."""
from .io import load_trips, load_fixes, operators, iter_fixes, trip_sampling
from .stops import derive, detect_stops, haversine_m
from .sampling import thin, recall_after_thinning
from .hidden import pairs, score_pairs, validate_hidden_stops

__version__ = "2.0.0"
