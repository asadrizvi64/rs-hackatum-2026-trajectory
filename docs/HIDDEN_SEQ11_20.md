# B3 on seq11 to seq20

Written 2026-12-14, before any of these runs finished. Results are added below the line.

## Setup

- **Method:** B3 without a scale factor, the choice of `docs/FINAL_REVIEW.md`. Code `66166b1` (the commit of the final test), settings unchanged, one run per recording on the laptop.
- The same script also writes C0 and the scaled versions. C0 is used as a second opinion. The scaled versions are not used.
- **Data:** the right videos of seq16, 18, 19 and 20 were cut off in the unpacked copy. They were unpacked again from the original zip and match its checksums, as do all other files of the 20 recordings. All videos have as many frames as time stamps.
- After an interruption the recording is run again from the start, with the same commit. Every attempt is logged.

## No scores

These recordings have no reference. Nothing below says how accurate the paths are. The checks only find recordings where B3 is less certain.

| Check | Flag if | Where the limit comes from |
|---|---|---|
| Frames with an own pose | any frame is missing | all were posed on seq01 to 10 |
| Distance B3 to C0, one rigid alignment, no scale | above 2 mm | 0.6 to 1.3 mm on nine recordings, 3.7 mm on seq10 |
| Observations in the weakest frame after the last adjustment | below 170 | 146 on seq10, 157 to 162 on the public clip where B3 failed on blurred frames, at least 675 on the others |
| Largest rotation step against the gyroscope | above 0.5 deg | to find single wrong frames |

A flag is a warning, not a correction. Nothing is tuned or repaired because of it.

---

## Results (2026-12-14)

All ten runs finished in one go, without an interruption or a failure. B3 needed 26 to 59 minutes per recording, the shared steps included.
Every frame has its own pose, and all ten files pass the format check of `make_submission.py`.

| Recording | Frames posed | B3 to C0, mm | Weakest frame, observations | Largest step against the gyroscope, deg | Median speed, m/s | Warning |
|---|---|---|---|---|---|---|
| seq11 | 602/602 | 0.49 | 924 | 0.03 | 0.06 | none |
| seq12 | 601/601 | 1.08 | 650 | 0.09 | 0.10 | none |
| seq13 | 602/602 | 1.24 | 856 | 0.06 | 0.09 | none |
| seq14 | 602/602 | 0.98 | 934 | 0.04 | 0.08 | none |
| seq15 | 602/602 | 1.03 | 677 | 0.07 | 0.09 | none |
| seq16 | 601/601 | 1.09 | 1153 | 0.03 | 0.07 | none |
| seq17 | 602/602 | 1.51 | 845 | 0.05 | 0.07 | none |
| seq18 | 602/602 | 1.00 | 1131 | 0.05 | 0.07 | none |
| seq19 | 601/601 | 2.07 | 486 | 0.27 | 0.18 | **B3 to C0** |
| seq20 | 602/602 | 0.63 | 1028 | 0.04 | 0.06 | none |

**One warning: seq19.** The distance between B3 and C0 is 2.07 mm, just above the limit of 2 mm. It is also the fastest of the ten, and has the fewest observations in its weakest frame and the largest gyroscope step.
In all of this it lies between the normal recordings and seq10 (3.76 mm, 146 observations, 0.26 deg, 0.21 m/s), except for the gyroscope step, which is as large as on seq10.

## How to read this

- **No accuracy is known for these ten.** For comparison: in the final test, the six recordings without a warning scored 1.03 to 1.91 mm, and the one with a warning (seq10) 7.91 mm. That the new ones behave the same is an expectation, not a measurement.
- **B3 and C0 use the same features and matches.** An error that both share, such as a wrong scale, gives no warning.
- **The gyroscope limit turned out to be loose.** The rules did not say how the step is computed. This was settled on the seven final-test recordings before the new ones were looked at: the gyroscope is first calibrated against the B3 rotations of the same recording (bias, 3x3 matrix, time offset). Normal recordings then stay at 0.02 to 0.05 deg and even seq10 at 0.26, so 0.5 deg only finds gross errors. The limit was not changed. A planted error of 0.6 deg in one frame was found, one of 0.3 deg was not flagged.
- **Clock of the gyroscope.** The older health score in `make_submission.py` also marks seq13 and seq15. It does not correct the clock. The gyroscope fits best with an offset of -34 ms on seq13, about one frame, and -10 ms on seq15. With that offset their residuals fall from 3.26 to 0.42 and from 1.89 to 0.57 deg/s, like the others. seq03 has the same offset of about one frame. B3 does not use the gyroscope.

Numbers: `results/hidden/checks.csv`, output hashes: `results/hidden/sha256.json`, script: `vggt_bench/no_reference_checks.py`, log: rows 181 to 200 of `results/vggt_runs.csv`.
