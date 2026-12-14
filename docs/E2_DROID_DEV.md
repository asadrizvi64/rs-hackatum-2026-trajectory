# E2. Stereo DROID-SLAM on the three development recordings (seq01, seq03, seq06)

Written 2026-12-13, before DROID-SLAM was run on any R&S recording. Results are added below the line at the end and nothing above it is changed afterwards.
Labels: **M** measured, **D** derived, **H** hypothesis.

## Why

On one public clip stereo DROID-SLAM reached 0.80 mm without a fitted scale (E1, `docs/E1_ESSIO.md`). That says nothing about our recordings. The question here is whether the same program, unchanged, agrees better with the R&S reference than our backend B3.

It does not reopen the decision of `docs/FINAL_REVIEW.md`, and it is development data only: these three recordings were used many times to develop B3.

## Setup

- Recordings: seq01, seq03, seq06, 601 stereo pairs each, 960x600, 30 Hz, rectified by the camera software. seq02, 04, 05, 07, 08, 09 and 10 are not used.
- **DROID:** `vggt_bench/droid_stereo.py` exactly as in E1 (commit `2dfd39f` of DROID-SLAM, EuRoC settings, 512x320, every second frame tracked, the others filled in by the network). Nothing is tuned. Positions are multiplied once by the calibrated baseline / 0.10 (0.4996), because DROID-SLAM assumes a baseline of 0.10 m. No other scale factor.
- Three complete runs per recording on one cluster GPU. The references are not on the cluster.
- **Baseline B3:** the complete runs that exist from 2026-12-12 and 13 (one on seq01, two on seq03, two on seq06), scored again by the same script. No scale factor.
- **C0** for context: five mappings of one match database per recording.
- Score: official rule, one SE(3) alignment, no scale, missing poses carried forward, all 601 frames. Two independent scorers. Script: `vggt_bench/droid_dev_score.py`, written before the runs.

## Questions and rules

| ID | Question | Rule |
|---|---|---|
| E2a | Does DROID-SLAM reach 1 mm? | per recording: yes only if all three runs are below 1 mm with all 601 poses |
| E2b | Is it better than B3? | per recording: better if all three runs beat every B3 run and the gain between the medians is above 0.08 mm (the limit of the final test). Worse by the same rule the other way. Otherwise: no difference |
| E2c | Overall | **candidate** if better on all three, **not better** if better on none, otherwise **mixed** |

**Diagnostics, they use the reference and decide nothing:** the score with the best scale of each recording, the score of frames 45 and later, and the part of the error that DROID and B3 have in common. The common part is the mean product of the two error vectors after each path was aligned to the reference. It contains the error of the reference and every error both methods share through the same images and the same calibration. So it is an upper limit for the reference, not a measurement of it.

## Expected (H)

- E2a: no on all three. E2b: worse than B3 on all three. The input has about half the resolution of B3, the stereo baseline is 50 mm instead of 75 mm as in E1, and every second pose is filled in without stereo.
- I predicted a miss in E1 as well and was wrong.

## What happens next

- **Candidate:** the question whether it replaces B3 needs recordings whose references were never opened. It is put to the user and not adopted here.
- **Mixed or not better:** B3 stays, no further DROID-SLAM runs on these recordings.
- No setting is changed after the scores are seen.

## What it cannot show

- A lower score is better agreement with a reference that is wrong at some frames, not proof of better tracking.
- Three recordings used for development cannot confirm anything.

---

## Results

Cluster job 2403711 on 2026-12-13, one A100, 6.5 min for all nine runs. Code `19a67c5`, weights `46476ef6…`. Nine of nine runs finished, every frame has a pose. Hashes: `results/droid_dev/sha256.txt`. All numbers: `results/droid_dev/scores.json`.

| Recording | Method | Position RMSE, mm, every run (M) | Median | P95, mm | Orientation, deg | Best scale | RMSE with it, mm | RMSE frames 45+, mm |
|---|---|---|---|---|---|---|---|---|
| seq01 | DROID | 1.819 / 1.820 / 1.823 | 1.820 | 2.96 | 0.490 | 0.9966 | 1.738 | 1.665 |
| seq01 | B3 | 1.761 | 1.761 | 2.76 | 0.477 | 0.9962 | 1.646 | 1.613 |
| seq01 | C0 | 1.855 / 1.851 / 1.864 / 1.866 / 1.844 | 1.855 | 2.88 | 0.462 | 0.9962 | 1.753 | 1.739 |
| seq03 | DROID | 1.285 / 1.297 / 1.304 | 1.297 | 2.25 | 0.528 | 0.9936 | 1.020 | 1.082 |
| seq03 | B3 | 1.126 / 1.128 | 1.127 | 2.10 | 0.498 | 0.9956 | 0.987 | 0.900 |
| seq03 | C0 | 1.504 / 1.532 / 1.535 / 1.529 / 1.574 | 1.532 | 2.34 | 0.489 | 0.9913 | 1.074 | 1.435 |
| seq06 | DROID | 1.475 / 1.470 / 1.470 | 1.470 | 2.30 | 0.209 | 0.9917 | 1.028 | 1.490 |
| seq06 | B3 | 1.409 / 1.415 | 1.412 | 2.27 | 0.314 | 0.9923 | 1.013 | 1.439 |
| seq06 | C0 | 1.853 / 1.844 / 1.859 / 1.856 / 1.866 | 1.856 | 2.89 | 0.377 | 0.9909 | 1.453 | 1.900 |

The last three columns use the reference and are diagnostics.

**Verdicts by the rules above**

| ID | seq01 | seq03 | seq06 | Overall |
|---|---|---|---|---|
| E2a, below 1 mm | no | no | no | **not met** |
| E2b, against B3 | no difference (0.059 mm worse) | worse (0.170 mm) | no difference (0.058 mm worse) | **E2c: not better** |

**Prediction:** E2a was right. E2b was right on seq03 only. On seq01 and seq06 DROID-SLAM is behind B3 in every run, but by less than the limit of 0.08 mm.

**Run time (M):** 12.5 to 19.3 s per recording on an A100, plus 8.6 to 10.3 s for loading, 4.97 GB of GPU memory. B3 takes 2917 s on the laptop CPU (seq06, clean timing). The machines differ, so this is not a comparison of the methods.

### DROID-SLAM and B3 agree with each other much better than with the reference

Distance between paths, RMSE in mm (M). The rows between methods use one rigid alignment, no scale (`results/droid_dev/pairs.json`).

| | seq01 | seq03 | seq06 |
|---|---|---|---|
| DROID to B3 | **0.43** | **0.36** | **0.37** |
| C0 to B3 | 0.83 | 0.84 | 0.94 |
| DROID to the reference | 1.82 | 1.30 | 1.47 |
| B3 to the reference | 1.76 | 1.13 | 1.41 |
| Correlation of the errors of DROID and B3 | 0.97 | 0.96 | 0.97 |
| Best scale, DROID / B3 | 0.9966 / 0.9962 | 0.9936 / 0.9956 | 0.9917 / 0.9923 |

- The common part of the error is 1.76, 1.18 and 1.42 mm, about as large as the whole error of B3 (M, rule of the diagnostics above). With the best scale for each path it is 1.66, 0.99 and 0.99 mm.
- The two programs share no code for features, matching or optimisation. One follows dense image motion with a network at 512x320, the other matches single points at 960x600 and solves a bundle adjustment.
- **Reading (D):** most of the distance to the reference is not an error of one particular method. It belongs to the reference, or to what both methods share: the images, the camera calibration and the baseline.
- **Not shown:** which of the two it is. Two methods with the same wrong calibration would also agree. Only an independent measurement can decide.
- The correlation and the pair distances were added after the scores were seen. The common part was fixed before.

### Other observations, after the scores (H)

- DROID-SLAM is better than C0 on all three by 0.04, 0.24 and 0.39 mm. This was not a question of the card.
- Its orientation on seq06 is better than that of B3 (0.209 against 0.314 deg), on seq01 and seq03 slightly worse.

### Decision

**Not better: B3 stays, no further DROID-SLAM runs on these recordings,** as fixed above. The result supports the decision of `docs/FINAL_REVIEW.md`: a third kind of method ends near the same path and the same scores, so the accuracy of the reference and of the calibration has to be settled first.
