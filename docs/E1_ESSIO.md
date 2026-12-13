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
