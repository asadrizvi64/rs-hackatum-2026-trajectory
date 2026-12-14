# Finished research tasks

Acceptance limits were written before the results.

## T1. C3-LOO: right-camera correction, leave one recording out

- **Problem:** the trajectory is 0.4 to 0.8% too large.
- **Hypothesis:** the right camera is rotated by about 0.01 deg against its calibration.
- **For:** the estimates of three recordings agree in sign and size. **Against:** the yaw differs (0.002 to 0.010 deg), and the calibration files differ.
- **Changed:** right camera pose only. **Baseline:** B2, same database and start.
- **Largest plausible gain:** the scale share of the error, 13% (seq01), 23% (seq03) and 48% (seq06) of the squared error.
- **Accept:** better than B2 on all three recordings. **Reject:** worse on any.
- **Cost:** 15 min per recording on the laptop.
- **Then:** accepted, one correction from all three goes into the frozen method. Rejected, estimate it per recording or drop it.
- **Status: done, accepted by its rule.** seq01 1.767 to 1.654 mm, seq03 1.126 to 1.041 mm, seq06 1.408 to 1.311 mm. The rule did not compare it with a plain scale factor, which does better. P95 of seq01 got worse (2.76 to 2.90 mm).

## T2. D-CAL: can ANY static calibration explain the remaining error? (diagnostic, uses the reference)

- **Problem:** about 60% of the squared error is slow and systematic, with unknown cause.
- **Hypothesis:** left-over errors of focal length, image centre, distortion or rig bend the trajectory.
- **For:** C3 shows that the calibration is not perfect. **Against:** average image residuals are only 0.045 px and differ between recordings.
- **Test:** hold the poses at the reference and fit the calibration, the camera mounting and the time offset to the images. Then run the B backend with that calibration. This is an upper limit, never a result.
- **Decision limit:** if seq01 stays above 1.4 mm even then, calibration is not the main cause and work on it stops after T1. If it falls below 1.2 mm, a calibration from the images alone is tested next.
- **Cost:** 5 min fit and 12 min backend per recording.
- **Status:** running. On seq01 any static calibration with mounting and delay closes 16% of the gap in image cost between the reference and the images. Score limit on seq01: 1.562 mm, above the decision limit of 1.4 mm. seq06: 1.040 mm. seq03: 1.018 mm. **Done, hypothesis rejected for a calibration that stays constant:** no recording gets below 1 mm. Condition number 7000 to 9000, correlations up to 0.96, most values differ 4 to 23 times more between time blocks than expected, focal length correction -1.5, -2.7 and -0.5 px. Values from seq03 make the other recordings worse. The fit absorbs other errors.

## T3. C2: subpixel refinement of the keypoints

- **Problem:** feature positions may carry a systematic error that the split-half test cannot show.
- **Hypothesis:** aligning patches to one reference view per track removes it.
- **For:** the median reprojection error is 0.95 px per point, large for sharp features. **Against:** random noise explains only 6% of the squared error.
- **Changed:** keypoint positions only. **Baseline:** B2, same start and matches.
- **Largest plausible gain:** 0.05 mm from random noise, unknown for a systematic part.
- **Accept:** mean gain above 0.05 mm on the three recordings and none worse by more than 0.02 mm. **Reject:** otherwise.
- **Synthetic check:** passed, 0.25 px becomes 0.03 to 0.08 px with known shifts, mean error below 0.015 px.
- **Cost:** about 10 min alignment and 12 min backend per recording.
- **Status:** seq01 1.767 to 1.747 mm. Only 12% of the observations were changed. The trajectory moved by 0.077 mm, as much as from another start (0.066 mm), and agrees no better with the accelerometer. seq03 1.126 to 1.127 mm, moved by 0.050 mm (another start: 0.048 mm). **Done, rejected by its rule:** a mean gain above 0.05 mm would now need 0.13 mm on seq06, so seq06 was not run. The test covers this implementation only, which changes 12 to 13% of the observations.

## T4. MAP-LOC: who owns the slow error? (diagnostic, uses the reference)

- **Problem:** with scale removed, 75 to 83% of the squared error after frame 45 is slower than 0.5 Hz, and the inertial sensors cannot judge it.
- **Hypothesis:** the slow error belongs mostly to the reference.
- **For:** revisits inside a recording; a fitted calibration does not remove it. **Against:** the recording-dependent scale turned out to be ours.
- **Test:** all recordings show the same rigid scene. Locate each recording in a map made only from another recording. This gives a trajectory that does not use the recording's own 3D points. Two maps per recording, each built once from image poses and once from reference poses. Scale removed, frames 45 and later.
- **Measure:** share of the slow image-reference difference that belongs to the reference, as in `results/diag_attribution_heldout.json`.
- **Decision limits:** share above 0.8 on all three recordings: our shape is not the limit, accuracy work stops and the reference question goes to the organisers. Below 0.5 on any recording: our slow error can be reduced, and a joint adjustment of several recordings is tested next. In between: not decided.
- **Weakness:** a camera error that is the same in all recordings counts as a reference error. T2 limits its size.
- **Cost:** about 30 min on the laptop, no new reconstruction.
- **Status:** done on 2026-12-13, commit 4eddd8f. Slow share (below 0.5 Hz) that belongs to the reference, mean of four maps ± delete-one-segment sd: seq01 1.04 ± 0.05, seq03 0.95 ± 0.02, seq06 0.99 ± 0.03. Lowest single map 0.88. **Hypothesis accepted by its limit (above 0.8 on all three).** The start does not matter (at most 0.003 mm), and maps made from reference poses say the same as maps made from image poses. Synthetic test: 0.9 when the reference is wrong, about 0 when the images are wrong, 0.4 when both are.
- **Not excluded:** a camera error shared by all recordings, and errors of the keypoints themselves, because the second opinion uses the same images and calibration.

## T5. SCENE-SCALE: one scale for all recordings through the shared scene

- **Problem:** the best scale differs by 0.4% between recordings, 0.1 to 0.4 mm in the score.
- **Hypothesis:** the size of the shared scene shows each recording's scale relative to the others.
- **For:** after scaling to the reference the scene has the same size in all recordings within 0.1%. With the scale carried over from the other two recordings: 1.668, 0.989 and 1.013 mm, mean 1.223, against 1.261 with a plain factor and 1.216 with a perfect scale. **Against:** three recordings only; the size ratio itself is uncertain by about 0.1%, more than its formal error of 0.03%.
- **Accept:** on recordings not used so far, a smaller scale error than the plain factor. This can only be tested after the freeze.
- **Now:** put the method into the repository with fixed settings. No tuning on scores.

## T6. TIME: clean runtime and memory of each stage

- **Problem:** all runtimes in the log were measured while other jobs ran.
- **Measure:** decoding, features, matching, mapping, start poses and refinement on one recording with nothing else running.
- **Decision:** matching took 72% of the time on seq06. If that holds, only fewer image pairs make the method much faster.
- **Cost:** about 2 h on the laptop.
- **Status:** done on seq06, commit 4eddd8f, `results/time_seq06.json`. C0 54.0 min, B3 48.6 min. Matching takes 70% and 78% of it, so the limit holds: only fewer image pairs would make it much faster. The stereo odometry start and the new backend need 294 s, the C0 mapping 611 s. Peak RAM 1.43 GB.

## T7. FINAL: one frozen test on seven recordings

- **Frozen:** commit `66166b1`, rules in section 12 of `docs/PREREG_VGGT.md`.
- **Result (fresh recordings):** F1 (B3 vs C0) supported, 5 of 5, +0.309 mm. F2 (scene scale vs fixed factor) not supported, 0 of 5, -0.282 mm. F3 (B3_scene vs C1) not supported, 2 of 5, +0.009 mm. H6 (C1 vs C0) not supported, 2 of 5, -0.182 mm. H1 and H2 not supported.
- **1 mm requirement:** not met by any method, 0 of 35 scores.
- **Technical failure:** seq10 interrupted by a power-off, repeated once before scoring.
- **T5 is therefore rejected on new data,** although it was within 0.003 mm of a perfect scale on the three development recordings.
- **Review:** `docs/FINAL_REVIEW.md`. Decision: STOP and ESCALATE.

## E3. DROID-SLAM on seq10 (exploratory)

- **Question:** is our path wrong on seq10, or the reference? Where do B3 and DROID-SLAM disagree, and is it blur?
- **Result:** DROID-SLAM ends 1.35 mm from B3 and 4.0 mm from C0, so it supports B3. Blur does not explain where they disagree. Three one-frame jumps belong to the reference (frames 186, 188, 449), but they do not explain the 8 mm. A map from other recordings sides with B3 and DROID against the reference in 11 of 11 variants, on the frames it covers.
- **Decision:** B3 stays. The questions for the organisers are the only open task. `docs/E3_SEQ10.md`.

## HIDDEN. B3 on seq11 to seq20

- **Task:** one path per recording with the frozen method, and warnings by limits set beforehand. No reference exists.
- **Result:** ten runs, no failure, every frame posed. One warning: seq19, 2.07 mm between B3 and C0 (limit 2 mm). The gyroscope limit of 0.5 deg was too loose to find anything but gross errors.
- **Decision:** nothing was tuned or repaired. `docs/HIDDEN_SEQ11_20.md`.
