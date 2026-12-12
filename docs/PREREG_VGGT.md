# Pre-registration: what limits sub-millimetre trajectories from handheld stereo video?

Status: **DRAFT — NOT FROZEN.** Rewritten 2026-12-12. Earlier versions are in the git history. Items marked OPEN are collected in section 11 and need a decision before the freeze. Nothing in this plan has been run unless section 2 says so.

## 1. Question

**What limits sub-millimetre trajectory reconstruction from calibrated handheld stereo video, and how far can learned geometric models, calibration refinement and bundle adjustment (BA) overcome these limits?**

Target: position RMSE below 1 mm after one rigid SE(3) alignment, without scale correction. VGGT is one experimental comparison. Whether it helps is open.

| ID | Hypothesis | Compared | Supported if |
|---|---|---|---|
| H1 | Global scale bias is a substantial part of the position error | C0 alone | global scale accounts for at least 25% of the squared error in at least 3 of the 5 fresh recordings |
| H2 | Jumps in the reference affect the orientation score more than the position score | C0 alone | in recordings with a flagged jump, leaving out the flagged frames lowers orientation RMSE by a larger percentage than position RMSE |
| H3 | Subpixel feature refinement improves on plain SIFT | C2 vs C0 | rule below |
| H4 | Stereo-constrained VGGT alignment improves on plain window chaining | A2 vs A0 | rule below |
| H5 | VGGT initialisation improves on classical initialisation | B1 vs C0 | rule below; runtime and convergence are reported as well |
| H6 | Corrections derived on development recordings carry over to new ones | C1 vs C0, C3 vs C0 | rule below, separately for each |

**Decision rule for H3 to H6 (proposed, OPEN-1).** Evaluated on the five fresh recordings, on official position RMSE:

- *Supported:* the mean paired improvement is larger than the run-to-run standard deviation of C0 (section 5), and at least 4 of 5 recordings improve.
- *Not supported:* the mean paired improvement is zero or negative, or at most 2 of 5 improve.
- *Inconclusive:* anything else.

With five paired recordings, a two-sided sign-flip or Wilcoxon test cannot give a p-value below 0.0625. No significance is claimed. All five paired differences are shown.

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
- **VGGT on random images only:** output format and memory (runs 3 to 7). No VGGT result on real recordings exists.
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
- **Data permission: OPEN-2.** The recordings are marked COMPANY RESTRICTED. The earlier note about a verbal confirmation does not say who at Rohde & Schwarz gave it. **No recording goes to the cluster until this is clear.**

### Two freezes

1. **Protocol freeze:** this file, once section 11 is settled.
2. **Configuration freeze:** after development. The code commit, the configuration hash and all parameter values of every method go into section 12. Only then may seq02 and seq04 run, and after them the fresh recordings. Nothing changes between the two sets.

## 4. Methods

Every method writes the left-camera trajectory `t tx ty tz qx qy qz qw` (camera-to-world, metres). Overview:

| ID | Method | Differs from | Question | Needs GPU | Code |
|---|---|---|---|---|---|
| C0 | v1: fixed-rig global SfM | | reference | no | exists |
| C1 | C0 + existing repair + frozen scale (v3) | C0 | H6 | no | exists |
| C2 | C0 with subpixel feature refinement | C0 | H3 | OPEN-3 | to write |
| C3 | C0 with constrained shared calibration | C0 | H6 | no | to write |
| A0 | VGGT, original window chaining | | reference for A | yes | to write |
| A1 | A0 + metric scale per window | A0 | H4 (step) | same output as A0 | to write |
| A2 | A1 + rotations, joint window optimisation, blending | A1 | H4 | same output as A0 | to write |
| B0 | A2 poses, fixed-pose triangulation, fixed-rig BA | C0 | H5 (step) | no, starts from A2 | to write |
| B1 | A2 poses, stereo-first points, robust BA, retriangulation | B0 | H5 | no, starts from A2 | to write |

Optional learned competitors (MapAnything, stereo DROID-SLAM, VGGT-Long++) are not part of this plan. If they are run, they are reported separately as exploratory.

### C0: fixed-rig global SfM

`python colmap_pipeline.py <seq_dir> <work_dir> --out <v1.txt> --calib calib.json --max-features 4096 --overlap 8 --mapper global --skip-retri`

The code defaults (8192 features, overlap 10) are not used. Each run gets its own work folder, because the script deletes an existing one.

### C1: repair and frozen scale

`repair_outliers.py` with its default thresholds and `--scale 0.99329`, applied to the C0 output. On development recordings the scale comes from the other two recordings, as in the README.

### C2: subpixel feature refinement

Same images, features, matches and mapper as C0. Between matching and mapping, the keypoint positions are refined to subpixel accuracy. The rig and the intrinsics stay fixed.

Tool: **OPEN-3.** PixSfM, the published method for this, needs COLMAP 3.8 built from source, is not tested on Windows, and its last commit is from 2023. COLMAP 3.8 is older than the rig support used here. Proposal: refine each feature track by aligning small image patches to one reference view (affine warp, brightness gain and offset), write the new positions into a copy of the C0 database, and run the C0 mapper unchanged.

### C3: constrained shared calibration

One set of correction parameters, shared by all recordings because they come from the same camera. It is estimated from image residuals of the three development recordings together, without ground truth, and then frozen.

- Free (proposed, OPEN-4): the rotation of the right camera relative to the left, 3 parameters.
- Fixed: baseline length (it sets the metric scale), focal lengths, left principal point, distortion.
- A free right principal point is reported next to it on development data only, because the two are nearly interchangeable.

### VGGT settings shared by A0, A1 and A2

- Weights `facebook/VGGT-1B`, revision `860abec`; code commit `a288dd0`. The licence is **non-commercial**, which fits this research.
- Preprocessing: `load_and_preprocess_images(mode="crop")`, which turns 960x600 into 518x322. bfloat16 autocast, `torch.no_grad()`.
- Poses: `pose_encoding_to_extri_intri` gives world-to-camera matrices. Camera centres come from the inverted matrices. The first camera is read from the output, never assumed to be the identity.
- Windows: W = 128 stereo pairs (256 images: 128 left, 128 right), stride 64. If the last full window ends before the last frame, one extra window covers the final 128 frames.
- W = 128 is the largest candidate below 90% of GPU memory (20.34 of 39.5 GB, random images, run 7). Memory is measured again in the first job on real frames. If it exceeds 90%, stop and report.
- All three variants use the **same** VGGT predictions, so differences come from the alignment only.

Reported for every window, before any correction: median predicted baseline length and its median absolute deviation, baseline direction error against the calibrated direction, and left-right rotation error.

### A0: original window chaining

Adjacent windows are chained with a Sim(3) fitted to the left-camera centres of the overlap. Afterwards one scale for the whole sequence: 49.958 mm divided by the median predicted baseline of the chained trajectory. Each frame takes its pose from the window with the nearest centre.

The earlier draft did not say whether the scale is computed before or after chaining. It is after chaining, because raw windows have different arbitrary scales.

### A1: metric scale per window

Each window is scaled by 49.958 mm divided by its own median predicted baseline. Windows are then chained with SE(3) instead of Sim(3). The rest is as in A0.

### A2: joint alignment of all windows

Starts from A1.

- One SE(3) and one scale per window, optimised together over all overlaps. The scale is tied to the calibrated baseline through the stereo pairs.
- Residuals in each overlap: camera centres (left and right) and camera rotations, with a Huber loss (k = 1.345).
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
2. BA with a Cauchy loss (1 px).
3. Triangulate all tracks again with the improved poses and drop observations with a reprojection error above 3.7 px (the C0 mapper's limit, 0.01 in normalised coordinates).
4. Final BA, as in B0.

Logged for B0 and B1: number of points, number of left-right tracks, mean track length, reprojection error before and after, share of points in front of the cameras, frames with fewer than 50 observations, and whether the solver converged.

### Window sensitivity (development only)

W in {16, 32, 64, 128} with stride W/2, for A0 and A2 on seq01, 03 and 06. This is descriptive. **It does not change W = 128.**

## 5. Pinned baseline and run-to-run variation

- The failed seq03 reproduction stays on record (section 2).
- New baseline: **five mapping runs of C0 on seq03** from the same feature and matching database (copied, so the original is kept), seeds 1 to 5, each in its own folder.
- Reported: all five scores, mean, standard deviation, minimum and maximum. The standard deviation is the one used in section 1.
- Proposal (OPEN-5): do the same on seq01 and seq06, and use the largest of the three standard deviations.
- Recorded per run: Python, pycolmap, OpenCV, NumPy and SciPy versions, operating system, CPU, thread count, seed, code commit, SHA256 of the database and of the configuration file.
- The mapper uses several threads, so equal seeds may still give different results. If so, this is reported.
- `colmap_pipeline.py` has no seed option. A small wrapper sets it. The pipeline itself stays unchanged.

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
| The same on seq01 and seq06 (OPEN-5) | seq01 measured: 37 min each; seq06 unknown | 4 to 6 h laptop |
| C1 | post-processing | minutes |
| C2 | mapping as C0, plus refinement | 2 to 6 h laptop for mapping; refinement unknown |
| C3 | shared BA, then mapping as C0 | 3 to 7 h laptop, rough |
| A0, A1, A2 on ten recordings | 9 windows of 34 s each, plus loading | about 1.2 GPU-hours in total |
| Window sensitivity | 75, 37 and 18 windows on 3 recordings | about 0.6 GPU-hours |
| B0, B1 on ten recordings | one BA took 20 to 45 s on seq01 from a good start; the rest is not measured | 2 to 5 h laptop, rough |

Total: about **2 GPU-hours** on one A100 and roughly **20 to 35 laptop hours**, without the C2 refinement step. Writing the code is the larger effort. The GPU work cannot start before OPEN-2 is settled.

## 11. Decisions needed before the protocol freeze

| ID | Decision | Proposal |
|---|---|---|
| OPEN-1 | Rule for calling H3 to H6 supported | the rule in section 1 |
| OPEN-2 | Who at Rohde & Schwarz allows the recordings on the university cluster, and may results be published? | ask in writing |
| OPEN-3 | Tool for subpixel refinement (C2) | own patch alignment, because PixSfM does not fit the current setup |
| OPEN-4 | Free parameters in C3 | relative rotation of the right camera, baseline length fixed |
| OPEN-5 | Five repeated baseline runs on seq01 and seq06 as well as seq03 | yes |
| OPEN-6 | Real-frame memory check of W = 128 before the freeze, or in the first real job | in the first real job |
| OPEN-7 | How the reference was measured, and how accurate its scale is | ask Rohde & Schwarz with OPEN-2 |

Without an answer to OPEN-7, an error below the accuracy of the reference itself cannot be claimed.

## 12. Configuration freeze (empty until development is finished)

| Method | Code commit | Configuration hash | Parameters fixed on development data |
|---|---|---|---|
| | | | |

## 13. What is not claimed

- Five fresh recordings from one camera are a small sample.
- The rendered test (0.18 mm RMSE) shows that the code is correct on synthetic data. It does not show accuracy on real video.
- Oracle numbers (Sim(3), scores without flagged frames) are diagnostics, never results.
- A failed variant rules out that variant, not the idea behind it.
- Results with VGGT-1B carry no commercial licence.
