# R&S Task 1: handheld stereo trajectory, our approach and results

## One-line summary
Offline stereo structure-from-motion with the ZED X Mini's stereo pair held as a **fixed rig** (COLMAP/GLOMAP via pycolmap). On 5 ground-truth recordings it reaches **1.4 mm mean position RMSE (v3, held-out) and 0.3–0.7° orientation error**, with **100% of frames registered** and no IMU.

## Method
1. **Decode** left/right by frame index, check against `timestamps.csv`, and write lossless frames.
2. **Features:** SIFT, 4096 per image (960×600 rectified grayscale).
3. **Stereo rig:** left = reference, right = calibrated pose (baseline 49.96 mm). Intrinsics come from each recording's `calibration.json`. Rig and intrinsics are **held fixed**, so metric scale comes from the baseline.
4. **Sequential matching** across an 8-frame window (rig-aware).
5. **Global SfM (GLOMAP):** rotation averaging, global positioning, then bundle adjustment.
6. **Export:** left-camera pose per timestamp, inverting COLMAP's world→camera pose. The export was checked end to end on a rendered sequence with exact ground truth: 0.18 mm, scale 0.9999.
7. **Post-processing (v3):**
   - repair isolated single-frame outliers: 0–4 frames per recording, re-interpolated from neighbours
   - global scale correction ×0.99329, estimated on the test recordings

## Why this approach
- **The target is millimetres.** That's λ/4 ≈ 1 mm at R&S's 70–80 GHz scanner band. At this level an offline bundle adjustment over the whole sequence beats causal VIO, because every pose uses past *and* future frames.
- **The images are already rectified, and the baseline is known.** A fixed rig gives metric scale directly.
- **The gyro is an independent sensor**, so we use it only to check the output (does the rotation agree with it?), not to drive the estimate. A consumer IMU adds timing and extrinsic errors at mm level.

## Results on the test recordings (official rule: one rigid alignment, no scale)
| recording | registered | position RMSE v1 | p95 v1 | orientation v1 | v3, held-out* |
|---|---|---|---|---|---|
| seq01 | 100% | 1.85 mm | 2.82 mm | 0.47° | 1.90 mm |
| seq02 | 100% | 1.84 mm | 3.31 mm | 0.38° | 1.26 mm |
| seq03 | 100% | 1.43 mm | 2.20 mm | 0.49° | 1.07 mm |
| seq04 | 100% | 1.55 mm | 2.47 mm | 0.71° | 1.41 mm |
| seq06 | 100% | 1.73 mm | 2.62 mm | 0.28° | 1.31 mm |
| **mean** | | **1.68 mm** | | **0.47°** | **1.39 mm** |

*Held-out: for seq01/03/06 the scale correction was estimated only on the other two. seq02 and seq04 were run afterwards with the frozen ×0.99329 correction, so they are fully untouched tests.

**Scored recordings seq11–seq20:** 100% of frames registered in all 10, and the reconstructed baseline equals the calibration (49.958 mm) in every one.

## What worked
- **Fixed stereo rig + GLOMAP.** Robust: no lost tracking, no gaps, and correct metric scale.
- **Checking the scorer first:**
  - ground truth against itself and a rigidly moved copy both give 0
  - a 1% scale error and a one-frame offset are both detected
  - the gyro-vs-ground-truth test proved the ground truth is the camera pose in the world (residual 1.65 vs 15.3 °/s for the inverse)
- **Scale check across test recordings.** All show the same 0.4–1.1% scale bias against the ground truth. Correcting it helps on held-out recordings (mean 1.68 → 1.39 mm, 4 of 5 improved). On the two fully untouched recordings: seq02 1.84 → 1.26 mm, seq04 1.55 → 1.41 mm. seq02 and seq04 show the same bias (scale 0.989, 0.994).
- **Single-frame outlier repair** (small gain: seq06 1.73 → 1.68 mm).
- **Recovering corrupted data.** Four right-camera videos arrived truncated (missing mp4 index). We re-fetched three; for seq20 we rebuilt 588/602 right frames from the raw H.264 stream, and the last 14 frames use the left camera only.

## What did not work (measured)
- **Our first plan (ORB-SLAM3 stereo-inertial + IMU gap filling)** was built for cm-level robustness. It was dropped once the target turned out to be mm: IMU dead-reckoning errors were 30–50 mm.
- **Incremental SfM mapping** was too slow: about 60% of frames after 18 min on 2 CPUs. GLOMAP did the full sequence in about 2 min.
- **More features (8192) and a wider window (12)** were worse on all three test recordings (+0.1–0.2 mm).
- **Averaging two runs (ensemble)** was no better than the single best run.
- **Global trajectory smoothing:** ≤1.5% gain. The error is low-frequency, not jitter.
- **Re-running seq13 with more features** gave no improvement in gyro agreement.

## Limits and honest caveats
- **Only 5 of the 10 ground-truth recordings** were evaluated (compute time and file transfers). The scale correction was estimated on 3 (seq01/03/06) and confirmed on 2 untouched ones (seq02/04).
- **The ground truth itself has glitches.** It repeats its first pose and then jumps 3–5 mm. Part of the remaining error is in the reference.
- **The orientation score is limited by the scorer's alignment.** It fits rotation from positions, so mm-level position errors tilt that fit. Measured tilt: 0.07–0.65°; fitting the rotation on orientations instead gives 0.10–0.49°.
- **seq13 has weaker gyro agreement** than the others (frames 154–159).

## Runtime
About 9–14 min per recording on a 2-CPU machine:
- decode ~0.5 min
- SIFT ~4 min
- matching ~4–6 min
- GLOMAP ~2 min

## Next steps
- Run all 10 test recordings to firm up the scale correction.
- Feature-metric refinement (Pixel-Perfect SfM) for sub-pixel keypoints.
- Revisit-aware loop matching.

## Reproduce
```
pip install pycolmap opencv-python scipy numpy matplotlib
python tests/test_scorer.py
python colmap_pipeline.py <seq> <work> --out <seq>.txt --max-features 4096 --overlap 8 --mapper global --skip-retri
python repair_outliers.py <seq>.txt <seq>_v3.txt --scale 0.99329
python evaluate.py --gt <seq>/trajectory.txt --est <seq>_v3.txt
```
