# Millimetre-accurate handheld stereo trajectories

**Rohde & Schwarz challenge, HackaTUM 2026 — Task 1: estimate the motion.**

Given 20-second recordings from a handheld ZED X Mini stereo camera (30 fps stereo video, IMU, calibration),
estimate the full 6DOF camera pose for every frame. On five ground-truth recordings this pipeline reaches
**1.39 mm mean position RMSE** and **0.47° orientation error**, with **100% of frames registered**, using vision only.

## Why millimetres

R&S is building a handheld microwave scanner. A small device images one patch at a time, so a full image is
stitched from many patches, and stitching needs each patch's pose. **Patch + pose = image.**
For coherent stitching the pose must be known to about a quarter wavelength. At the 70–80 GHz band of R&S's
security scanners that is **λ/4 ≈ 1 mm**. Organisers said stock no-IMU methods reach 1–2 mm on this data.

## Results

Scored with the official rule: missing poses carried forward, one rigid SE(3) alignment fitted on positions
over all frames (**no scale correction**), the same rotation applied to orientations.

| recording | v1 (raw SfM) | v3 (repair + scale) | orientation | p95 position (v1) |
|---|---|---|---|---|
| seq01 | 1.85 mm | 1.90 mm | 0.47° | 2.82 mm |
| seq02 | 1.84 mm | **1.26 mm** | 0.38° | 3.31 mm |
| seq03 | 1.43 mm | **1.07 mm** | 0.49° | 2.20 mm |
| seq04 | 1.55 mm | **1.41 mm** | 0.71° | 2.47 mm |
| seq06 | 1.73 mm | **1.31 mm** | 0.28° | 2.62 mm |
| **mean** | **1.68 mm** | **1.39 mm** | **0.47°** | |

All v3 numbers are held out:
- For seq01, seq03 and seq06, the scale correction was estimated on the other two recordings only.
- seq02 and seq04 were processed after the correction was frozen. They had no influence on any design choice.

How much to trust these numbers:
- Five recordings is a small sample. The v3 mean has a bootstrap 95% interval of roughly **1.19–1.67 mm**.
- v3 improved 4 of 5 recordings, by 0.29 mm on average (95% interval 0.08–0.47 mm).
- If the score were mean error instead of RMSE, v3 would be **1.24 mm**.
- **Most of the orientation error comes from the alignment, not the estimate.** The official alignment fits its
  rotation on positions, so millimetre position errors tilt it by 0.07–0.65°. Fitting the rotation on
  orientations instead gives 0.10–0.49°.

Per-recording numbers: [`results/test_recordings.csv`](results/test_recordings.csv).

## Method

```mermaid
flowchart LR
    A[left.mp4 + right.mp4] --> B[Decode by frame index<br/>lossless frames]
    B --> C[SIFT features<br/>4096 / image]
    C --> D[Sequential matching<br/>8-frame window, rig-aware]
    D --> E[Global SfM, GLOMAP<br/>rotation averaging, positioning, BA]
    K[calibration.json] --> F
    F[Fixed stereo rig<br/>baseline 49.96 mm, fixed intrinsics] --> D
    E --> G[Export left-camera pose<br/>per timestamp]
    G --> H[v3: repair single-frame outliers<br/>+ global scale x0.99329]
    H --> I[trajectory.txt<br/>t tx ty tz qx qy qz qw]
    J[imu.csv gyro] -. check only .-> G
```

1. **Offline, not causal.** Scoring happens after recording, so every pose can use past *and* future frames.
   A global bundle adjustment over the whole sequence beats a causal VIO filter at this accuracy level.
2. **Fixed stereo rig.** The images are already rectified and the baseline is calibrated. Holding the rig and
   intrinsics fixed in COLMAP gives metric scale directly. In every recording the reconstructed baseline equals
   the calibrated one (49.958 mm).
3. **Global SfM (GLOMAP via pycolmap).** Robust: no lost tracking and no gaps in any of the 15 recordings
   processed. Incremental mapping was too slow on 2 CPUs.
4. **The IMU is used only as a referee.** Integrated gyro rotation is compared with the estimated rotation.
   This flags bad recordings without ground truth, and it proved the ground truth is camera-to-world rather than its
   inverse (residual 1.65 vs 15.3 °/s).
5. **Post-processing (v3).**
   - Single-frame outliers are replaced by a cubic prediction from their neighbours. This touched 0–4 frames per recording.
   - Positions are scaled by 0.99329. Every ground-truth recording showed the same 0.4–1.1% scale bias, and 0.99329
     is the mean Sim3 scale of the development recordings.

### What did not help (measured)

- **ORB-SLAM3 stereo-inertial with IMU gap filling.** This was the first plan. IMU dead-reckoning drifted by 30–50 mm.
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

# one recording, end to end
python colmap_pipeline.py data/seq01 work/seq01 --out work/seq01/v1.txt \
       --max-features 4096 --overlap 8 --mapper global --skip-retri
python repair_outliers.py work/seq01/v1.txt work/seq01/v3.txt --scale 0.99329
python evaluate.py --gt data/seq01/trajectory.txt --est work/seq01/v3.txt

# package a submission (flat zip of seq11.txt ... seq20.txt, validated on re-read)
python make_submission.py --team <name> --data data --submit-root work/submit
```

**Runtime:** 9–14 minutes per 20-second recording on 2 CPU cores. Decode takes 0.5 min, SIFT 4–5, matching 4–6 and GLOMAP about 2.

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
| `repair_outliers.py` | single-frame outlier repair and optional scale |
| `make_submission.py` | validates and zips a submission; GT-free gyro health check |
| `common.py` | SE(3) helpers, I/O, calibration parser, gyro integration and consistency |
| `inspect_recording.py`, `calib_check.py` | data and calibration sanity checks |
| `report.py` | ablation table and chart across runs |
| `postprocess.py`, `ensemble.py`, `to_euroc.py`, `run_all.sh` | earlier VIO path (ORB-SLAM3), kept for reference |
| `tests/` | scorer tests, independent reference scorer, synthetic stereo renderer |
| `docs/PITCH_NOTES.md` | full write-up presented to the jury |
| `docs/DEVELOPMENT_NOTES.md` | working notes from the hackathon |

## Limitations

- **Five recordings is a small sample.** The scale correction was estimated on three of them and may not hold for
  other rigs or calibrations.
- **The ground truth has glitches.** It repeats its first pose, then jumps 3–5 mm. Part of the remaining error is in the reference.
- **The pipeline runs offline,** roughly 25–40× slower than real time on 2 cores. A product would need a causal front end,
  with this pipeline as an offline refinement.
- **One recording with a truncated right video** (seq20) was partly rebuilt from the raw H.264 stream. Its last
  14 frames use the left camera only.

## Acknowledgements

Challenge, data and evaluation rules: Rohde & Schwarz, at HackaTUM 2026.
Built on [COLMAP](https://colmap.github.io/) and [GLOMAP](https://github.com/colmap/glomap) through pycolmap.
