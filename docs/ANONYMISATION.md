# De-identification and risk under the evaluated attacks (release 3.1)

## What is protected

The vehicles are commercial minibuses on public lines, and line geometry is public knowledge. What is
sensitive is the link between a trace and a person: a vehicle may be driven by its owner, so a month of
its trips describes the working pattern and, through the speeds, the driving behaviour of an identifiable
person. The release therefore removes **vehicle identity**, not location. The data are de-identified, not
anonymous: risk remains and is reported below for the attacks that were evaluated.

## Rules

Trajectory tier (controlled access):

1. **Completed trips only.** Fixes only between the line engine's *Started* and *Completed* events of a main trip.
2. **No identifiers.** `trip_id` is a keyed BLAKE2b hash; the key is not published; files are sorted by `trip_id`.
3. **Thin lines removed.** Lines with fewer than three vehicles in the month, and line-days with fewer than three.
4. **Device groups of at least five vehicles.** Operator × line × sampling regime × reporting profile, and
   operator × regime × profile, must each contain at least five vehicles. The regime and profile are not fields.
5. **Harmonised device behaviour.** Start times shifted by a uniform offset within ±300 s and then floored to the
   minute (the released start lies between 359 s before and 300 s after the true one); fix times on a 5 s grid;
   speeds integer km/h and empty below 5 km/h for every tracker; heading not released.
6. **Rare device signatures removed.** Trips whose discrete device signature (modal interval, speed resolution,
   empty-speed behaviour, lowest speed, event-triggered fixes, speed scale) within their device group is shared by
   fewer than five vehicles are removed.

Open tier (CC BY 4.0), derived from the trajectory tier:

7. **No positions or minute-level times of trips.** Trip records carry the date and the hour of the start, minutes
   and km (0.1 km), and stop counts.
8. **Cells of at least five vehicles.** Speed cells (geohash-6) and stop cells (geohash-7) per day type and hour are
   released only if at least five vehicles contribute to them.

Rules 4–6 removed 20.5% of the 193,093 trips left by rule 3. The losses are not random: 32% of the trips of 15 s
trackers and 35% of those of continuously reporting trackers were removed, against 12% for 10 s trackers; 3 lines
lost all of their trips and 12 more than half. **The removed 15 s trips stopped much less often** (1.05 short stops
per km against 2.39 for the released ones), so released 15 s stop rates are 22% higher than those of all 15 s trips.

## Risk under the evaluated attacks

Ground truth from the private trip-to-vehicle mapping. All figures are lower bounds.

### Trajectory tier

| Attack | Result |
|---|---|
| Discrete device-signature class of fewer than five vehicles | none (by rule 6) |
| Most similar trip of another day (line and device group) is the same vehicle: device features | 18.3% (chance 7.0%); 95% interval over vehicles 16.9–19.8%, over operators 13.5–24.8% |
| — driving features only | 10.2% |
| — vehicles (of 497 with ≥20 trips) above 50% / 80% | 44 / 12 |
| Random forest trained on trips of 1–3 September labelled with their vehicle (plates observed at terminals), applied to later trips | 23.7% (chance 9.3%); 73 of 466 vehicles above 50%, 28 above 80% |
| Chaining, terminal queue, ±300 s, R = 250 / 1000 m: trips correctly linked | 7.8 / 8.9% (five shift realisations: 7.7–7.8 / 8.8–9.0%) |
| Chaining guided by fingerprints | 2.5 / 3.6% |
| Clustering a line's trips into as many clusters as it has vehicles: vehicle–line combinations isolated | 1.7% |

**Suppressing exposed vehicles does not remove the risk** (matching with device features; labelled attack):

| Vehicles removed | Trips lost | Lines losing ≥ half | Matching: correct; vehicles >50% / >80% | Labelled: correct; vehicles >50% / >80% |
|---|---|---|---|---|
| none | 0 | 0 | 18.3%; 44 / 12 | 23.7%; 73 / 28 |
| 12 (>80%) | 1.3% | 0 | 17.4%; 35 / 2 | — |
| 44 (>50%) | 6.2% | 2 | 15.5%; 14 / 4 | 21.1%; 45 / 11 |
| matched trips of the 44 | 4.3% | 0 | 15.0%; 6 / 0 | — |
| 67 (repeated until none >50%) | 8.8% | 5 | 14.4%; 0 / 0 | — |

The exposure is carried by the trajectory itself: without any speed-field feature, matching finds 16.5%; with position
and driving features alone 13.9% (16 vehicles above 50%). This is why the trajectories are shared only under the
agreement in `ACCESS.md`.

### Open tier

| Attack | Result |
|---|---|
| Chaining: random choice among the trips of the operator that start in the hour of a trip's end or the next (median 48 candidates) | 2.0% of all trips correctly linked |
| Most similar trip of another day (line and regime) by minutes, km, stops, stopped minutes, checkpoints and start hour | 10.2% (chance 7.0%); 2 of 496 vehicles above 50% |
| Random forest on labelled trips of 1–3 September | 12.9% (chance 9.3%); 17 of 465 vehicles above 50%, 1 above 80% |

A point attack remains possible in both tiers: someone who knows where a vehicle was at a given time can look for
its trip among the trips of that line and hour.

## Withdrawn versions

Versions 2.0.0, 2.0.1, 2.0.2, 3.0 and 3.0.1 published trajectories openly (2.x with weaker rules; 3.0 and 3.0.1
archived the 2.x data by mistake). They were withdrawn and the removal of their files from Zenodo was requested.
Copies downloaded before the withdrawal cannot be recalled.

## Licence and conditions

The open tier is licensed CC BY 4.0. The licence does not allow additional restrictions, so the request below is a
request, not a condition of the licence and not a protection measure:

**Please do not attempt to re-identify vehicles, drivers or operators, and do not combine the data with other
sources for that purpose.** If you find an attack stronger than those documented here, please report it to the
data publisher before publishing it. The trajectory tier is shared only under the data use agreement in `ACCESS.md`.
Requests to withdraw data can be sent to the contact in `README.md`; withdrawn trips are removed from the next
release, and recipients of the trajectory tier are asked to delete them.
