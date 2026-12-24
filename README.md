# Millimetre-level handheld stereo trajectories

**Rohde & Schwarz challenge, HackaTUM 2026 — Task 1: estimate the motion.**

Given 20-second recordings from a handheld ZED X Mini stereo camera (30 fps stereo video, IMU, calibration),
estimate the full 6DOF camera pose for every frame, using vision only.

- **Present method: B3.** Stereo odometry gives a start, then a bundle adjustment with the fixed stereo rig refines it. No scale factor.
- **Final test, rules fixed beforehand, seven recordings:** 1.0–1.9 mm position RMSE on six of them, **7.9 mm on the fastest one** (seq10). Every frame has a pose.
- **Better than our first pipeline (v1)** on all seven, by 0.31 mm on average over the five recordings that were new to all methods.
- **The 1 mm goal is not reached** on any recording. The best result is 1.03 mm.
- **Recordings without a reference (seq11–20):** B3 gives a path for every frame of all ten. How accurate they are is unknown. One (seq19) has a warning.
- All numbers are differences to the reference path of the dataset. Its own accuracy is unknown, and it has visible faults (see below).

## Why millimetres

R&S is building a handheld microwave scanner. A small device images one patch at a time, so a full image is
stitched from many patches, and stitching needs each patch's pose. **Patch + pose = image.**
For coherent stitching the pose must be known to about a quarter wavelength. At the 70–80 GHz band of R&S's
security scanners that is **λ/4 ≈ 1 mm**. Organisers said stock no-IMU methods reach 1–2 mm on this data.

## Results

Scored with the official rule: missing poses carried forward, one rigid SE(3) alignment fitted on positions
over all frames (**no scale correction**), the same rotation applied to orientations.

**Final test** (December 2026). Code, settings and rules were frozen before the runs, and it was scored once.

| position RMSE, mm | seq02 | seq04 | seq05 | seq07 | seq08 | seq09 | seq10 | mean of the 5 new |
|---|---|---|---|---|---|---|---|---|
| hackathon pipeline (v1, "C0") | 1.92 | 1.55 | 1.60 | 1.33 | 2.16 | 2.08 | 8.13 | 3.06 |
| hackathon submission (v3, "C1"): v1 + repair + fixed scale | **1.32** | **1.39** | 1.58 | 1.75 | 2.11 | 2.45 | 8.30 | 3.24 |
| **B3, no scale factor** | 1.91 | 1.45 | **1.22** | **1.03** | **1.69** | **1.90** | **7.91** | **2.75** |

- seq05 and seq07–10 were new to every method. seq02 and seq04 had been scored before with older versions.
- v3 is the best on seq02 and seq04, B3 on all five new recordings.
- Mean over the 5 new recordings, v1 and B3: orientation 0.92° and 0.94°, 95th percentile of the position error 4.82 and 4.52 mm.
- On the development recordings B3 reaches 1.76 (seq01), 1.13 (seq03) and 1.41 mm (seq06), v1 1.86, 1.54 and 1.86 mm.
- On seq02 the gain of B3 is only 0.01 mm, less than the variation between runs. On seq10 its orientation and 95th percentile are slightly worse than those of v1.

All scores, failures and rules: [`docs/FINAL_REVIEW.md`](docs/FINAL_REVIEW.md), [`results/final_test.md`](results/final_test.md).

### Correction: the fixed scale of v3 does not carry over

An earlier version of this page recommended v3, which multiplies all positions by 0.99329, and reported 1.39 mm on five recordings.
On the five new recordings this factor helped on 2 and made the mean **0.18 mm worse**. The best scale differs from recording to recording.
A second idea, taking the scale from the room that all recordings show, failed as well (0 of 5). **Do not use a scale factor.**

### The reference path has faults

- **Jumps:** on seq10 it moves by 6 to 12 mm in single frames (into frames 186, 188 and 449). Two independent methods see no such motion there, and at frame 449 the accelerometer does not either.
- **Slow deviation:** on seq10 it drifts away from B3 and DROID-SLAM by about 10 mm over several seconds and comes back, while the two methods stay about 1.4 mm apart.
  On the frames that could be checked with a map from other recordings, most of the difference belongs to the reference.
- **Scale:** after scaling each recording to its reference, the same room comes out up to 2.4% different in size.

So a lower score is better agreement with this reference, not proof of better physical accuracy. No accuracy below 1 mm is claimed.
Details: [`docs/E3_SEQ10.md`](docs/E3_SEQ10.md).

### Other methods that were tested

| method | position RMSE | result |
|---|---|---|
| VGGT-1B (neural network) | 16.8, 6.4 and 9.1 mm on seq01, 03, 06 | far behind, stopped |
| VGGT-Omega | 6.0 mm on seq01, 1.76 mm after our refinement | no better than the normal start of B3 (1.76 mm) |
| DROID-SLAM, stereo | 1.82, 1.30 and 1.47 mm on seq01, 03, 06, 8.18 mm on seq10 | not better than B3 here |
| DROID-SLAM on two public clips with motion blur | 0.80 and 3.68 mm, B3 1.35 and 12.9 mm | **better than B3** |

The last row is a known weakness: B3 solves every frame on its own matches and has nothing to hold it through a few badly blurred frames
([`docs/E1_ESSIO.md`](docs/E1_ESSIO.md), [`docs/E2_DROID_DEV.md`](docs/E2_DROID_DEV.md)).

## What the error means for the radar (simulation)

`sims/radar_stitching_sim.py` puts a simulated 72–80 GHz radar on the **real** seq02 handheld path
and images hidden test objects 40 cm away: a coin-sized ring, a wire, a dot grid and a pair of dots 4 mm apart.
The echoes are generated with the true path, then focused with different pose estimates.
This simulation was made during the hackathon with the v3 poses of seq02 and was not repeated with B3.

![Radar stitching simulation](docs/img/radar_stitching.png)

- **The radar only feels error along its line of sight.** A range error dr shifts the echo phase by 4π·dr/λ.
  In that run v3 differed from the reference by 1.26 mm in 3D and by **0.65 mm along the line of sight**. λ/4 is 0.99 mm.
- **Focus falls steadily as pose error grows.** With v3 poses the image keeps 74% of perfect focus, and the
  objects are visible but smeared. With 5 mm of smooth (VIO-like) error the focus is 57%, and the objects are gone.
- **λ/4 is where the image falls apart, not where it becomes perfect** (about 58% focus on this curve).
  Getting the line-of-sight error well under 0.5 mm is the next target.
- Simplified model: point targets, the antenna at the camera centre, no radar noise. Ground truth has small
  glitches of its own, so the result is pessimistic for our poses.

`sims/replay_animation.py` replays the v3 estimate against ground truth, with the error magnified ×50:

![Trajectory replay](docs/img/replay_seq02.gif)

In this run of v3 the difference to the reference is small for the first 9 s and then jumps to about 2.7 mm at 9.3 s. That one event drives most of the RMSE.

```bash
python sims/radar_stitching_sim.py --gt data/seq02/trajectory.txt --v1 work/seq02/v1.txt --v3 work/seq02/v3.txt --out sims/out
python sims/plot_radar.py sims/out docs/img/radar_stitching.png
python sims/replay_animation.py --gt data/seq02/trajectory.txt --est work/seq02/v3.txt --out docs/img/replay_seq02.gif
```

## Method

```mermaid
flowchart LR
    A[left.mp4 + right.mp4] --> B[Decode by frame index<br/>lossless frames]
    B --> C[SIFT features<br/>4096 / image]
    C --> D[Sequential matching<br/>8-frame window, rig-aware]
    K[calibration.json] --> D
    D --> S[Stereo odometry<br/>start pose per frame]
    S --> T[3D points from<br/>left-right matches]
    T --> E[Bundle adjustment<br/>fixed rig, robust loss in 3 stages]
    E --> I[trajectory.txt<br/>t tx ty tz qx qy qz qw]
    D -. hackathon pipeline .-> G[GLOMAP<br/>v1]
    G -. consistency check .-> I
```

1. **Offline, not causal.** Scoring happens after recording, so every pose can use past *and* future frames.
   A global bundle adjustment over the whole sequence beats a causal VIO filter at this accuracy level.
2. **Fixed stereo rig.** The images are already rectified and the baseline is calibrated. Holding the rig and
   intrinsics fixed in COLMAP gives metric scale directly. In every recording the reconstructed baseline equals
   the calibrated one (49.958 mm).
3. **B3: stereo first.** The start comes from frame-to-frame stereo odometry. Points are placed from the left-right matches,
   then a bundle adjustment moves all poses and points together (Cauchy loss of 16, 4 and 1 px). It needs no GPU.
   The older global SfM (GLOMAP, v1) stays as a second opinion: where the two differ by several millimetres, the recording is difficult.
4. **The IMU is used only as a referee.** Integrated gyro rotation is compared with the estimated rotation.
   This flags bad recordings without ground truth, and it proved the ground truth is camera-to-world rather than its
   inverse (residual 1.65 vs 15.3 °/s).
5. **No post-processing.** The outlier repair and the fixed scale of v3 are still in the code, but are no longer recommended.

### What did not help (measured)

- **ORB-SLAM3 stereo-inertial with IMU gap filling.** This was the first plan. IMU dead-reckoning drifted by 30–50 mm.
- **A fixed scale factor, or a scale taken from the shared room.** Both failed on new recordings (see above).
- **Gyroscope rotations, subpixel refinement, long-range matches, a corrected right-camera pose.** No gain, or the same effect as a scale factor.
- **8192 features or a 12-frame matching window.** Worse on all three development recordings (+0.1–0.2 mm).
- **Ensembling two runs.** No better than the single best run.
- **Global trajectory smoothing.** At most 1.5% gain. The error is low-frequency, not jitter.
- **Camera-IMU time offset.** The best shift was 0 ms.

## How the evaluation was tested

A scorer bug would make every number above meaningless, so `evaluate.py` is checked three independent ways.

1. **Second implementation.** [`tests/ref_scorer.py`](tests/ref_scorer.py) shares no code with `evaluate.py`.
   It uses Horn's quaternion alignment instead of SVD/Umeyama, and its own parsing and carry-forward. On all 10
   real trajectory files (5 recordings × v1/v3) the two agree to 0.0000 mm and 1e-11°.
2. **Third-party tool.** [evo](https://github.com/MichaelGrupp/evo) gives the same numbers to 4 decimals.
3. **Property tests.** [`tests/test_eval_properties.py`](tests/test_eval_properties.py) injects known errors and
   checks that both scorers respond as theory says:

| injected error | expected | measured |
|---|---|---|
| rigid change of world frame | 0 | 0.0000 mm, 0.0000° |
| +1% scale | 1% of RMS radius | 1.2386 mm (expected 1.239) |
| 1 mm/axis Gaussian noise | ≈ √3 mm | 1.724 ± 0.024 mm over 20 seeds |
| 1° camera-frame rotation | 0 mm, 1° | 0.0000 mm, 1.0000° |
| random quaternion sign flips | 0 | 0 |
| quaternions written wxyz | huge rotation error | 176.6° |
| poses shifted by one frame | clearly non-zero | 7.0 mm |
| inverted poses (camera-from-world) | huge | 36.9 mm, 177° |

The leakage audit also confirmed three things:
- The outlier repair never reads ground truth.
- Each held-out scale excludes its own recording.
- seq02 and seq04 were run more than 5 hours after the submission was frozen.

## Quick start

```bash
pip install pycolmap opencv-python scipy numpy matplotlib   # + evo for the third-party check
python tests/test_scorer.py              # scorer sanity checks
python tests/test_eval_properties.py     # 11 property tests vs the independent scorer

# one recording, end to end (B3)
python colmap_pipeline.py data/seq01 work/seq01 --out work/seq01/v1.txt \
       --max-features 4096 --overlap 8 --mapper global --skip-retri      # features, matches, and v1 as a second opinion
python vggt_bench/vo_start.py --db work/seq01/database.db --rec data/seq01 --out work/seq01/start.txt
python vggt_bench/refine_from_poses.py --db work/seq01/database.db --rec data/seq01 \
       --start work/seq01/start.txt --method stereo_first --out work/seq01/b3
python evaluate.py --gt data/seq01/trajectory.txt --est work/seq01/b3/trajectory_registered.txt

# package a submission (flat zip of seq11.txt ... seq20.txt, validated on re-read)
# first copy each work/seqNN/b3/trajectory_interpolated.txt to work/submit/seqNN/trajectory.txt
python make_submission.py --team <name> --data data --submit-root work/submit
```

**Runtime:** 49 minutes for B3 alone, about 59 together with v1, on one 20-second recording (seq06, i7-7500U laptop, 2 cores, nothing else running).
Matching takes 70–80% of it. Recordings with more features take longer.

**Data layout** (the dataset is not included; it belongs to Rohde & Schwarz):

```
data/seqNN/
  left.mp4  right.mp4     # 960x600 rectified, 30 fps
  imu.csv                 # ms timestamps, accel, gyro in deg/s
  timestamps.csv          # one timestamp per frame (ms)
  calibration.json        # intrinsics, stereo baseline, IMU-to-left-camera transform
  trajectory.txt          # ground truth, development recordings only
```

**Output format:** one line per frame, `timestamp_ms tx ty tz qx qy qz qw`, in metres, with the left camera's pose in the world.

## Repository layout

| file | purpose |
|---|---|
| `colmap_pipeline.py` | main pipeline: decode, rig setup, features, matching, GLOMAP, export, report |
| `evaluate.py` | official-rule scorer (ATE under SE3, plus Sim3/none diagnostics and RPE) |
| `vggt_bench/vo_start.py` | B3, step 1: stereo odometry start |
| `vggt_bench/refine_from_poses.py` | B3, step 2: stereo points and bundle adjustment |
| `vggt_bench/` | all other experiments: VGGT, DROID-SLAM, scale, gyroscope, final test |
| `results/vggt_runs.csv` | one row per run, failures included |
| `repair_outliers.py` | single-frame outlier repair and optional scale (v3, no longer recommended) |
| `make_submission.py` | validates and zips a submission; GT-free gyro health check |
| `common.py` | SE(3) helpers, I/O, calibration parser, gyro integration and consistency |
| `inspect_recording.py`, `calib_check.py` | data and calibration sanity checks |
| `report.py` | ablation table and chart across runs |
| `postprocess.py`, `ensemble.py`, `to_euroc.py`, `run_all.sh` | earlier VIO path (ORB-SLAM3), kept for reference |
| `tests/` | scorer tests, independent reference scorer, synthetic stereo renderer |
| `sims/` | radar stitching simulation and trajectory replay animation |
| `docs/FINAL_REVIEW.md` | final test and engineering review |
| `docs/RESEARCH_STATE.md`, `tasks.md` | research log and present status |
| `docs/PITCH_NOTES.md` | write-up presented to the jury (describes v3) |
| `docs/DEVELOPMENT_NOTES.md` | working notes from the hackathon |
| `docs/COMMIT_IDS.md` | old and new commit IDs: the IDs quoted in `docs/` and `results/` predate a history rewrite on 2026-12-24 |

## Limitations

- **One camera, ten recordings with a reference.** All of them are used up, so no untouched recording is left to confirm further changes.
- **The reference limits what can be measured.** Its accuracy is unknown and it has faults of its own.
- **Motion blur.** A few blurred frames can throw B3 off by centimetres (seen on public clips).
- **The pipeline runs offline,** more than 100× slower than real time on 2 cores. A product would need a causal front end,
  with this pipeline as an offline refinement.
- **Recordings without a reference** (seq11–20) cannot be scored. The hackathon submission for them used v3. B3 has since been run on all ten:
  every frame has a pose, and one recording (seq19) has a warning ([`docs/HIDDEN_SEQ11_20.md`](docs/HIDDEN_SEQ11_20.md)).

## Acknowledgements

Challenge, data and evaluation rules: Rohde & Schwarz, at HackaTUM 2026.
Built on [COLMAP](https://colmap.github.io/) and [GLOMAP](https://github.com/colmap/glomap) through pycolmap.
