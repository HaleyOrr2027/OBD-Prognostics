# Pi test drives

Recordings from our own Raspberry Pi logger (ELM327 adapter), logged by Will and Rhea.

| File | Date (UTC) | Length | Notes |
|---|---|---|---|
| pi_test1.csv | 2026-11-13 | 520 s | |
| pi_test2.csv | 2026-11-15 | 496 s | First 8 rows carry a stale Nov 13 clock (the Pi corrected its clock after boot); timing uses MONOTONIC_SEC, so labels are unaffected |
| pi_test3.csv | 2026-11-15 | 508 s | |

Each drive starts with a sync rev in Park (protocol in `docs/data_collection_protocol.md`).
Logged signals: RPM, speed, coolant, manifold pressure, module voltage, trouble codes. Throttle and engine load are not logged yet.

Label them:

```
python scripts/label_pi_drive.py data/pi_drives/pi_test1.csv data/pi_drives/pi_test2.csv data/pi_drives/pi_test3.csv
```
