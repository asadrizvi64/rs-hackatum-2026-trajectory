# E1. Stereo DROID-SLAM and our pipeline on a public benchmark (ESS-IO)

Written 2026-12-13, before any estimator was run on ESS-IO. Results are added below the line at the end and nothing above it is changed afterwards.
Labels: **M** measured, **D** derived, **E** estimate, **H** hypothesis.

## Why

All our evidence comes from one camera and one reference of unknown accuracy. ESS-IO (Zhang et al., IJCARS 2026, doi 10.1007/s11548-026-03625-z) has hand-held stereo clips of about 20 s with an optical tracker as reference. Its paper reports 0.9 mm for stereo DROID-SLAM on one clip, but with a fitted scale. Our score allows no scale fit.

This experiment is separate from the frozen final test. It uses no R&S recording and no R&S scale factor.

## Data (M)

| | Left1Dil | Left2Dil |
|---|---|---|
| Image pairs, 1280x800, 20 Hz | 377 | 432 |
| Pairs inside the time span of the reference | 368 | 430 |
| Published stereo DROID-SLAM, fitted scale | 0.9 mm, 1.88 deg | 4.0 mm, 6.65 deg |
| Conditions in the paper | mild blur, moving background, no occlusion | moderate blur, moving background, partial occlusion |

- Dataset scripts: `peetzha/ess-io-dataset` at `8865751`. DROID-SLAM: `princeton-vl/DROID-SLAM` at `2dfd39f`.
- **Frame of the reference: camera, not marker.** The README of the dataset describes marker poses. The files for the left and the right camera are 74.97 mm and 0.86 deg apart in every sample, as in the stereo calibration (74.89 mm, 0.86 deg). Marker poses could not do that. No offset is applied.
- **The reference has its own error.** Its left-to-right offset differs from the stereo calibration by 0.10, 0.58 and 0.34 mm. So the marker-to-camera offsets, or the stereo calibration, are wrong by some tenths of a millimetre. Effect on the score: unknown.
- **The published stereo calibration does not fit the clips exactly.** Median epipolar error 0.51 and 0.52 px (at a focal length of 500 px), the paper reports 0.19 px. A correction of 0.12 deg and 2.5 mm found on one clip lowers the error of the other to 0.28 and 0.34 px. This test cannot see an error of the angle between the cameras in the horizontal plane, and that angle sets the scale.

## Setup

- One set of images for both estimators: rectified with the published calibration (OpenCV, linear interpolation, focal length 495.9 px), stored without loss in the R&S format.
- Reference interpolated to the image times between neighbours at most 6 ms apart. No extrapolation. Pairs outside the reference are processed but cannot be scored.
- Score: official rule, one SE(3) alignment, no scale, missing poses carried forward. Two independent scorers.

| Method | Content | Runs |
|---|---|---|
| DROID | stereo, 512x320, all settings from `test_euroc.py`, every second frame tracked and the others filled in by the network, positions x 0.07489 / 0.10 | 3 per clip |
| C0 | our present pipeline with the frozen settings, no scale factor | 3 per clip, matching rebuilt |
| B3 | stereo odometry start and stereo-first bundle adjustment with the frozen settings, no scale factor | on each C0 database |

The paper does not say which DROID-SLAM settings it used beyond "default". The EuRoC ones are chosen because the data have that format.

## Questions and rules

| ID | Question | Rule |
|---|---|---|
| E1a | Does stereo DROID-SLAM reach 1 mm without a fitted scale on Left1Dil? | yes only if the median of three runs is below 1 mm with all frames posed. Runs on both sides of 1 mm: unstable |
| E1b | Is the published result reproduced? | yes if the median with fitted scale is 0.6 to 1.2 mm on Left1Dil and 3 to 5 mm on Left2Dil |
| E1c | Which estimator is better? | judged per clip, with and without fitted scale. A difference counts only if all three runs of one method are better than all three of the other |
| E1d | Is the scale error a property of the published calibration? | supported if DROID and B3 need the same scale within 0.5% on a clip, and that scale is more than 1% from 1 |

## Expected (H)

- E1a: no. An error of 0.1 deg in the horizontal angle between the cameras, the size seen in the other directions, changes the disparity by 0.9 px of about 40 px. That is 2% of scale, roughly 1 to 2 mm on these paths.
- E1b: yes on Left1Dil, open on Left2Dil.
- E1c: open.
- E1d: yes.

## What it cannot show

- Two clips of one camera are not a ranking of methods.
- A good or bad result here says nothing about the accuracy of the R&S reference.
- If E1d is supported, scores without fitted scale measure the calibration of the dataset and not the methods.

## Follow-up

At most one, chosen after the result. Nothing from MAC-VO, MomentBA, OKVIS2-X or TwinFocus is started before that.

---

## Results

All 18 runs finished on 2026-12-13: DROID on one cluster A100 (job 2403693), C0 and B3 on the laptop CPU (runs 160 to 177). Code `545f22d`, the files of C0 and B3 are identical to the frozen commit `66166b1`. Scoring script `509b670`, unchanged since before the first result. All numbers: `results/essio/scores.json`, one row per run: `results/essio/run_record.csv`.

**Left1Dil** (published stereo DROID-SLAM with fitted scale: 0.9 mm, 1.88 deg)

| Method | Position RMSE, mm, runs 1 to 3 (M) | Median | Median with fitted scale | Scale | Orientation, deg | P95, mm | Poses of 377 |
|---|---|---|---|---|---|---|---|
| **DROID** | 0.796 / 0.794 / 0.795 | **0.795** | 0.720 | 1.0087 | 0.843 | 1.64 | 377 / 377 / 377 |
| C0 | 1.301 / 1.200 / 1.221 | 1.221 | 1.198 | 1.0029 | 1.080 | 1.84 | 377 / 377 / 377 |
| B3 | 1.352 / 1.347 / 1.247 | 1.347 | 1.302 | 0.9939 | 1.601 | 1.68 | 377 / 377 / 377 |

**Left2Dil** (published stereo DROID-SLAM with fitted scale: 4.0 mm, 6.65 deg)

| Method | Position RMSE, mm, runs 1 to 3 (M) | Median | Median with fitted scale | Scale | Orientation, deg | P95, mm | Poses of 432 |
|---|---|---|---|---|---|---|---|
| **DROID** | 3.631 / 3.680 / 3.796 | **3.680** | 3.560 | 1.0199 | 5.339 | 7.75 | 432 / 432 / 432 |
| C0 | 11.693 / 7.870 / 23.336 | 11.693 | 11.630 | 0.9745 | 3.636 | 12.53 | 431 / 430 / 431 |
| B3 | 8.304 / 13.800 / 12.924 | 12.924 | 11.771 | 0.9385 | 4.318 | 9.72 | 430 / 429 / 428 |

### Verdicts by the rules above

| ID | Verdict | My expectation |
|---|---|---|
| E1a, below 1 mm without fitted scale on Left1Dil | **yes** | no: wrong. The scale error is 0.9%, not the assumed 2% |
| E1b, published result reproduced | **yes** on both clips | yes / open |
| E1c, which estimator is better | **DROID** on both clips, with and without fitted scale, against C0 and B3 | open |
| E1d, scale error belongs to the published calibration | **not supported** on either clip. DROID and B3 need scales that differ by 1.5% and 8.7% | yes: wrong |

- **The published result:** holds. With fitted scale 0.72 and 3.56 mm against 0.9 and 4.0 mm in the paper.
- **Transfer to our score, without fitted scale:** holds on these clips, 0.80 and 3.68 mm.
- **Transfer to the R&S recordings:** does not hold. There DROID-SLAM scores 1.82, 1.30 and 1.47 mm and is not better than B3 (E2, `docs/E2_DROID_DEV.md`).
- **Regression of DROID:** its orientation on Left2Dil is worse than that of C0 and B3 (5.34 against 3.64 and 4.32 deg).

### Why our pipeline loses here (looked at after the scores, exploratory)

A few blurred frames make most of its error (`results/essio/where.json`, `why.json`).

| | Left1Dil DROID | C0 | B3 | Left2Dil DROID | C0 | B3 |
|---|---|---|---|---|---|---|
| Median error of a frame, mm, three runs (M) | 0.58 / 0.58 / 0.58 | 0.59 / 0.58 / 0.58 | 0.57 / 0.57 / 0.56 | 1.26 / 1.27 / 1.24 | 3.47 / 3.03 / 3.92 | 1.77 / 1.50 / 1.96 |
| Largest error, mm | 2 | 8 to 12 | 9 to 10 | 22 to 25 | 65 to 403 | 69 to 164 |
| Share of the worst 2% of frames in the squared error | 11% | 51 to 58% | 57 to 60% | 46 to 50% | 65 to 95% | 80 to 95% |

- In a typical frame of Left1Dil all three methods are equally good.
- The bad frames are mostly the same in every run. On Left1Dil the worst ones (154 to 156) are among the 2% least sharp of the clip and have 459 to 595 keypoints, the median frame has 3080. On Left2Dil the worst frames have 117 to 1398 keypoints, the median frame 2907.
- Nothing in B3 holds a frame in place when its matches are few or wrong: it solves every frame on its own and has no motion model. C1 has a repair step for single frames, B3 does not.
- DROID-SLAM also has its largest errors at the start and the end of Left2Dil (frames 1 to 7, 429, 430).

**Does this matter for the R&S recordings?** On the ten known ones hardly: every frame of B3 keeps at least 675 observations, except on seq10, where the weakest frame has 146. On Left1Dil the weakest frame had 157 to 162, on Left2Dil 0 to 11. The hidden recordings are unknown.

### Deviations and limits

- **The images were not bit-identical.** The card says one set of images for both estimators. They were rectified separately on the cluster (OpenCV 4.11) and the laptop (5.1). In the eight frame pairs compared the difference was 0.15 to 0.26 grey levels RMS, at most 5. Calibration, time stamps and references were identical. An effect of the size seen here is not plausible, but it was not tested.
- C0 and B3 use settings made for the R&S camera. They were not adapted to these clips, and neither was DROID-SLAM.
- The outputs of DROID were hashed before scoring, those of C0 and B3 only afterwards (`results/essio/sha256.txt`).
- Two clips of one camera. The reference has an error of some tenths of a millimetre itself. No claim about physical accuracy below 1 mm.
- Run times are from different machines: DROID 10 to 21 s on an A100 plus 17 to 21 s for loading, C0 50 to 63 min and B3 55 to 69 min on a laptop CPU. Peak RAM was not measured.

### Decision

**One follow-up is proposed, not started: DROID-SLAM unchanged on seq10.** It is the only R&S recording where our own methods disagree clearly (C0 and B3 3.74 mm apart) and the one with the weakest frames, so it is the closest R&S case to Left2Dil. If DROID-SLAM ends near B3 there as well, B3 is sound on fast recordings and the reference is the open question. If it does not, B3 is not safe on recordings of this kind. seq10 has already been scored in the final test, so the result is exploratory.

MAC-VO, MomentBA, OKVIS2-X and TwinFocus are not started.
