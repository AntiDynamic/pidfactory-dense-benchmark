# Rejected advanced composition requests

This is a record of three exact seeded synthesis requests for 20–32 equipment and 8, 9, and 12 routes. None passed the final visual and artifact gates; no image from this batch is accepted as benchmark evidence.

The run used `scripts/build_advanced_composition_showcase.py` with the requests recorded in `manifest.json`. It found:

- Seed 701, 9 routes: final image validation reported clipped or unreadable labels.
- Seed 700, 12 routes: final image validation reported clipped labels, false junctions, and multiple unauthorized pipe contacts.
- Seed 703, 8 routes: final image validation reported clipped or unreadable labels.

The report also retains a separate known router-conflict probe. Validation was not weakened. These failures show that the current expanded topology contracts outpace the fixed 5,000 × 1,200 rendering target. A compact hierarchical layout is still required before these requested structures can be accepted.
