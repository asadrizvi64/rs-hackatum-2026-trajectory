# Pre-registration: VGGT vs bundle adjustment on the five ground-truth recordings

Status: **draft, not frozen.** Items marked OPEN must be resolved and this file committed as frozen before any run on seq02 or seq04 is treated as confirmatory. Runs on seq01, seq03 and seq06 are development runs and may be used to debug, but not to choose parameters that were not already fixed here.

## 1. Question

How close do feed-forward VGGT poses get to millimetre accuracy on the five ground-truth recordings, and how much does bundle adjustment (BA) with the stereo-rig constraint close the gap? Method C is the existing v1 pipeline and is the reference point.

## 2. Data and split

- Recordings: `seq01`, `seq02`, `seq03`, `seq04`, `seq06`. Each has `left.mp4`, `right.mp4`, `imu.csv`, `calibration.json`, `trajectory.txt`, `timestamps.csv`. About 600 stereo frames each (20 s at 30 fps).
- **Development (may be tuned on):** seq01, seq03, seq06.
- **Held out (scored once, after freeze):** seq02, seq04.
- Excluded: `seq05`, `seq07`–`seq10`. Hidden `seq11`–`seq20` are never used.
- Videos are not committed (`data/` is in `.gitignore`).
- Ground truth is used only to score. It is never used for scale, window size, Sim(3) chaining, or tuning.

## 3. Methods

All methods output a trajectory in the format `t tx ty tz qx qy qz qw` (camera-to-world, xyzw, metres) for the left camera, one line per timestamp.

### Method A: VGGT alone (feed-forward)

Model and API (from the official repo, read 2026-12-12; to be re-checked against the pinned commit on the 1-GPU test):

- Weights: `facebook/VGGT-1B`, loaded with `VGGT.from_pretrained("facebook/VGGT-1B")` from `vggt.models.vggt`. The checkpoint is licensed for **non-commercial use only**. A commercial-use checkpoint, `facebook/VGGT-1B-Commercial`, exists and would be needed for commercial use.
- Preprocessing: `load_and_preprocess_images` from `vggt.utils.load_fn` with `mode="crop"` (width 518, aspect kept, height a multiple of 14, centre-crop above 518). Output values in [0, 1].
- Inference: `torch.autocast` with bfloat16 on the GPU, under `torch.no_grad()`. The README gives `model(images)` as the call; the output keys are not stated in the sources and are checked on the 1-GPU test.
- Pose conversion: `pose_encoding_to_extri_intri` from `vggt.utils.pose_enc`, giving OpenCV **world-to-camera** extrinsics. Invert to camera-to-world before any other step.
- Metric scale without ground truth: feed left and right frames of the same window. For each stereo pair, take the predicted left-right baseline length in VGGT units, from the left and right extrinsics. Let `b_pair` be the median over all pairs in the sequence. Scale all positions by `49.958 mm / b_pair`. This is one scale per sequence, computed from left-right predictions only.
- Windowing: window size W in stereo pairs, so 2W images are fed per call (left and right). Candidate W in {16, 32, 64, 128}, since 256 pairs is 512 images and is not expected to fit.
  - W is chosen from the peak-memory test on seq01 (dev) only. It is the largest candidate whose peak GPU memory is at most 90% of the device's memory (A100, capacity recorded from `nvidia-smi` on the node). No ground truth is used.
  - Stride is W/2, so consecutive windows overlap by 50%. This satisfies the requirement of at least 25%.
  - Window chaining: for each adjacent pair of windows, fit a Sim(3) (Umeyama, positions only) to the camera centres of the overlapping frames, using only VGGT predictions. Chain the windows into one trajectory.
  - Each frame takes its pose from the window whose centre is nearest to it. Every frame gets a pose.
  - Frames that a window cannot predict are carried forward by the scorer, as the official rule says. No other filling.
- No outlier repair, no global scale beyond the one stated above, no smoothing.

### Method B: VGGT initialisation + rig BA

- Inputs: the VGGT poses from Method A (chained, scaled), one per frame, for left and right cameras.
- Features and matching: identical to `colmap_pipeline.py`. SIFT with `max_num_features = 4096`, sequential rig-aware matching with `overlap = 8` and `quadratic_overlap = True`.
- Rig and intrinsics: from `calibration.json` (the same OPENCV model and rig configuration as the v1 pipeline). Left is the reference sensor.
- Triangulation: poses of all registered images are set from VGGT and held fixed. Points are triangulated from the matches (pycolmap triangulation with fixed poses; exact call to be checked on the 1-GPU test).
- Full BA: the rig extrinsic and the intrinsics are held fixed, as in v1. The camera poses and points are refined.
- Export: left-camera poses, same format and same carry-forward rule as v1.

### Method C: v1 pipeline (reference)

- `python colmap_pipeline.py <seq_dir> <work_dir> --out <v1.txt> --calib calib.json --max-features 4096 --overlap 8 --mapper global --skip-retri`
- These values are fixed by this file. The code defaults (`--max-features 8192`, `--overlap 10`) are **not** used.
- The v1 numbers in the README are the baseline to reproduce: mean 1.68 mm, per recording 1.85 / 1.84 / 1.43 / 1.55 / 1.73 mm (seq01, seq02, seq03, seq04, seq06). Reproduction must be within 0.05 mm per recording. If it is not, stop and report.

### Method D (optional): VGGT + BA without the rig constraint

- Same as Method B, except that left and right images are treated as independent cameras: no rig grouping, and the right camera's pose is free in BA.
- This isolates how much the rig constraint contributes.

## 4. Metrics

Per recording and method:

- **Position RMSE (mm)**, primary. Official rule: carry-forward for missing poses, one SE(3) alignment fitted on positions over all frames, no scale correction. Computed with `evaluate.py`, unchanged.
- **p95 position error (mm)**, from the same alignment.
- **Orientation error (deg)**, from the same alignment.
- **Frames registered (%)**.
- **Runtime (s)**, per stage, wall clock.
- **Peak GPU memory (GB)**, for Methods A and B (`torch.cuda.max_memory_allocated`).
- **Sim(3)-aligned RMSE (mm)**: diagnostic only. It is an **oracle, not a result**: it uses ground truth to fit scale as well as rotation and translation, so it separates shape error from scale error. It is reported with that label and never as a headline number.
- Independent check: `tests/ref_scorer.py` must agree with `evaluate.py` on every trajectory file used (tolerance 1e-6 mm, 1e-6 deg).

Bootstrap 95% intervals over the five recordings, as in the README.

## 5. Decision rules

- A recording is **registered** only if registered % = 100. Otherwise it is reported as failed, not dropped, and its numbers are not averaged in silently.
- Every run, including failures, is one row in `results/vggt_runs.csv`, with a tag, the parameters, the status, and the score or the error message.
- Parameters are frozen on the commit of this file. Any change after that is a new run with a new tag and is labelled a re-run.
- seq02 and seq04 are run **once each per method** after the freeze. A run that fails for infrastructure reasons (out of memory, a crashed job, wrong input) is logged and repeated, and the repeat is disclosed. Tuning after a held-out result is not allowed.
- Development runs (seq01, seq03, seq06) may be used to find bugs, not to choose parameters that are not already listed in this file.

## 6. Compute

- Method A and B GPU work: TU Dresden Alpha cluster (`alpha` partition, account `p_scads_mlhpc`, user `syas272h`). One GPU per job. Job script in `vggt_bench/`. Test every script on one window (one GPU, 10–15 minutes) before submitting full runs.
- Method C and the CPU parts of B: run on the Windows laptop, where the data is.
- Jobs over 4 GPU-hours, more than one GPU, or any job array need the user's approval first.
- Record Python, PyTorch, pycolmap, OpenCV, VGGT commit hash, and GPU model in each run's log.

## 7. What is not claimed

- The rendered validation (0.18 mm RMSE) shows correctness on synthetic data. It does not show accuracy on real video.
- Five recordings is a small sample. Scale and tuning decisions are for the dev set only.
- The VGGT-1B checkpoint is non-commercial. Results on it do not carry a commercial licence.

## 8. Open items (to resolve before the freeze)

- **OPEN, output keys and reference frame of `VGGT.forward`:** not confirmed by the repo text read. Check on the 1-GPU test with a 2-frame input. Also confirm whether the world frame is the first input frame.
- **OPEN, memory numbers and W:** the W choice in Method A is made by the rule in section 3, after the seq01 memory test. Record the table of 16/32/64/128 peak memory before the freeze.
- **OPEN, held-out baseline run:** the brief asks to reproduce the v1 numbers on all five recordings, which includes seq02 and seq04. Those are ground-truth runs. Proposal: reproduce seq01, seq03, seq06 now (dev), and run seq02 and seq04 **once**, after freeze, together with Method A and B. Needs the user's confirmation.
- **OPEN, pycolmap triangulation call with fixed poses:** check the API on the installed version and record the version.
- **OPEN, licence:** confirm whether `facebook/VGGT-1B` (non-commercial) is acceptable for this work.
- **Platform:** the cluster is Alpha, not Capella (Capella refused connections on 2026-12-12). Record the job's node and GPU model in each run.
