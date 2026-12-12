# Research state, camera trajectory (Task 1)

Updated 2026-12-12. Read this first in a new session and check the numbers against `results/vggt_runs.csv`.
Labels: **M** measured, **D** derived, **E** estimate, **H** hypothesis.

## Objective and protocol

- One 6-DOF left-camera pose per video frame. Output: timestamp in ms, position in m, quaternion x y z w. Any method is allowed.
- Official score: position RMSE after one rigid SE(3) alignment per recording, no scale correction, missing poses carried forward. Two scorers agree to 1e-13 mm.
- Target: below 1 mm. The final task is seq11 to seq20, without reference. The other ten recordings are for testing.
- Development: seq01, 03, 06. Historical: seq02, 04. Fresh and untouched: seq05, 07, 08, 09, 10. Nothing is frozen yet.

## Strongest reproducible result (development, not confirmatory)

B backend (stereo points, then bundle adjustment with the calibrated rig) plus a right-camera correction (C3) estimated on the other two recordings. Vision only, CPU only.

| Position RMSE, mm (M) | seq01 | seq03 | seq06 |
|---|---|---|---|
| C0, five runs, mean ± sd | 1.856 ± 0.009 | 1.535 ± 0.025 | running (three runs: 1.844 to 1.859) |
| B2 | 1.767 | 1.126 | 1.408 |
| B2 + C3, leave one recording out | 1.654 | 1.041 | 1.311 |
| B2 x fixed scale, leave one recording out (exploratory) | 1.685 | 1.005 | 1.109 |
| B2 x one frozen scale 0.9947, IN-SAMPLE (exploratory) | 1.665 | 0.996 | 1.056 |

The scale factors come from reference trajectories. In the leave-one-out rows every recording gets a different factor (0.9940, 0.9942, 0.9959). A frozen method has one factor. The best factors differ by 0.0021 (sd) between recordings, so a new recording is expected to be off by about 0.0024, which adds 0.3 to 0.4 mm in quadrature (D).

## Where the remaining error is

Checked by an independent reviewer and by separate tests on 2026-12-12. Earlier versions of this section claimed too much; see the corrections below.

**First 45 frames, 7.5% of a recording (M, B2 + C3).** The official score always includes them.

| | seq01 | seq03 | seq06 |
|---|---|---|---|
| Official RMSE, mm | 1.654 | 1.041 | 1.311 |
| RMSE of the first 45 frames, same alignment | 3.146 | 2.396 | 0.967 |
| RMSE of the other frames, same alignment | 1.469 | 0.841 | 1.335 |
| RMSE of the other frames, aligned again without the first 45 | 1.453 | 0.819 | 1.334 |
| Share of the squared error in the first 45 frames | 27% | 40% | 4% |

On seq01 and seq03 the reference repeats its first pose, moves in uneven steps and turns by 1 to 2 deg near frame 40. Gyroscope and accelerometer contradict that and agree with the images. seq06 does not show it.

**Who is wrong after frame 45? By time scale.** Share of the image-reference difference that belongs to the reference. The sensor calibration was fitted on one half of a recording and tested on the other, once with reference rotations and once with image rotations: 12 tests per time scale (`results/diag_attribution_heldout.json`).

| Half span | Mean share | Range | Chance spread | Reading |
|---|---|---|---|---|
| 0.1 s | 0.92 | 0.89 to 0.95 | 0.05 | reference (M) |
| 0.2 s | 0.92 | 0.86 to 0.97 | 0.06 | reference (M) |
| 0.4 s | 1.00 | 0.67 to 1.31 | 0.19 | mostly the reference (M) |
| 0.6 s | 1.27 | 0.42 to 2.34 | 0.42 | not decided |
| 1.0 s | 1.93 | -0.52 to 4.77 | 1.27 | not decided |

- **These fast errors are a small part of the score:** about 0.14 to 0.25 mm2 of 1.1 to 2.7 mm2. They must not be extended to the whole trajectory.
- **Slow errors:** only the reviewer's revisit test speaks. It registers stereo frames directly that see the same place at least 100 frames apart: reference share 0.96 to 1.01 (±0.05). It uses the same images and calibration as B2, so it is not independent of a camera error.
- **Scale is not attributed.** It can be our camera, its baseline or the reference.

**Corrections (2026-12-12)**

- "Calibration fixes the right camera" was too strong. C3 acts almost only as a change of size: after removing scale, B2 and B2 + C3 differ by 0.06 to 0.09 mm. A fixed scale does better on average (1.267 against 1.336 mm) and C3 adds nothing to it (1.268 mm).
- C3 raises the P95 error of seq01 from 2.76 to 2.90 mm. This comes from the first 45 frames: in the other frames P95 falls from 2.52 to 2.35 mm.
- "No method can score below 0.4 to 0.6 mm" had no sound basis. With a perfect scale the present trajectories score 1.65, 0.99 and 1.01 mm (B2).
- The same end point from every start shows one stable solution. It does not show that the solution is right.
- The gyroscope test fixed rotations hard and ignored the accelerometer. It does not rule out a joint visual-inertial solution.

## Decisions

| Direction | Evidence | Decision | What would reverse it |
|---|---|---|---|
| Better start poses (B1, B3, B4, static) | all end within 0.08 mm of B2; 8 runs on 2 to 3 recordings | **STOP** for accuracy. Keep B3 as the cheap start | a recording where the cheap start fails |
| VGGT-1B, VGGT-Omega | 16.8 and 6.0 mm alone on seq01, no effect after refinement | **STOP** | a need for a start where features fail |
| Gyroscope rotations (C5) | no gain in 4 runs, gyroscope only is worse | **suspended** | evidence of a rotation error in the images |
| Long-range matches (C4) | no gain on 2 recordings | **STOP** | |
| Right-camera calibration (C3) | better on all three recordings, but only as a change of scale | passed its test, meaning under review with T2 | T2 shows a stable calibration that transfers |
| Fixed scale factor (C1) | best scale differs: 0.998 on seq01, 0.993 on seq06 | on hold until calibration is understood | |

## Known limitations

- The camera software wrote a slightly different `calibration.json` for seq02, seq04 and seq06. seq01 and seq03 share one file. The correction may therefore belong to one session and not to the camera.
- Runtimes in the log are too high, because several jobs shared the laptop. A clean comparison is still missing.
- One static start stopped with an unexplained ValueError. It did not return in six runs.
- seq03 in the README (1.43 mm) is better than all five repeats of the same pipeline.
- How the reference was measured, and how accurate it is, is unknown. This is a question for the organisers.

## Where things are

Code: `vggt_bench/`. Run log: `results/vggt_runs.csv`. Protocol draft: `docs/PREREG_VGGT.md`. Active work: `tasks.md`.
