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
