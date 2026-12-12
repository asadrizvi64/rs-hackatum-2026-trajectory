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
| C0, five runs, mean ± sd | 1.856 ± 0.009 | 1.535 ± 0.025 | running |
| B2 | 1.767 | 1.126 | 1.408 |
| B2 + C3, leave one recording out | **1.654** | running | **1.311** |

seq03 reached 1.058 mm with the correction from seq01 alone. With the best scale of seq01 as well it reached 0.987 mm. That scale comes from a reference trajectory, so the number is exploratory.

## Where the remaining error is

1. **The reference is wrong in the first 45 frames of seq01 and seq03 (M).** It repeats the first pose and then moves in uneven steps. Second differences over 0.1 s disagree with the accelerometer by 3.3 and 4.4 mm, the image trajectory by 0.4 and 0.6 mm. Against the gyroscope the reference is off by 0.66 and 0.76 deg over 0.5 s, the images by 0.035 and 0.021 deg. seq06 does not show this.
2. **Without these frames (diagnostic only, never the score):** B2 + C3 on seq01 1.654 to 1.453 mm, B2 on seq03 1.126 to 0.899 mm, B2 on seq06 1.408 to 1.434 mm (M).
3. **Fast reference noise after frame 45 (E):** about 0.3 to 0.4 mm, from the accelerometer comparison, if it is independent from frame to frame. Together with point 1 no method can score below roughly 0.4 to 0.6 mm. Slow reference errors are not included, because the inertial sensors cannot show them.
4. **Scale (D):** share of the squared error that a perfect scale removes: 5% on seq01 and 40% on seq06 for B2 + C3, 23% on seq03 for B2.
5. **Slow error (M):** about 60% of the squared error is below 0.25 Hz. It is the same from every start (within 0.08 mm), so it is systematic. **Its cause is the main open question:** static camera calibration (H), feature bias (H), or a slow error of the reference (H).
6. **Random feature noise:** about 6% of the squared error (E, from split halves).

## Decisions

| Direction | Evidence | Decision | What would reverse it |
|---|---|---|---|
| Better start poses (B1, B3, B4, static) | all end within 0.08 mm of B2; 8 runs on 2 to 3 recordings | **STOP** for accuracy. Keep B3 as the cheap start | a recording where the cheap start fails |
| VGGT-1B, VGGT-Omega | 16.8 and 6.0 mm alone on seq01, no effect after refinement | **STOP** | a need for a start where features fail |
| Gyroscope rotations (C5) | no gain in 4 runs, gyroscope only is worse | **STOP** | evidence of a rotation error in the images |
| Long-range matches (C4) | no gain on 2 recordings | **STOP** | |
| Right-camera calibration (C3) | gain on every recording tested so far | **CONTINUE** | no gain on seq03 in the leave-one-out test |
| Fixed scale factor (C1) | best scale differs: 0.998 on seq01, 0.993 on seq06 | on hold until calibration is understood | |

## Known limitations

- The camera software wrote a slightly different `calibration.json` for seq02, seq04 and seq06. seq01 and seq03 share one file. The correction may therefore belong to one session and not to the camera.
- Runtimes in the log are too high, because several jobs shared the laptop. A clean comparison is still missing.
- One static start stopped with an unexplained ValueError. It did not return in six runs.
- seq03 in the README (1.43 mm) is better than all five repeats of the same pipeline.
- How the reference was measured, and how accurate it is, is unknown. This is a question for the organisers.

## Where things are

Code: `vggt_bench/`. Run log: `results/vggt_runs.csv`. Protocol draft: `docs/PREREG_VGGT.md`. Active work: `tasks.md`.
