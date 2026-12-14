# De-identification and residual risk

## What is protected

The vehicles are commercial minibuses on public lines, and line geometry is public knowledge. What is
sensitive is the link between a trace and a person: a vehicle may be driven by its owner, so a month of
its trips describes the working pattern and, through the speeds, the driving behaviour of an identifiable
person. The release therefore removes **vehicle identity**, not location. The data are de-identified, not
anonymous: a residual risk remains and is measured below.

## Rules (release 2)

1. **Completed trips only.** Fixes only between the line engine's *Started* and *Completed* events of a main trip.
2. **No identifiers.** `trip_id` is a keyed BLAKE2b hash; the key is not published; files are sorted by `trip_id`.
3. **Thin lines removed.** Lines with fewer than three vehicles in the month, and line-days with fewer than three.
4. **Device groups of at least five vehicles** (`build/harden_release.py`). The sampling regime can be read from the
   spacing of the fixes and acts as a quasi-identifier. Trips are kept only if operator × line × regime × reporting
   profile, and operator × regime × profile, each contain at least five vehicles. This removed 14.5% of the trips.
5. **Coarsening.** Start times shifted ±300 s and floored to the minute; fix times on a 5 s grid (removes the
   reporting jitter and most event-triggered fixes that identify devices); speeds integer km/h (removes the decimal
   grid of knot trackers); headings to 10°. The regime and profile fields are not released.

## Measured risk (ground truth, attacks use only the released files)

| Attack | Release 1 | Release 2 |
|---|---|---|
| Trips in a device group of one vehicle | 3.0% | 0 |
| Trips in a device-signature class of one vehicle | 11.4% | 3.2% |
| Most similar trip of another day on the same line is the same vehicle (device features; chance) | 32% (11%) | 23% (7%) |
| Same, driving features (speed and acceleration quantiles; chance) | 18% (11%) | 12% (7%) |
| Chaining, terminal-queue strategy, ±300 s, R = 250 m: trips correctly linked / links proposed / precision | 9.6% / 31% / 0.31 | 9.1% / 32% / 0.28 |
| Trips in correctly linked chains of ten or more; longest chain | 0.5–1.5%; 26 | 0.2–0.3%; 17 |

Chains are bounded by the one-hour search window of the chaining attack; this bound is a property of the attack,
not of the data. Fingerprints are not bounded in time. All figures are lower bounds on what a stronger adversary,
or one with side information (observed plates, operator rosters, platform or operator access to the raw data),
could achieve.

## Do not

Please do not attempt to re-identify vehicles, drivers or operators, and do not combine the data with other
sources for that purpose. If you find an attack stronger than those documented here, report it before publishing it.
