# Research state, camera trajectory (Task 1)

> **Final test done on 2026-12-13: `docs/FINAL_REVIEW.md`.** The new backend B3 beats the old pipeline on all seven recordings (fresh: mean gain 0.309 mm). The scale through the shared scene and the fixed scale of v3 do **not** carry over. No method reaches 1 mm on any recording. Decision: **STOP** accuracy work, **ESCALATE** the reference, keep **B3 without a scale factor**.
> **Afterwards, exploratory:** DROID-SLAM is better than B3 on two public clips with blur (`docs/E1_ESSIO.md`), not better on seq01, 03, 06 (`docs/E2_DROID_DEV.md`), and supports B3 against C0 on seq10, where, on the frames that can be checked, most of the 8 mm seems to belong to the reference (`docs/E3_SEQ10.md`).
> Everything below is the state before the test. The statement that the recording-dependent scale is ours and that the reference keeps one scale is **refuted** by ten recordings.

Updated 2026-12-13. Read this first in a new session and check the numbers against `results/vggt_runs.csv`.
Labels: **M** measured, **D** derived, **E** estimate, **H** hypothesis.

## Objective and protocol

- One 6-DOF left-camera pose per video frame. Output: timestamp in ms, position in m, quaternion x y z w. Any method is allowed.
- Official score: position RMSE after one rigid SE(3) alignment per recording, no scale correction, missing poses carried forward. Two scorers agree to 1e-13 mm.
- Target: below 1 mm. The final task is seq11 to seq20, without reference. The other ten recordings are for testing.
- Development: seq01, 03, 06. Historical: seq02, 04. Fresh: seq05, 07, 08, 09, 10. The configuration was frozen on 2026-12-13 (`docs/PREREG_VGGT.md` section 12, `results/final_freeze.json`). The final test ran once on the last two groups.

## Strongest reproducible result (development, not confirmatory)

B backend (stereo points, then bundle adjustment with the calibrated rig) plus a right-camera correction (C3) estimated on the other two recordings. Vision only, CPU only.

| Position RMSE, mm (M) | seq01 | seq03 | seq06 |
|---|---|---|---|
| C0, five mappings of one match database, mean ± sd | 1.856 ± 0.009 | 1.535 ± 0.025 | 1.856 ± 0.008 |
| C0, complete runs (first value: README) | 1.85, 1.857 | 1.43, 1.492, 1.522, 1.374 | 1.73, 1.866, 1.867 |
| B3, complete runs | 1.761 | 1.126, 1.128 | 1.409, 1.415 |
| B2 | 1.767 | 1.126 | 1.408 |
| B2 + C3, leave one recording out | 1.654 | 1.041 | 1.311 |
| B2 x fixed scale, leave one recording out (exploratory) | 1.685 | 1.005 | 1.109 |
| B2 x one frozen scale 0.9947, IN-SAMPLE (exploratory) | 1.665 | 0.996 | 1.056 |
| B2 x scale carried over through the shared scene, leave one recording out (exploratory) | **1.668** | **0.989** | **1.013** |
| **B3 x scale through the shared scene, fixed settings, leave one recording out** | **1.651** | **0.991** | **1.012** |
| B2 x its own best scale (limit, uses its reference) | 1.649 | 0.988 | 1.011 |
| C0 x its own best scale (limit, uses its reference) | 1.751 | 1.081 | 1.455 |

The scene scale raises the P95 error of seq01 from 2.76 to 3.33 mm. This comes from the first 45 frames: in the other frames P95 falls from 2.53 to 2.13 mm. On seq03 and seq06 P95 falls (2.09 to 1.85 and 2.27 to 1.57 mm). A complete repeat on seq06 from the video gave 1.017 mm.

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
- **Slow errors, second opinion from another recording (T4, M):** each recording was located in a map made only from another recording. Share of the slow difference (below 0.5 Hz, frames 45 and later, scale removed) that belongs to the reference: seq01 1.04 ± 0.05, seq03 0.95 ± 0.02, seq06 0.99 ± 0.03, four maps each (`results/scene/t4_slow_share.json`). At the pessimistic end (mean minus two sd) our own slow error is 0.31, 0.21 and 0.24 mm, the slow difference is 1.16, 0.65 and 0.87 mm (D). This excludes errors that the second opinion shares with us: the same images and the same camera calibration. T2 limits a constant calibration error to about 11% of the squared error after frame 45 on seq01 and to almost nothing on seq03 and seq06.
- **Slow errors, revisits inside a recording:** the reviewer's test agrees. It registers stereo frames directly that see the same place at least 100 frames apart: reference share 0.96 to 1.01 (±0.05). It uses the same images and calibration as B2, so it is not independent of a camera error.
- **REFUTED by the final test (ten recordings, `docs/FINAL_REVIEW.md`). Recording-dependent scale: ours (was M).** All three recordings show the same rigid scene. Our reconstructions give it sizes that differ by up to 0.42%: seq03/seq01 0.9983, seq06/seq01 1.0023, seq06/seq03 1.0042, uncertainty about 0.1% over several settings (`results/scene/scale.json`). After scaling each recording to its reference (frames 45 and later) the sizes agree within 0.1%. So the reference keeps one scale and we do not.
- **The common part of the scale** (about 0.6% too large on average) is still not attributed. It can be our baseline or the reference.

**Static calibration (T2, done).** Fitted to the reference itself, 27 calibration values bring the score to 1.562, 1.018 and 1.040 mm, no better on average (1.206 mm) than a perfect scale alone (1.216 mm). The values are not stable over time and do not transfer well. A constant calibration error is not the main cause.

**Subpixel refinement (T3, done).** 1.747 and 1.127 mm on seq01 and seq03: no change beyond the spread between start poses.

**What can still be gained (D, mean of three recordings).** B2 1.434 mm. With the scene scale 1.223 mm. With a perfect scale 1.216 mm. With a start-up as good as the rest 1.03 mm, but that part is a fault of the reference. The rest is mostly slow error, and T4 assigns it to the reference. If T4 is right, 1.65, 0.99 and 1.01 mm are close to what a perfect tracker would score on these three recordings, and a lower score would no longer mean better tracking (D, conditional).

**Corrections (2026-12-12)**

- "Calibration fixes the right camera" was too strong. C3 acts almost only as a change of size: after removing scale, B2 and B2 + C3 differ by 0.06 to 0.09 mm. A fixed scale does better on average (1.267 against 1.336 mm) and C3 adds nothing to it (1.268 mm).
- C3 raises the P95 error of seq01 from 2.76 to 2.90 mm. This comes from the first 45 frames: in the other frames P95 falls from 2.52 to 2.35 mm.
- "No method can score below 0.4 to 0.6 mm" had no sound basis. With a perfect scale the present trajectories score 1.65, 0.99 and 1.01 mm (B2).
- The same end point from every start shows one stable solution. It does not show that the solution is right.
- The gyroscope test fixed rotations hard and ignored the accelerometer. It does not rule out a joint visual-inertial solution.

## Decision on 2026-12-13, after T4: STOP and ESCALATE

- **STOP** work on the trajectory shape. Its remaining difference to the reference is 0.95 to 1.04 parts reference error, above the limit of 0.8 set before the test.
- **ESCALATE** the accuracy of the reference. The development data cannot settle it: every test so far uses the same cameras. Needed: how the reference was measured, its accuracy and scale, why it jumps in the first 1.5 s, or one recording with an independent measurement.
- **What stays:** the scale through the shared scene (T5), clean runtimes (T6), then one frozen test on the fresh recordings.
- **Would reverse it:** an independent measurement that contradicts the images, or a camera error that changes during a recording.

## Earlier decision on 2026-12-13: PIVOT

From improving single recordings to using the scene that all recordings share.

- **Supporting evidence:** start poses, network starts, long-range matches, subpixel refinement, gyroscope rotations and static calibration all end at the same trajectory shape (within about 0.1 mm). The one large error that is certainly ours, the recording-dependent scale, became visible and correctable only by comparing recordings.
- **Contradictory evidence:** three recordings only. The mean gain of the scene scale over a plain factor is 0.04 mm. The slow error may belong to the reference, and then better shape will not lower the score.
- **Cost:** hours on the laptop, no GPU.
- **Reversed by:** T4 showing that the slow error is the reference's (then stop accuracy work), or a scene that differs in the recordings without a reference.
- **In parallel for the user:** ask the organisers how the reference was made, its accuracy and scale, and why it jumps in the first 1.5 s.

| Direction | Evidence | Status | What would reopen it |
|---|---|---|---|
| Better start poses (B1, B3, B4, static) | all end within 0.08 mm of B2 | stopped. B3 stays as the cheap start | a recording where it fails |
| VGGT-1B, VGGT-Omega | 16.8 and 6.0 mm alone on seq01, no effect after refinement | stopped | features that fail |
| Subpixel refinement (C2) | no gain on two recordings | stopped | a method that covers most features |
| Static calibration (C3, D-CAL) | acts as a change of scale | stopped, the scene scale replaces it | |
| Gyroscope rotations (C5) | no gain in 4 runs | suspended | evidence of a rotation error in the images |
| Long-range matches (C4) | no gain on two recordings | stopped | |

## Known limitations

- **The spread of C0 was underestimated until 2026-12-13.** Repeating only the mapping gives 0.01 to 0.03 mm. Complete runs differ by up to 0.15 mm, because the verification of the matches is random. B3 hardly reacts to this (at most 0.006 mm).
- Whether the recordings without a reference show the same scene has not been checked.
- The camera software wrote a slightly different `calibration.json` for seq02, seq04 and seq06. seq01 and seq03 share one file. The correction may therefore belong to one session and not to the camera.
- Clean runtimes exist for seq06 only (rows 104 and 105): 54.0 min for C0, 48.6 min for B3, 78% of it matching. All other runtimes in the log are too high, because several jobs shared the laptop.
- One static start stopped with an unexplained ValueError. It did not return in six runs.
- seq03 in the README (1.43 mm) is better than all five repeats of the same pipeline.
- How the reference was measured, and how accurate it is, is unknown. This is a question for the organisers.

## Where things are

Code: `vggt_bench/`. Run log: `results/vggt_runs.csv`. Protocol draft: `docs/PREREG_VGGT.md`. Active work: `tasks.md`.
