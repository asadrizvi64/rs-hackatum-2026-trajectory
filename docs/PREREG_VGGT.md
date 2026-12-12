# Pre-registration: stereo-rig trajectory baseline (v1)

Status: **draft, not frozen.** Items marked PENDING must be filled in before any result in `results/vggt_runs.csv` is treated as confirmatory.

## 1. Question

Does the v1 pipeline (`colmap_pipeline.py`, fixed stereo rig, sequential matching, global mapper) produce metric 6DOF trajectories on the five ground-truth recordings, with position error and orientation error reported under the official scoring rule?

## 2. Data

- Recordings: `seq01`, `seq02`, `seq03`, `seq04`, `seq06` (ground truth available). Each has `left.mp4`, `right.mp4`, `imu.csv`, `calibration.json`, `trajectory.txt`, `timestamps.csv`.
- Exclusions: `seq05` and `seq07`–`seq10` are not part of this baseline. The hidden sequences `seq11`–`seq20` are never used for tuning.
- Videos are not committed (`data/` is in `.gitignore`).

## 3. Pipeline (fixed for the baseline)

- Entry point: `python colmap_pipeline.py <seq_dir> <work_dir> --out <v1.txt> --calib calib.json`
- Rig and intrinsics held fixed from `calibration.json`. Metric scale comes from the calibrated baseline (49.958 mm).
- Matching: sequential, rig-aware.
- Matching window: **PENDING**. The current default is 8 frames. Earlier development runs with a 12-frame window were worse by 0.1–0.2 mm on the development recordings, but that comparison has not been redone on this set. The window size will be chosen from the GPU/CPU memory measurements, then frozen here before the baseline run.
- Feature count: **PENDING** (memory measurement). The current default is below 8192, since 8192 was worse on the development set.
- Mapper: `--mapper global --skip-retri`.

## 4. Metrics

- Primary: position RMSE in mm under the official rule (SE3 alignment fitted on positions, carry-forward for missing poses), computed with `evaluate.py`.
- Secondary: orientation error in degrees, p95 position error, registered %, Sim3 scale, runtime per stage.
- Independent check: `tests/ref_scorer.py` must agree with `evaluate.py` on every trajectory file used.

## 5. Decision rules

- A recording counts as **registered** only if registered % = 100. Otherwise it is reported as failed, not dropped.
- The baseline is accepted if all five recordings are registered and the primary metric is reported for each, with no re-tuning after the first run.
- Any change to the pipeline after this file is committed is a new run, logged in `results/vggt_runs.csv` with its own tag.

## 6. What is not claimed

- The rendered validation (0.18 mm RMSE) shows correctness on synthetic data. It does not show accuracy on real video.
- Five recordings is a small sample. Three of them were used to estimate the scale correction, so generalization is not established.

## 7. Open items

- VGGT: the repo contains no VGGT code. Either define the VGGT comparison arm here, or remove VGGT from the title.
- Matching window and feature count: PENDING the GPU/CPU memory measurements.
- Run environment: the baseline runs on the Windows machine with the Capella VPN. Record the Python, pycolmap and OpenCV versions in each `report.json`.
