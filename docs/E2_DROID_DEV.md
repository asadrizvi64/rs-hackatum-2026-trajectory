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
