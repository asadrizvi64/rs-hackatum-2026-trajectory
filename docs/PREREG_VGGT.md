# Pre-registration: what limits sub-millimetre trajectories from handheld stereo video?

Status: **FROZEN on 2026-12-13 for the final test** (section 12), approved by the user. Sections 1 to 11 describe the plan before the freeze. Where they differ from section 12, section 12 counts. Rewritten 2026-12-12. Earlier versions are in the git history. Decisions and open items are in section 11. Nothing in this plan has been run unless section 2 says so.

## 1. Question

**What limits sub-millimetre trajectory reconstruction from calibrated handheld stereo video, and how far can learned geometric models, calibration refinement and bundle adjustment (BA) overcome these limits?**

Target: position RMSE below 1 mm after one rigid SE(3) alignment, without scale correction. VGGT is one experimental comparison. Whether it helps is open.

| ID | Hypothesis | Compared | Supported if |
|---|---|---|---|
| H1 | Global scale bias is a substantial part of the position error | C0 alone | global scale accounts for at least 25% of the squared error in at least 3 of the 5 fresh recordings |
| H2 | Jumps in the reference affect the orientation score more than the position score | C0 alone | in recordings with a flagged jump, leaving out the flagged frames lowers orientation RMSE by a larger percentage than position RMSE |
| H3 | Subpixel feature refinement improves on plain SIFT | C2 vs C0 | rule below |
| H4 | Stereo-constrained VGGT alignment improves on plain window chaining | A2 vs A0 | rule below |
| H5 | VGGT initialisation improves on classical initialisation | **B1 vs B2** (same backend, different start) | rule below; runtime and convergence are reported as well |
| H6 | Corrections derived on development recordings carry over to new ones | C1 vs C0, C3 vs C0 | rule below, separately for each |

**Decision rule for H3 to H6.** Evaluated on the five fresh recordings, on official position RMSE. It is a practical criterion, not a statistical test:

- *Supported:* at least 4 of 5 recordings improve, and the mean paired improvement is larger than the repeatability of the two methods compared (section 5).
- *Not supported:* the mean paired improvement is zero or negative, or at most 2 of 5 improve.
- *Inconclusive:* anything else.

The improvement in mm is shown for every recording. No statistical significance is claimed: with five pairs, a two-sided sign-flip or Wilcoxon test cannot give a p-value below 0.0625.

B1 vs C0 is also reported, but only as a comparison of whole pipelines. B1 differs from C0 in the start poses, the triangulation, the robust BA and the retriangulation, so it cannot show which of them helped.

A method **reaches the target** on a recording only if its official RMSE there is below 1 mm. The number of recordings reached is reported with the mean.

## 2. What was already known when this was written

This plan is not blind. These results exist and shaped it.

- **v1 and v3 scores** (README) on seq01, 02, 03, 04 and 06. The v3 scale factor 0.99329 was fitted on the ground truth of seq01, 03 and 06.
- **Failed baseline reproduction on seq03.** README 1.427 mm. Two laptop runs gave 1.4919 mm and 1.5217 mm. Both miss the 0.05 mm limit. **The check is recorded as failed, and the limit is not changed.**
- **Share of global scale in the squared position error of v1:**

| Recording | Official RMSE | RMSE with perfect scale (oracle) | Share removable by scale | Source |
|---|---|---|---|---|
| seq01 | 1.857 mm | 1.755 mm | 11% | laptop run |
| seq03 | 1.522 mm | 1.072 mm | 50% | second laptop run |
| seq06 | 1.73 mm | about 1.32 mm | about 42% | computed from README values |

  Perfect global scale would not bring any of the three below 1 mm. More than one cause is involved.
- **Reference jumps.** The reference rotation jumps near the start of seq01 and seq03. The gyroscope and v1 agree with each other there and disagree with the reference. No jump was found in seq06, where only the gyroscope was compared.
- **Gyroscope clock offset** differs per recording: about 0 ms (seq01), -34 ms (seq03) and -4 ms (seq06).
- **Exploratory calibration tests on seq01** (final BA repeated from the same finished model; runs 10 to 15). Moving both principal points by 0.5 px or freeing the focal lengths did not reduce the error. Freeing the right principal point reduced it from 1.868 to 1.781 mm. This is one recording and one kind of test. It does not rule out calibration as a cause.
- **Exploratory reference tests on seq01 and seq03.** A single fixed tracking-point offset or time shift, fitted on one recording, made the other worse. A scale factor fitted on one improved the other.
- **VGGT on random images:** output format and memory (runs 3 to 7).
- **First VGGT result, seq01 only** (runs 16 to 19): A0 19.8 mm, A1 17.0 mm, A2 16.8 mm, against 1.86 mm for v1. The predicted focal length is about 19% too long. The methods were written before this result and have not been changed because of it.
- **Where the A2 error on seq01 comes from** (`vggt_bench/diagnose_a2.py`, uses ground truth, never a result). Single windows are 3.4 to 12.0 mm off on their own. With every window placed on the truth by its own SE(3), the whole trajectory is 5.4 mm off instead of 16.8 mm, so window placement accounts for up to 90% of the squared error. This is an upper limit, because nine free placements also absorb part of the error inside the windows. Correcting only the window positions gives 6.2 mm, only the window rotations 15.5 mm. An earlier version of this draft said that most of the error was in the predictions and not in the alignment. That was wrong.
- **The limit of any window placement on seq01 is about 5 mm** (5.4 mm with SE(3), 4.9 mm with Sim(3) per window). Better alignment alone cannot reach 1 mm.
- **The A2 graph on seq01** has 9 windows, 9 overlaps and one independent cycle (the last window overlaps two others), so drift can hardly be corrected. The feature database holds verified matches for 13 more window pairs. B1 uses these matches. A2 does not.
- **VGGT alone on the other development recordings** (runs 24 to 31): A2 6.4 mm on seq03 and 9.1 mm on seq06. With every window placed on the truth, 3.1 and 3.2 mm.
- **B1 and B2 reach the same solution** (runs 21, 22, 37, 40). seq01: 1.771 and 1.767 mm. seq03: 1.123 and 1.126 mm. C0 is at 1.86 mm on seq01 and at 1.535 mm (SD 0.025, five runs) on seq03. The gain comes from the backend, not from VGGT.
- **The remaining global scale is now alike on both:** 0.9961 (seq01) and 0.9957 (seq03) with B2, against 0.9963 and 0.9913 with C0.
- **Random feature noise is a small part.** Solving C0 from two random halves of the 3D points gives trajectories 0.89 mm (seq01) and 0.75 mm (seq03) apart. If the halves are independent, the full solution carries about 0.4 mm of this noise, roughly 6% of the squared error. This lowers the expected gain of C2.
- **Missing long-range matches are not the cause** (runs 38, 39). C0 matches only frames up to 128 apart. Adding about 1700 verified distant pairs changed the trajectory by 0.1 mm and did not improve the score. The B2 trajectory, which never used these matches, already agrees with them to 0.31 px (seq01) and 0.33 px (seq03) in the median. The reference, after removing a constant rotation offset, agrees to 0.65 and 0.67 px.
- **The gyroscope agrees better with B2 than with the reference** from frame 45 on: 0.082 against 0.123 deg over 2 s on seq01, 0.035 against 0.098 deg on seq03. Gyro bias, scale, mounting and time offset were fitted to each side separately. So part of the rotation difference is an error of the reference.
- **The position error is linked to this rotation difference.** A term "rotation difference times a fixed arm" lowers the error from frame 45 on from 1.74 to 1.23 mm (seq01) and from 0.90 to 0.66 mm (seq03). The same fit with time-shifted rotations reaches only 1.48 and 0.77 mm. The fitted arms are 0.7 to 0.9 m long and differ between the recordings, so this is a link and not yet an explanation. It makes OPEN-7 the most important open question.
- **The backend hardly depends on the start (seq01).** From ten disturbed starts, up to 40 mm and 5 deg RMS, it returned to the B2 solution within 0.08 mm. From a start without any motion (every frame at the same pose) one run stopped with an error that is not explained yet. Four more runs on seq01 and two on seq03 all reached the B2 solution within 0.08 mm (runs 51 to 54, 63, 64).
- **A simple stereo odometry start is closer than VGGT** (`vggt_bench/vo_start.py`, 2 to 3 s on the laptop, from the matches of the C0 database): 6.3 mm on seq01 and 2.9 mm on seq03 before any refinement, against 16.8 and 6.4 mm for A2.
- **A right-camera correction transfers** (runs 55, 56). It was estimated from the images of one recording and used on the other, without ground truth: seq01 1.767 to 1.715 mm, seq03 1.126 to 1.058 mm.
- **A fixed scale transfers as well** (runs 57 to 62, exploratory). With the new backend the best scales of the two recordings are nearly equal. The scale of one recording, applied to the other after the correction above, gives 1.625 mm on seq01 and **0.987 mm on seq03**. With C0 the same step makes seq01 worse (1.855 to 1.913 mm). The scale comes from the ground truth of a development recording, and both recordings had already been used in development, so this is not a test result.
- **The best scale differs on seq06.** It is 0.9923 for B1 and B2 there, against about 0.996 on seq01 and seq03 (runs 68, 69). One fixed scale may therefore not fit every recording.
- **Gyroscope rotations do not help** (runs 71 to 73 and 78 to 80). Using the gyroscope for changes faster than 2 s leaves the error unchanged within 0.005 mm. Using it for all rotations makes it worse: 1.767 to 2.030 mm on seq01 and 1.130 to 1.205 mm on seq03. C5 is not pursued.
- **VGGT-Omega is closer than VGGT-1B before refinement** (run 77): A2 reaches 6.0 mm on seq01 against 16.8 mm with the same alignment code. Its input is larger (640x400), it needs 24.7 GB, and its weights are for noncommercial research only. It is a development extra and not part of the frozen comparison.
- **Fresh recordings.** No method has been run on seq05, 07, 08, 09 or 10. Their reference files were opened once to compute motion statistics (path length, extent, speed, largest step).

## 3. Data

Each recording has `left.mp4`, `right.mp4`, `imu.csv`, `calibration.json` and `timestamps.csv`; seq01 to seq10 also have `trajectory.txt`. About 600 stereo frames each (20 s at 30 fps, 960x600, rectified).

| Set | Recordings | Use |
|---|---|---|
| Development | seq01, 03, 06 | debugging, developing C2 and C3, error decomposition, window sensitivity |
| Historical validation | seq02, 04 | once per method after the configuration freeze; v1 and v3 were already scored on them |
| Fresh confirmatory | seq05, 07, 08, 09, 10 | once per method, last; all decisions in section 1 use these |
| Hidden | seq11 to 20 | no ground truth; not used here |

- If a fresh recording is used to develop anything, it moves to the development set and this is disclosed.
- Ground truth is used only for scoring and diagnostics. It never corrects an output. **One exception:** C1 applies the constant 0.99329, which came from development ground truth. It is never re-estimated.
- Recordings are never committed.
- **Data permission:** the user confirmed on 2026-12-12 that this use of the recordings is allowed.

### Two freezes

1. **Protocol freeze:** this file, once section 11 is settled.
2. **Configuration freeze:** after development. The code commit, the configuration hash and all parameter values of every method go into section 12. Only then may seq02 and seq04 run, and after them the fresh recordings. Nothing changes between the two sets.

## 4. Methods

Every method writes the left-camera trajectory `t tx ty tz qx qy qz qw` (camera-to-world, metres). Overview:

| ID | Method | Differs from | Question | Needs GPU | Code |
|---|---|---|---|---|---|
| C0 | v1: fixed-rig global SfM | | reference | no | exists |
| C1 | C0 + existing repair + frozen scale (v3) | C0 | H6 | no | exists |
| C2 | C0 with subpixel feature refinement | C0 | H3 | no | to write |
| C3 | C0 with constrained shared calibration | C0 | H6 | no | to write |
| A0 | VGGT, original window chaining | | reference for A | yes | exists |
| A1 | A0 + metric scale per window | A0 | H4 (step) | same output as A0 | exists |
| A2 | A1 + rotations, joint window optimisation, blending | A1 | H4 | same output as A0 | exists |
| B0 | A2 poses, fixed-pose triangulation, fixed-rig BA | C0 | H5 (step) | no, starts from A2 | to write |
| B1 | A2 poses, stereo-first points, robust BA, retriangulation | B0 | H5 | no, starts from A2 | to write |
| **B2** | **C0 poses, then exactly the backend of B1** | B1 (start only) | H5 control | no | to write, shared with B1 |

Optional learned competitors (MapAnything, stereo DROID-SLAM, VGGT-Long++) are not part of this plan. If they are run, they are reported separately as exploratory.

### C0: fixed-rig global SfM

`python colmap_pipeline.py <seq_dir> <work_dir> --out <v1.txt> --calib calib.json --max-features 4096 --overlap 8 --mapper global --skip-retri`

The code defaults (8192 features, overlap 10) are not used. Each run gets its own work folder, because the script deletes an existing one.

### C1: repair and frozen scale

`repair_outliers.py` with its default thresholds and `--scale 0.99329`, applied to the C0 output. On development recordings the scale comes from the other two recordings, as in the README.

### C2: subpixel feature refinement

Same images, features, matches and mapper as C0. Between matching and mapping, the keypoint positions are refined to subpixel accuracy. The rig and the intrinsics stay fixed.

Tool: our own patch alignment. PixSfM, the published method, needs COLMAP 3.8 built from source, is not tested on Windows, and its last commit is from 2023. COLMAP 3.8 is older than the rig support used here.

Each feature track is aligned to one reference view: small patches, affine warp, brightness gain and offset, robust (Huber) photometric loss. The refined positions go into a copy of the C0 database, and the C0 mapper runs unchanged. An observation is refined only if it passes every check. **Otherwise its original position is kept.**

| Check | Rejects | Starting value |
|---|---|---|
| Texture | flat patches and patches with texture in one direction only | smaller eigenvalue of the structure tensor, threshold set on development data |
| Forward-backward | alignments that do not return to the start | 0.1 px |
| Displacement | jumps to another structure | 1.0 px |
| Similarity after alignment | occluded or wrong observations | normalised correlation 0.9 |
| Geometric re-verification | matches that no longer fit the two-view geometry | the matcher's own limit in C0 |

The values are settled on development data and fixed at the configuration freeze. Reported: share of observations refined, share rejected by each check, the distribution of displacements (median, p95, mean per axis to expose a systematic shift), and reprojection error before and after. A lower photometric error alone does not count as an improvement.

### C3: constrained shared calibration

One set of correction parameters, shared by all recordings because they come from the same camera. It is estimated from image residuals of the three development recordings together, without ground truth, and then frozen.

- Free: the rotation of the right camera relative to the left, 3 parameters.
- Fixed: baseline length (it sets the metric scale), focal lengths, left principal point, distortion.
- A free right principal point is reported next to it on development data only, because the two are nearly interchangeable.
- This is one constrained experiment. If it fails, other calibration errors are still possible.

### VGGT settings shared by A0, A1 and A2

- Weights `facebook/VGGT-1B`, revision `860abec`; code commit `a288dd0`. The licence is **non-commercial**, which fits this research.
- Preprocessing: `load_and_preprocess_images(mode="crop")`, which turns 960x600 into 518x322. bfloat16 autocast, `torch.no_grad()`.
- Poses: `pose_encoding_to_extri_intri` gives world-to-camera matrices. Camera centres come from the inverted matrices. The first camera is read from the output, never assumed to be the identity.
- Windows: W = 128 stereo pairs (256 images: 128 left, 128 right), stride 64. If the last full window ends before the last frame, one extra window covers the final 128 frames.
- W = 128 is the largest candidate below 90% of GPU memory (20.34 of 39.5 GB, random images, run 7). The first job on real frames used the same 20.34 GB (run 16). If a later job exceeds 90%, it stops.
- Image order within a window: left and right alternate (L0, R0, L1, R1, ...), so the reference view is a left image.
- VGGT runs once per window and its raw output is stored (`vggt_bench/vggt_infer.py`). A0, A1 and A2 read the **same** stored predictions (`vggt_bench/vggt_align.py`), so differences come from the alignment only.
- The alignment is tested on synthetic windows with known truth (`tests/test_vggt_align.py`).
- Ground-truth files are not copied to the cluster.

Reported for every window, before any correction: median predicted baseline length and its median absolute deviation, baseline direction error against the calibrated direction, and left-right rotation error.

### A0: original window chaining

Adjacent windows are chained with a Sim(3) fitted to the left-camera centres of the overlap. Afterwards one scale for the whole sequence: 49.958 mm divided by the median predicted baseline of the chained trajectory. Each frame takes its pose from the window with the nearest centre.

The earlier draft did not say whether the scale is computed before or after chaining. It is after chaining, because raw windows have different arbitrary scales.

### A1: metric scale per window

Each window is scaled by 49.958 mm divided by its own median predicted baseline. Windows are then chained with SE(3) instead of Sim(3). The rest is as in A0.

### A2: joint alignment of all windows

Starts from A1.

- One SE(3) and one scale per window, optimised together over all overlaps. The scale is tied to the calibrated baseline through the stereo pairs.
- Residuals in each overlap: camera centres (left and right) and camera rotations, with a Huber loss (k = 1.345, per residual component).
- Weights: each residual type is divided by its robust standard deviation (1.4826 times the median absolute deviation) measured in the overlaps of the same recording after A1. No ground truth is used and there is nothing to tune.
- Blending: in overlaps, positions are averaged with weights that fall linearly to zero at the window edge, and rotations with the weighted rotation mean.
- **Ill-conditioned overlap:** flagged if the second singular value of the centred camera positions is below 10% of the first. Flags are logged for A0, A1 and A2. They do not change any method.
- **Window boundaries:** the position and rotation difference between neighbouring windows is reported at every switch, for A0, A1 and A2.

### B0: VGGT start, fixed-pose triangulation, BA

- Features and matches: the same database as C0.
- Start poses: left camera from A2. **The right camera always comes from the calibration, never from VGGT.**
- Triangulation: `pycolmap.triangulate_points(..., clear_points=True, options=opts, refine_intrinsics=False)`, with `opts.ba_refine_sensor_from_rig = False`. With default options the rig moves (run 8, `vggt_bench/check_fixed_pose_triangulation.py`).
- BA over poses and points. Rig and intrinsics stay fixed. One frame is held fixed so that the rig alone sets the scale.

### B1: VGGT start, stereo-first points, BA

Same start poses, database and fixed calibration as B0.

1. Triangulate points from the left-right matches of each frame, using the calibrated rig.
2. Three BAs with a Cauchy loss of 16, 4 and 1 px, because the start poses can be centimetres off. After each one, observations behind a camera are dropped. (This draft first said one BA at 1 px. It was changed while writing the code, before any B result existed.)
3. Triangulate all tracks again with the improved poses and drop observations with a reprojection error above 3.7 px (the C0 mapper's limit, 0.01 in normalised coordinates).
4. Final BA, outlier removal, final BA, as in B0.

B1 and B2 call the same function (`stereo_first` in `vggt_bench/refine_from_poses.py`). It reads only the features and verified matches. No 3D points, tracks or filters of the classical reconstruction are used for either method.

### B2: control for B1

Start poses from the C0 run of the same recording. Everything after that is the same code, database, settings and steps as B1. **B1 vs B2 shows what the VGGT start contributes. B2 vs C0 shows what the new backend contributes.**

Logged for B0, B1 and B2: number of points, number of left-right tracks, mean track length, reprojection error before and after, share of points in front of the cameras, frames with fewer than 50 observations, and whether the solver converged.

### B3, B4, B5: other starts for the same backend

All three use `stereo_first` unchanged, so only the start differs from B1 and B2.

- **B3:** frame-to-frame stereo odometry (PnP with RANSAC) from the matches that are already in the C0 database. No neural network, no global mapping, no optimisation over several frames.
- **B4:** A2 computed from VGGT-Omega instead of VGGT-1B. Only if its weights and licence allow it.
- **B5:** no motion information. Every frame starts at the same pose.

Reported for all starts: accuracy, how many runs converge, peak memory, and the total runtime including the start. Runtimes are measured again with nothing else running. The runtimes in the run log so far are too high, because several jobs shared the laptop.

### Convergence test (development only)

How wrong may the start poses be before the shared backend stops finding the same solution? Known errors are added to the C0 poses of seq01, then B1's code runs unchanged (`vggt_bench/convergence_test.py`).

- Levels: 1 mm and 0.1 deg, 5 mm and 0.5 deg, 10 mm and 1 deg, 20 mm and 3 deg, 40 mm and 5 deg (RMS).
- Two kinds: an independent error per frame, and a smooth drift.
- "Same solution" means all frames registered and less than 0.1 mm RMS from the undisturbed B2 result. The limit was set before the first run. No ground truth is used.

### Window sensitivity (development only)

W in {16, 32, 64, 128} with stride W/2, for A0 and A2 on seq01, 03 and 06. This is descriptive. **It does not change W = 128.**

## 5. Pinned baseline and run-to-run variation

- The failed seq03 reproduction stays on record (section 2).
- New baseline: **five mapping runs of C0 on seq03** from the same feature and matching database (copied, so the original is kept), seeds 1 to 5, each in its own folder.
- The same on seq01 and seq06.
- Reported: all five scores, mean, standard deviation, minimum and maximum.
- **Repeatability of the other methods,** on the three development recordings: five mapping runs each for C2 and C3 (seeds 1 to 5), one repeated inference in a separate job for A0 to A2, and five runs for B0 to B2 (B2 from the five C0 results). Two passes in the same job gave bit-identical predictions (run 16), so five passes would add nothing. C1 uses the C0 runs.
- **Threshold for a comparison:** for each of the two methods, take the largest of its three standard deviations; the threshold is the larger of the two.
- Recorded per run: Python, pycolmap, OpenCV, NumPy and SciPy versions, operating system, CPU, thread count, seed, code commit, SHA256 of the database and of the configuration file.
- The mapper uses several threads, so equal seeds may still give different results. If so, this is reported.
- `colmap_pipeline.py` has no seed option. `vggt_bench/run_c0_repeats.py` sets it. The pipeline itself stays unchanged.

## 6. Scoring

**Official score, always the headline:** missing poses carried forward, one SE(3) alignment on positions over all frames, no scale correction. `evaluate.py`, unchanged. `tests/ref_scorer.py` must agree to 1e-6 mm and 1e-6 deg.

`colmap_pipeline.py` fills missing poses by interpolation before it writes the file, so the scorer cannot see them. All runs so far registered 100% of the frames, so no reported number changes. From now on each method writes three files:

| File | Content | Used for |
|---|---|---|
| `trajectory_registered.txt` | only poses the method estimated | official score, with carry-forward |
| `trajectory_interpolated.txt` | gaps filled by interpolation | secondary score |
| `registration_mask.csv` | 1 or 0 per frame | coverage |

Also reported per recording and method: median and p95 position error, orientation RMSE, relative pose error over 1, 5, 15 and 30 frames, worst one-second error, coverage, runtime per stage and peak GPU memory.

A recording with less than 100% coverage is marked as incomplete and is not hidden in a mean. Failed runs are listed.

## 7. Error decomposition

Diagnostic only, because it uses ground truth. Development recordings first; the same report is made for the evaluation sets after their scores are final.

- Official RMSE `E_SE3` and oracle RMSE with the best global scale `E_Sim3`, over the same frames.
- Best diagnostic scale.
- Error removable by global scale: `sqrt(E_SE3^2 - E_Sim3^2)`, and its share of the squared error.
- Remaining shape error: `E_Sim3`.
- Local scale: best scale in windows of 150 frames, stride 75. A window is skipped if its camera positions spread less than 20 mm RMS.
- Residuals along the three camera axes, and against scene depth.
- Orientation error, and gyroscope consistency with the per-recording time offset.

**Time offset:** for each recording, the shift between -80 and +40 ms (wider if the best value is at an edge) that minimises the median rotation difference between the gyroscope and C0 over 3 frames. It is used only for diagnostics. No method in this plan uses the IMU.

## 8. Reference integrity

- The official score and the headline results always use **all** frames.
- A reference jump is flagged where the rotation step between two frames differs from the gyroscope by more than 0.3 deg and more than 6 times the median difference, while C0 and the gyroscope agree within that limit.
- A second score without the flagged frames is reported next to the headline. If the reference stays rotated by more than 0.5 deg against C0 on the shorter side of the jump, that side is left out too.
- This rule uses C0 as a witness, so the second score may favour methods similar to C0. It never decides H3 to H6.
- The rule was chosen after looking at seq01 and seq03.

## 9. Run rules

- Every run, including failures, is one row in `results/vggt_runs.csv`.
- On seq02, 04 and the fresh recordings, each method runs **once**. A run that fails for a technical reason (crash, out of memory, wrong input) is logged, repeated and disclosed.
- No tuning after any result on seq02, 04 or the fresh recordings.
- The rig check becomes a hard stop: if the number of rig frames is not the number of stereo pairs, the run counts as failed.
- One GPU per job. The user approves anything over 4 GPU-hours, more than one GPU, or any job array.

## 10. Compute estimate

Measured values come from runs 1 to 9. The laptop is an i7-7500U with 2 cores.

| Work | Basis | Estimate |
|---|---|---|
| C0, one recording | measured: 45 to 65 min | 8 recordings still to run: 6 to 9 h laptop |
| Five C0 mappings on seq03 | measured: 14 min each | 1.2 h laptop |
| The same on seq01 and seq06 | seq01 measured: 37 min each; seq06 unknown | 4 to 6 h laptop |
| C1 | post-processing | minutes |
| C2 | mapping as C0, plus refinement | 2 to 6 h laptop for mapping; refinement unknown |
| C3 | shared BA, then mapping as C0 | 3 to 7 h laptop, rough |
| A0, A1, A2 on ten recordings | 9 windows of 34 s each, plus loading | about 1.2 GPU-hours in total |
| One repeated inference on 3 recordings | 7 min each | about 0.4 GPU-hours |
| Window sensitivity | 75, 37 and 18 windows on 3 recordings | about 0.6 GPU-hours |
| B0, B1, B2 on ten recordings | one BA took 20 to 45 s on seq01 from a good start; the rest is not measured | 3 to 8 h laptop, rough |
| Repeats of C2, C3 and B on 3 recordings | mapping 14 to 37 min each for C2 and C3 | 10 to 20 h laptop, rough |

Total: about **2.5 GPU-hours** on one A100, split over several jobs, and roughly **30 to 60 laptop hours**, without the C2 refinement step. Writing the code is the larger effort.

## 11. Decisions

Settled by the user on 2026-12-12: the practical 4-of-5 rule with method-specific repeatability, own patch alignment for C2 with the checks above, right-camera rotation for C3, five repeated baselines on seq01, 03 and 06, the real-frame memory check in the first real job, and B2 as a control.

| ID | Still open | Proposal |
|---|---|---|
| OPEN-7 | How the reference was measured, and how accurate its scale is | ask Rohde & Schwarz |

Without an answer to OPEN-7, an error below the accuracy of the reference itself cannot be claimed.

## 12. Configuration freeze: FROZEN on 2026-12-13

- **Code commit:** `3d71bd7bda51635525a3ac5f1b8d5c295bbfedc9`. The runs use the commit that adds this text. It changes only documents.
- **Configuration hash (SHA256):** `195c687ed2a6277739a9a101b903f04cb450551111000b2410ab0fb2d508d422`
- All parameters, the hash of every code file, anchor and input file and the library versions: `results/final_freeze.json`.

### Final test

Development is finished for the trajectory shape (`docs/RESEARCH_STATE.md`).

| Method | Content |
|---|---|
| C0 | present pipeline |
| C1 | C0 + outlier repair + frozen scale 0.99329 (the present v3) |
| B3 | features and matches of C0, stereo odometry start, stereo-first BA |
| B3_plain | B3 x 0.994094, the mean factor of seq01, 03 and 06 (frames 45 and later) |
| **B3_scene** | B3 x factor through the shared scene, anchors seq01, 03 and 06. **Main method** |

| ID | Claim tested | Compared |
|---|---|---|
| F1 | the new backend is more accurate than the present one | B3 vs C0 |
| F2 | the shared scene gives a better scale than one fixed factor | B3_scene vs B3_plain |
| F3 | the new method is better than the present best | B3_scene vs C1 |

- **Rule:** the rule of section 1 (4 of 5 fresh recordings, mean gain above the repeatability). Repeatability for F1 and F3: **0.08 mm**, the largest standard deviation of complete C0 runs (seq06, three runs). For F2: 0.025 mm, because both methods use the same B3 trajectory and complete B3 runs differ by at most 0.006 mm.
- **Change of this rule on 2026-12-13, before any freeze:** the first proposal used 0.025 mm everywhere. That came from five mappings of one match database. The rehearsal on seq03 showed that complete runs vary more: 1.43, 1.492, 1.522 and 1.374 mm (seq01: 1.85 and 1.857, seq06: 1.73, 1.866 and 1.867 mm; the first value of each is from the README). The features are identical between runs, the random verification of the matches is not. This probably explains the failed reproduction of seq03 in section 2. That check stays recorded as failed.
- **Expected from development:** F1 clear. F2 uncertain, its mean gain was 0.043 mm and the method was designed on the same three recordings.
- **Also reported:** scale error of both factors against the recording's own best scale, RMSE with perfect scale, p95, orientation, coverage, runtime, number of recordings below 1 mm, and the score of frames 45 and later as a diagnostic.
- **Fallback:** if fewer than 100 scene points agree with every anchor, or the factor is more than 2% from 1, the plain factor is used. Fixed in the code before the test.
- **Order:** seq02 and seq04, then seq05, 07, 08, 09 and 10. No reference is opened before all seven have run. No change after the first one starts.
- **Script:** `vggt_bench/final_test.py`, one run per recording. About 1 h each on the laptop, 7 to 8 h in total.
- **Scoring:** `vggt_bench/final_score.py`, written and tested on development data before the freeze. It stops if a recording has not finished, and only then opens the references. H1, H2 and H6 (C1 vs C0, limit 0.08 mm) are computed by the same script.
- **The 1 mm requirement is judged on its own,** not through F1 to F3. A method meets it only if its official score is below 1 mm on **all seven** recordings. The counts for the five fresh ones and for all seven are reported for every method. An improvement does not count as meeting the requirement, and meeting it is not proof of sub-millimetre physical accuracy: the score measures the difference to a reference whose own accuracy is unknown.
- **Failures.** A step that fails because of the method (too few poses, no solution) is a result. It is not repeated, the method gets no score on that recording, and this counts as a loss. A technical failure (power, disk, memory, wrong import of the frames) is logged and the whole recording is run again once, with the same commit, in a new folder, before any reference is opened. If C0 fails after its match database is complete, the B3 steps are still run with the commands in the script.
- **A new method that fails on one fresh recording** cannot be called supported.
- **Dropped from the final test:** A0 to A2, B0, B1, B2, C2 and C3. Development showed that the start poses, subpixel refinement and the right-camera correction do not change the result beyond scale. H3 to H5 are therefore answered on development data only. H6 is tested for the frozen scale (C1), not for C3.
- **A lower score is not proof of better tracking.** Development tests assign most of the remaining slow error to the reference.

## 13. What is not claimed

- Five fresh recordings from one camera are a small sample.
- The rendered test (0.18 mm RMSE) shows that the code is correct on synthetic data. It does not show accuracy on real video.
- Oracle numbers (Sim(3), scores without flagged frames) are diagnostics, never results.
- A failed variant rules out that variant, not the idea behind it.
- Results with VGGT-1B carry no commercial licence.
