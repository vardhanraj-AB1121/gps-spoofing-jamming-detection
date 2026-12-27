# Dataset report

## GeoLife (real motion)
- usable 1 Hz tracks: **36308**, total **6899.0 h**, users: 117
- speed classes (by median speed): walk: 16878, slow: 10728, fast: 8702
- transport labels available (user 010 only): walk: 2861, bus: 2164, bike: 1459, car: 585, train: 504, subway: 466, taxi: 280, airplane: 10, boat: 2, run: 1
- speed: median 3.5 m/s, p95 26.9 m/s, max 55.8 m/s; stopped (<0.5 m/s) 14% of the time

## Smartphone Decimeter (real GPS noise + real sensors)
- 1 Hz tracks: **121**, total **61.8 h**; collections: 48; phones: ['Mi8', 'Pixel4', 'Pixel4Modded', 'Pixel4XL', 'Pixel4XLModded', 'Pixel5', 'SamsungS20Ultra']
- tracks with real IMU / C/N0 / AGC / satellite counts: **121**
- real GPS error vs smoothed reference (what the detector must live with): std per axis **18.33 / 14.00 m**, median 1.80 m, p95 7.7 m, p99 13.3 m, max 8361 m
- seconds where position-differenced speed differs from the reference speed by more than 5 / 10 / 20 m/s: 4.20% / 0.97% / 0.249%
- real GPS glitches (error above 10 / 20 / 50 / 100 m): 2.45% / 0.35% / 0.08% / 0.03% of seconds; tracks with at least one error above 20 m: 64 of 121
- lag-1 autocorrelation of the GPS error: 0.74 (simulation assumed 0 - real errors drift slowly)
- real sensors (121 phone logs): mean C/N0 32.1 dB-Hz, mean AGC nan dB, mean satellites in view 22.8
- phone yaw vs track heading: after removing the constant mounting offset the spread is **74 deg** (too noisy to use directly as INS heading - the replay builds INS from the reference path plus noise)

## What each file type is used for
| Data | Used for |
|---|---|
| GeoLife `.plt` (1,824 files) | real vehicle/pedestrian motion: stops, turns, speed changes |
| GeoLife `labels.txt` | transport mode (only user 010 has it in this subset) |
| `baseline_locations_test/train.csv` | **real GPS positions with real noise** (~45+ trips, 1 Hz) |
| `*_GnssLog.txt` | real IMU (gyro, accel, orientation), C/N0 and AGC per second (for the ML step) |
| `*_derived.csv` | satellite count per second |
| `*.20o / .21o` RINEX | not used: same signals as the GnssLog, and we do not recompute positions |
| `sample_submission.csv`, `metadata/*` | not used (competition files) |