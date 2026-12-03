# Development notes

Working notes from the hackathon, including the earlier ORB-SLAM3/IMU path that was dropped once the target turned out to be millimetres.


## NEW main path (mm target): vision-only COLMAP stereo-rig pipeline, runs natively on Windows

```
pip install pycolmap opencv-python scipy numpy matplotlib
python tests/test_scorer.py                       # must print ALL PASS
python tests/test_scorer.py data\seq01\trajectory.txt   # same checks on a real GT file
python inspect_recording.py data\seq01 --write-canonical calib.json   # check calib.json by hand
python colmap_pipeline.py data\seq01 work\seq01 --out work\submit\seq01\trajectory.txt --calib calib.json
python evaluate.py --gt data\seq01\trajectory.txt --est work\submit\seq01\trajectory.txt
python run_colmap_all.py --data data --work work --calib calib.json --team <TEAM>   # hidden seqs first
```
- **Rig and intrinsics are held fixed.** Metric scale comes from the calibrated baseline. `--refine-intrinsics` and `--refine-rig` exist, but test them on held-out GT sequences only.
- **Watch these in `work/<seq>/report.json`:** registered %, **longest gap**, number of models, reconstructed vs calibrated baseline, and runtime per stage.
- **Disk:** frames are deleted after each sequence. `--jpg` roughly halves disk use (lossy).
- **Validated on a rendered stereo recording** with known GT (`tests/render_stereo.py`: 640x480, radtan distortion, mp4, 15 s).
  - `--mapper global --skip-retri` scored **0.18 mm RMSE / 0.07°** (official rule), p95 0.32 mm, scale 0.99992, 100% registered.
  - Rendered data has no rolling shutter, blur or calibration error, so this proves *correctness*, not real-world accuracy.
- **Runtime on 2 CPUs for 15 s of video:** features 4.6 min, matching 17.4 min, GLOMAP 8.5 min. Incremental mapping was much slower (stopped at 60% after 18 min).
  - First speed levers to try: `--overlap 5`, `--max-features 4096`, more CPU cores.
  - **Recommended default:** `--extra "--mapper global --skip-retri"` in `run_colmap_all.py`.

---

## Older VIO path (ORB-SLAM3 / IMU), kept for reference and IMU diagnostics

Python 3 with `numpy scipy opencv-python matplotlib`. No ROS.

## How we're scored (confirmed by the organisers)
- Missing poses are filled by carrying the last pose forward, then one rigid SE3 alignment is fitted on positions over all frames.
- **No scale correction**, so the trajectory must be metric.
- The alignment rotation is also applied to our quaternions, so **orientation error counts too**.
- No runtime limits.

What follows from that:
- The world frame and starting pose don't matter.
- One bad sequence or one unfixed jump dominates the average. **Robustness beats fine-tuning.**
- The camera-vs-IMU rotation must be right. A 1.6° extrinsic error doubled the rotation error in the synthetic test.
- Heavy offline tricks are allowed: run VIO several times and ensemble the runs.

`evaluate.py` reproduces these rules. Its `SCORE` column is the number to optimize.

## Run order
1. Check one GT recording:
   `inspect_recording.py data/seq_01 --check-frames --write-canonical calib.json`
   - Look at the convention row, the time offset, CLIPPING, duplicate frames and L/R sync.
   - Check `calib.json` by hand.
2. Get a baseline:
   `DATA=data ORB=~/ORB_SLAM3 CALIB=calib.json RUNS=1 ./run_all.sh`
3. Look for systematic errors:
   `calib_check.py --data data --calib calib.json --est-root work/submit --write calib_refined.json`
   - Apply only corrections it marks **CONSISTENT**: `CALIB=calib_refined.json`, `IMU_SHIFT=…`, `SCALE=…`.
   - Delete `work/` and rerun.
4. Final run:
   `RUNS=5 ./run_all.sh`
   - Each sequence gets 5 ORB-SLAM3 runs, postprocessed, with failed runs rejected and the rest averaged.
5. Package and validate the submission:
   `make_submission.py --team <name> --data data --submit-root work/submit --calib calib.json`
   - It writes `submission_task1_<name>.zip`: a flat zip of `seq11.txt … seq20.txt`, one line per frame, `timestamp_ms tx ty tz qx qy qz qw`.
   - Every file is validated, then re-read from the finished zip. An unreadable or missing file scores 0, so trust only **READY TO SUBMIT**.
6. Build the pitch material for "which method, what worked, what didn't, results on test recordings":
   `report.py --data data --out pitch_assets --stage "raw ORB-SLAM3=work/raw/f_{seq}_run0.txt" --stage "+postprocess=work/runs/{seq}/run0/trajectory.txt" --stage "+ensemble=work/submit/{seq}/trajectory.txt"`
   - It writes `results.md` (table for slides), `results.csv`, `ablation.png` and one trajectory plot per recording.
   - Add a stage for each thing you try (e.g. `+calib fix`). A stage that didn't help is still a slide.

## What each script does
| script | job |
|---|---|
| `inspect_recording.py` | units, timestamps, GT conventions, time offset, clipping, duplicate/desynced frames, still periods |
| `to_euroc.py` | EuRoC folders + `orbslam3.yaml` + `basalt_calib.json` (`--undistort` keeps extrinsics valid) |
| `postprocess.py` | IMU→camera poses, stitches map resets, fills gaps with gyro + IMU dead-reckoning (ZUPT when still), `--scale` |
| `calib_check.py` | time offset, IMU rotation (hand-eye from gyro) and scale across GT sequences; recommends a fix only if consistent |
| `ensemble.py` | medoid of runs, rejects outliers, rigid-aligns and averages (positions + rotations) |
| `evaluate.py` | official-rule SCORE, rotation error, Sim3 scale diagnostic, RPE, worst frame, plots |
| `make_submission.py` | flat `submission_task1_<team>.zip`, strict format validation, GT-free health check per sequence |
| `report.py` | ablation table + chart across stages for the pitch |

The GT-free health check (gyro residual) catches jumps, jitter and wrong rotations. It does **not** catch slow drift. For drift, rely on the ensemble's cross-run disagreement.

## Mixing methods
Basalt or DBA-Fusion outputs can go into `ensemble.py` too. Run `postprocess.py` on them first:
- `--est-frame imu` for Basalt
- `--est-frame cam` for vision-only methods

Different methods fail differently, so mixing them makes the ensemble more robust.

## Headless ORB-SLAM3
Set the last argument of `System(...)` to `false` in `Examples/Stereo-Inertial/stereo_inertial_euroc.cc` and rebuild, or use `xvfb-run`.

## Synthetic test
`tests/make_synthetic.py /tmp/synth` builds a recording with known GT plus 5 fake VIO runs:
- one run fails
- some runs have map resets
- every run misses its start and has a gap
