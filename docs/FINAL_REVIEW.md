# Final test and engineering review, 2026-12-13

Labels: **M** measured, **D** derived, **H** hypothesis. Frozen rules: `docs/PREREG_VGGT.md`, section 12. Frozen commit `66166b1`, configuration hash `195c687e…`, hashes of all outputs before scoring in `results/final_test_outputs.json`. Scored once. No parameter was changed afterwards.

## Result

| Question | Answer |
|---|---|
| Is the new backend (B3) better than the old pipeline (C0)? (F1) | **Yes.** Better on 5 of 5 fresh recordings, mean gain 0.309 mm, limit 0.08 mm. Also better on both historical ones, on seq02 by only 0.014 mm, which is less than the variation between runs |
| Does the scale through the shared scene beat one fixed factor? (F2) | **No.** Worse or equal on 5 of 5, mean -0.282 mm |
| Is the planned main method (B3_scene) better than the present v3 (C1)? (F3) | **No.** Better on 2 of 5, mean +0.009 mm |
| Does the fixed scale of v3 carry over to new recordings? (H6) | **No.** C1 is worse than C0 on 3 of 5, mean -0.182 mm |
| Is global scale at least 25% of the squared error of C0 in 3 of 5? (H1) | **No.** 1 to 15% |
| Do reference jumps affect orientation more than position? (H2) | **No,** not on all recordings with a jump (seq10 goes the other way) |
| **1 mm requirement** (below 1 mm on all seven) | **Not met by any method.** 0 of 35 scores are below 1 mm. The best is 1.032 mm (B3, seq07) |

No method failed. Every method has a pose for every frame. All seven recordings used the scale through the shared scene, none the fallback.

## All scores

**Position RMSE, mm (official score)**

| Method | seq02 | seq04 | seq05 | seq07 | seq08 | seq09 | seq10 | mean of 5 fresh |
|---|---|---|---|---|---|---|---|---|
| C0 | 1.923 | 1.551 | 1.597 | 1.326 | 2.155 | 2.080 | 8.128 | 3.057 |
| C1 | 1.322 | 1.389 | 1.577 | 1.753 | 2.113 | 2.452 | 8.297 | 3.239 |
| B3 | 1.909 | 1.450 | 1.220 | 1.032 | 1.687 | 1.898 | 7.905 | 2.748 |
| B3_plain | 1.327 | 1.382 | 1.210 | 1.420 | 1.683 | 2.306 | 8.124 | 2.949 |
| B3_scene | 1.312 | 1.411 | 1.210 | 1.836 | 1.900 | 2.787 | 8.417 | 3.230 |

**Orientation RMSE, deg**

| Method | seq02 | seq04 | seq05 | seq07 | seq08 | seq09 | seq10 | mean of 5 fresh |
|---|---|---|---|---|---|---|---|---|
| C0 | 0.333 | 0.742 | 0.567 | 0.557 | 0.709 | 0.846 | 1.938 | 0.923 |
| C1 | 0.334 | 0.742 | 0.569 | 0.557 | 0.707 | 0.848 | 1.939 | 0.924 |
| B3 | 0.345 | 0.759 | 0.471 | 0.538 | 0.638 | 0.864 | 2.170 | 0.936 |
| B3_plain | 0.345 | 0.759 | 0.471 | 0.538 | 0.638 | 0.864 | 2.170 | 0.936 |
| B3_scene | 0.345 | 0.759 | 0.471 | 0.538 | 0.638 | 0.864 | 2.170 | 0.936 |

**P95 position error, mm**

| Method | seq02 | seq04 | seq05 | seq07 | seq08 | seq09 | seq10 | mean of 5 fresh |
|---|---|---|---|---|---|---|---|---|
| C0 | 3.40 | 2.53 | 2.65 | 2.25 | 3.51 | 3.27 | 12.41 | 4.82 |
| C1 | 2.33 | 2.45 | 2.80 | 2.87 | 3.51 | 3.99 | 12.53 | 5.14 |
| B3 | 3.28 | 2.31 | 2.07 | 1.78 | 2.93 | 2.99 | 12.83 | 4.52 |
| B3_plain | 2.25 | 2.53 | 2.15 | 2.36 | 2.83 | 3.69 | 12.56 | 4.72 |
| B3_scene | 2.22 | 2.64 | 2.15 | 2.96 | 3.26 | 4.51 | 12.74 | 5.12 |

**Frames with an estimated pose, %**

| Method | seq02 | seq04 | seq05 | seq07 | seq08 | seq09 | seq10 | mean of 5 fresh |
|---|---|---|---|---|---|---|---|---|
| C0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| C1 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| B3 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| B3_plain | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |
| B3_scene | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 |

**Runtime, s**

| Method | seq02 | seq04 | seq05 | seq07 | seq08 | seq09 | seq10 | mean of 5 fresh |
|---|---|---|---|---|---|---|---|---|
| C0 | 2591 | 2348 | 2151 | 3848 | 4620 | 7398 | 3116 | 4227 |
| C1 | 2592 | 2349 | 2152 | 3849 | 4621 | 7400 | 3117 | 4228 |
| B3 | 2128 | 1850 | 1752 | 3395 | 4030 | 6217 | 3033 | 3685 |
| B3_plain | 2128 | 1850 | 1752 | 3395 | 4030 | 6217 | 3033 | 3685 |
| B3_scene | 2311 | 2004 | 1913 | 3642 | 4282 | 6642 | 3094 | 3915 |

**Diagnostic: position RMSE with the recording's own best scale, mm**

| Method | seq02 | seq04 | seq05 | seq07 | seq08 | seq09 | seq10 | mean of 5 fresh |
|---|---|---|---|---|---|---|---|---|
| C0 | 1.201 | 1.388 | 1.530 | 1.221 | 2.098 | 1.946 | 8.090 | 2.977 |
| C1 | 1.169 | 1.388 | 1.530 | 1.221 | 2.081 | 1.898 | 8.093 | 2.965 |
| B3 | 1.044 | 1.371 | 1.157 | 0.951 | 1.642 | 1.706 | 7.895 | 2.670 |
| B3_plain | 1.044 | 1.371 | 1.157 | 0.951 | 1.642 | 1.706 | 7.895 | 2.670 |
| B3_scene | 1.044 | 1.371 | 1.157 | 0.951 | 1.642 | 1.706 | 7.895 | 2.670 |

**Diagnostic: position RMSE of frames 45 and later, aligned again, mm**

| Method | seq02 | seq04 | seq05 | seq07 | seq08 | seq09 | seq10 | mean of 5 fresh |
|---|---|---|---|---|---|---|---|---|
| C0 | 1.958 | 1.479 | 1.504 | 1.342 | 1.911 | 2.079 | 8.440 | 3.055 |
| C1 | 1.346 | 1.215 | 1.428 | 1.785 | 1.909 | 2.355 | 8.560 | 3.207 |
| B3 | 1.943 | 1.321 | 1.145 | 1.054 | 1.392 | 1.888 | 8.169 | 2.730 |
| B3_plain | 1.347 | 1.177 | 1.081 | 1.455 | 1.491 | 2.224 | 8.432 | 2.937 |
| B3_scene | 1.331 | 1.195 | 1.082 | 1.877 | 1.768 | 2.636 | 8.726 | 3.218 |

**Scale factor of B3_scene**

| Recording | Source | Factor | Best factor (uses the reference) | Off by, % | Plain factor off by, % |
|---|---|---|---|---|---|
| seq02 | scene | 0.99390 | 0.98789 | +0.61 | +0.63 |
| seq04 | scene | 0.99262 | 0.99568 | -0.31 | -0.16 |
| seq05 | scene | 0.99409 | 0.99692 | -0.28 | -0.28 |
| seq07 | scene | 0.98943 | 1.00362 | -1.41 | -0.95 |
| seq08 | scene | 0.98952 | 0.99698 | -0.75 | -0.29 |
| seq09 | scene | 0.98876 | 1.00679 | -1.79 | -1.26 |
| seq10 | scene | 0.99153 | 0.99899 | -0.75 | -0.49 |

**Comparisons on the five fresh recordings**

| ID | New vs old | Improved | Mean gain, mm | Limit, mm | Verdict |
|---|---|---|---|---|---|
| F1 | B3 vs C0 | 5 of 5 | +0.309 | 0.08 | supported |
| F2 | B3_scene vs B3_plain | 0 of 5 | -0.282 | 0.025 | not supported |
| F3 | B3_scene vs C1 | 2 of 5 | +0.009 | 0.08 | not supported |
| H6 | C1 vs C0 | 2 of 5 | -0.182 | 0.08 | not supported |

**H1:** not supported. **H2:** not supported.

**1 mm requirement (official score below 1 mm on every recording)**

| Method | Fresh | All seven | Met |
|---|---|---|---|
| C0 | 0 of 5 | 0 of 7 | no |
| C1 | 0 of 5 | 0 of 7 | no |
| B3 | 0 of 5 | 0 of 7 | no |
| B3_plain | 0 of 5 | 0 of 7 | no |
| B3_scene | 0 of 5 | 0 of 7 | no |

**Flagged reference jumps (seen by C0 and the gyroscope)**

| Recording | Steps | Frames left out | C0 position RMSE without them, mm | C0 orientation RMSE without them, deg |
|---|---|---|---|---|
| seq02 | 40 | 42 | 1.955 | 0.285 |
| seq04 | none | 0 | - | - |
| seq05 | none | 0 | - | - |
| seq07 | 37 | 2 | 1.326 | 0.557 |
| seq08 | 34 | 36 | 1.960 | 0.614 |
| seq09 | 36 | 38 | 2.078 | 0.819 |
| seq10 | 143, 373, 447 | 301 | 7.194 | 2.885 |

**How the runtimes were measured.** One laptop (i7-7500U, 2 cores, no GPU). The rows include shared steps. The time of seq09 is too high: matching cost twice as much per feature pair as on the other recordings, so the laptop was busy or throttled. seq07 and seq08 take longer because their images have more features.

**One technical failure.** The laptop was powered off at 13:07 while seq10 was being matched. No trajectory existed yet. The recording was run again once, with the same commit, before any reference was opened (row 115).

## Uncertainty and regressions

- Five fresh recordings from one camera. Each method ran once per recording. Complete C0 runs differed by up to 0.15 mm on seq03 in development, B3 by at most 0.006 mm.
- F1 does not depend on seq10: without it the mean gain is 0.330 mm. The gain differs a lot: 0.378, 0.294, 0.468, 0.182 and 0.224 mm, but only 0.014 and 0.100 mm on seq02 and seq04. With the best scale for each recording B3 is still ahead on all seven (0.02 to 0.46 mm), so the gain is in the shape of the path.
- **Regressions of B3 against C0:** seq10 P95 12.41 to 12.83 mm and orientation 1.938 to 2.170 deg. Orientation is also slightly worse on seq02, seq04 and seq09 (0.01 to 0.02 deg).
- seq10 dominates the mean of the five. The mean over the other four is 1.789 (C0), 1.974 (C1), **1.459 (B3)**, 1.655 (B3_plain) and 1.934 mm (B3_scene).
- The fresh references had been opened once early in the project, to compute motion statistics. No method had been run or scored on them.

## Why the shared-scene scale failed (checks after the test, exploratory)

**The scene itself was measured well (M).** Ten reconstructions, 31 pairs with at least 100 common points: our sizes of the same rigid room differ by 0.22% (sd), and the pairs agree with each other within 0.07%.

**Scaled to their references, the recordings disagree three times more (M):** 0.69% (sd), from 0.989 (seq02) to 1.013 (seq09). If all references had one scale, these numbers would be equal. A second way gives the same: seq07, seq08 and seq09, located in the map of seq06, need a scale 1.3 to 1.5% larger than seq06 to fit their references (`results/final_review/scene_sizes.json`).

**So an earlier conclusion was wrong.** "The recording-dependent scale is ours, the reference keeps one scale" came from three recordings, where the sizes agreed within 0.1%. On ten recordings it does not hold. The best scale of B3 is 0.997 ± 0.005 (sd of ten), against ± 0.002 on the three development recordings.

**What this can mean (H):** the scale or a slow distortion of the reference differs between recordings, or all our reconstructions share an error that does not show in the size of the room. The first needs no common cause in our method. Only an independent measurement can decide.

## Why seq10 scores 8 mm (exploratory)

- The camera moves over 0.7 x 1.1 x 0.5 m, about three times more than in the others, at twice the speed, and the scene is further away (1.73 m against 0.4 to 0.9 m) (M).
- **The reference jumps (M).** At frame 449 it would need an acceleration of 13.4 m/s². The accelerometer saw 0.3 m/s² and the images give 0.1. The difference to B3 changes by 11.4 mm in that one frame, and by 9.7 mm near frame 188. The reference also turns differently from the gyroscope at steps 143, 373 and 447.
- **The jumps do not explain everything.** Split at steps 143, 373 and 447 and aligned part by part, 2.0 to 6.1 mm remain (the part with 6.1 mm contains the jump near frame 188). Here our own methods are also less certain: C0 and B3 differ by 3.74 mm on seq10, against 0.6 to 1.3 mm on the others. How much of the rest is ours is unknown.
- **Added on 2026-12-14 (E3, `docs/E3_SEQ10.md`):** DROID-SLAM scores 8.18 mm here and ends 1.35 mm from B3, but 4.0 mm from C0. Taking the jumps out of the reference makes the scores worse, so the slow deviation between them matters more. On the frames that a map from other recordings covers, most of the difference belongs to the reference.

## The accelerometer cannot judge the scale

It was tried as an independent referee. It did not find scales planted in synthetic data, and its spread is 1 to 4%. It can show jumps, not scale.

## Decision: STOP and ESCALATE

- **STOP** accuracy work. No method meets 1 mm, also not with a perfect scale for every recording (B3: 1 of 7). The idea that promised the most on development data failed on fresh data.
- **ESCALATE** the reference to the organisers. The questions now have concrete cases:
  1. How was the reference measured, and how accurate is it, including scale?
  2. Why does it move by about 10 mm in one frame in seq10 (frames 188 and 449), when accelerometer and images show nothing? (Added 2026-12-14: also into frame 186, and why does it deviate slowly by about 10 mm in frames 100 to 149, 200 to 299 and 350 to 399?)
  3. Why does the same room come out up to 2.4% different in size when the recordings are scaled to their references (seq02 against seq09)?
  4. Why does its rotation jump between frames 34 and 41 in seq01, seq02, seq03, seq07, seq08 and seq09, when the gyroscope shows nothing?
  5. Is there one recording with an independent measurement?
- **Keep B3 without any scale factor** as the strongest configuration with evidence. It is the simplest one, the only improvement that passed the frozen test, and 12 to 21% faster than C0 by the measured times (3% on seq10).
- **Drop** the scale through the shared scene, and the fixed factor 0.99329 of v3. Dropping a step because of this test is a choice made after seeing the results. It has no confirmation of its own.

## What is not claimed

- **No sub-millimetre accuracy**, neither by score nor physically. The score is the difference to a reference whose own accuracy is unknown, and which is wrong at some frames.
- The evidence against the reference covers its jumps and the consistency of its scale. It does not show that our trajectories are right.
- A lower score of B3 is a better agreement with the reference on these recordings, not proof of better physical tracking.

## What would reopen the work

An independent measurement of one recording, a corrected reference, or an answer to question 1 that gives the accuracy of the reference.
