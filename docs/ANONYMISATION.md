# De-identification and risk under the evaluated attacks

## What is protected

The vehicles are commercial minibuses on public lines, and line geometry is public knowledge. What is
sensitive is the link between a trace and a person: a vehicle may be driven by its owner, so a month of
its trips describes the working pattern and, through the speeds, the driving behaviour of an identifiable
person. The release therefore removes **vehicle identity**, not location. The data are de-identified, not
anonymous: risk remains and is reported below for the attacks that were evaluated.

## Rules (release 3)

1. **Completed trips only.** Fixes only between the line engine's *Started* and *Completed* events of a main trip.
2. **No identifiers.** `trip_id` is a keyed BLAKE2b hash; the key is not published; files are sorted by `trip_id`.
3. **Thin lines removed.** Lines with fewer than three vehicles in the month, and line-days with fewer than three.
4. **Device groups of at least five vehicles.** Operator × line × sampling regime × reporting profile, and
   operator × regime × profile, must each contain at least five vehicles. The regime and profile are not fields.
5. **Harmonised device behaviour.** Start times shifted ±300 s and floored to the minute; fix times on a 5 s grid;
   speeds integer km/h and empty below 5 km/h for every tracker; heading not released.
6. **Rare device signatures removed.** Trips whose discrete device signature (modal interval, speed resolution,
   empty-speed behaviour, lowest speed, event-triggered fixes, empty headings, speed scale) within their device
   group is shared by fewer than five vehicles are removed.

Rules 4–6 removed 20.5% of the trips of rule 3; the losses are larger for 15 s and continuously reporting
trackers and for a few lines (12 lines lost more than half of their trips, 3 lines all of them).

## Risk under the evaluated attacks (ground truth; attacks use only the released files)

| Attack | Release 2 | Release 3 |
|---|---|---|
| Trips in a device-signature class of one vehicle | 3.2% | 0 |
| Vehicles with more than half of their trips in such a class | 20 | 0 |
| Most similar trip of another day on the same line is the same vehicle: device features (chance) | 23% (7%) | 18% (7%) |
| — vehicles for which this holds for at least half of their trips | — | 44 of 497 (12 above 80%) |
| — driving features only (chance) | 12% (7%) | 10% (7%) |
| Clustering a line's trips into as many clusters as it has vehicles: vehicle–line combinations isolated | 4.0% | 1.7% |
| Chaining, terminal queue, ±300 s, R = 250 / 1000 m: trips correctly linked | 9.1 / 10.1% | 7.8 / 8.9% |
| — five realisations of the time shift | — | 7.7–7.8 / 8.8–9.0% |
| — chaining guided by fingerprints instead of queue order | — | 2.5 / 3.6% |
| Trips in correct chains of ten or more; longest chain | 0.2–0.3%; 17 | 0.01–0.04%; 20 |

Chains are bounded by the one-hour search window of the chaining attack; this is a property of the attack, not
of the data. Fingerprints are not bounded in time: for the 44 vehicles above, a large part of their trips can be
grouped across the month by device behaviour (mainly the timing of their fixes and the behaviour of their speed
field). All figures are lower bounds: stronger attacks, or an adversary with side information such as observed
plates, operator rosters or access to the raw platform data, can link more.

## Licence and conditions

The data are licensed CC BY 4.0. The licence does not allow additional restrictions, so the request below is a
request, not a condition of the licence and not a protection measure:

**Please do not attempt to re-identify vehicles, drivers or operators, and do not combine the data with other
sources for that purpose.** If you find an attack stronger than those documented here, please report it to the
data publisher before publishing it. Requests to withdraw data can be sent to the contact in `README.md`; withdrawn
trips are removed from the next release.
