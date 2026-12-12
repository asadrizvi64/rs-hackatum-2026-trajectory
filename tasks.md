# Active research tasks (at most three)

Acceptance limits were written before the results. Scores are the official position RMSE.
Spread of the B backend between starts: about 0.01 mm in the score, 0.08 mm between trajectories.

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
- **Status:** running. On seq01 any static calibration with mounting and delay closes 16% of the gap in image cost between the reference and the images. Score limit on seq01: 1.562 mm, above the decision limit of 1.4 mm. seq06: 1.040 mm. Still to come: seq03, conditioning, correlations, stability over time, transfer between recordings.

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

## Finishing in the background

- Nothing. C0 repeats (1.856 ± 0.008 mm), B3 (1.409 mm) and two static starts (1.404 and 1.398 mm) on seq06 are done.

## Next decision

After T1 to T3: freeze the configuration, or stop and report the limit.
