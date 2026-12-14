# E3. Stereo DROID-SLAM on seq10, and where it disagrees with B3

Written 2026-12-14, before DROID-SLAM was run on seq10. Results are added below the line at the end and nothing above it is changed afterwards.
Labels: **M** measured, **D** derived, **H** hypothesis.

## Why

seq10 scores about 8 mm with every method of ours, the others 1 to 2 mm. It is also the only recording where C0 and B3 disagree clearly (3.74 mm). Two explanations are open: our path is wrong there, or the reference is. A third, independent program can separate part of this.

**Exploratory.** seq10 was scored in the final test and its reference was studied afterwards. Nothing here changes the final test, its outputs or its verdicts, and no method or setting is chosen from the result.

## Setup

- **DROID:** `vggt_bench/droid_stereo.py` unchanged, as in E1 and E2 (code `19a67c5`, DROID-SLAM `2dfd39f`, weights `46476ef6…`, EuRoC settings). Three runs on one cluster GPU. Video, calibration and time stamps are on the cluster, the reference is not.
- **B3 and C0:** the frozen outputs of the final test, unchanged.
- **Comparison script:** `vggt_bench/method_disagreement.py`, written before the runs. Tested on seq03 and seq06 with the DROID paths of E2 (no false jump in the reference), and with three planted faults on seq03: a jump of 9.4 mm in the reference was found and assigned to the reference, a jump of 8 mm in B3 was not, and disagreement planted in the least sharp frames was recognised.

## Questions and rules

| ID | Question | Rule |
|---|---|---|
| E3a | Does DROID-SLAM support the path of B3? Uses no reference | **supports B3** if in all three runs the distance DROID to B3 is at most 1.9 mm (half of C0 to B3) and smaller than DROID to C0. **Against B3** if in all three runs DROID is closer to C0 than to B3, or 3.74 mm or more away from B3. Otherwise **open** |
| E3b | Do the two disagree in blurred frames? Uses no reference | Local disagreement: change of the difference of the two paths over 5 frames. The 10% largest are flagged. **Blur supported** if the flagged frames have a median sharpness rank below 0.25 and p < 0.05 (circular shifts). Number of features, stereo matches and speed are reported the same way, as secondary |
| E3c | Which jumps belong to the reference? | A step counts as a jump of the reference if it differs from B3 and from DROID by more than 5 mm in the same direction (cosine above 0.9) while the two methods agree within 1.5 mm in that step |
| E3d | How much of the 8 mm comes from these jumps? Diagnostic | Score again after the confirmed jumps are taken out of the reference. For B3 and C0 the size of each jump is measured with DROID, for DROID with B3 |

The official score of DROID is reported, with the limit of 0.08 mm of E2 against B3. It decides nothing.

## Expected (H)

- E3a: supports B3, about 1 to 2 mm. The distance was 0.36 to 0.43 mm on the development recordings and the camera moves about three times more here.
- E3b: blur supported. The weakest frames of seq10 have about as few points as the blurred frames of Left1Dil (E1).
- E3c: the jumps near frames 188 and 449 are confirmed.
- E3d: a small part only. Between the jumps 2 to 6 mm remained.
- Score of DROID: about 8 mm, as the others.

## What it cannot show

- Both methods use the same images and the same calibration. If they agree, an error they share stays invisible, so agreement is not proof that the path is right.
- A jump inside one frame can be assigned to the reference. A slow drift cannot.
- One recording of one camera.

## What happens next

- **Supports B3:** the questions for the organisers stay the only open task, with the confirmed frames added.
- **Against B3 or open:** B3 gets a warning for fast recordings in the review. Work on it needs a new decision of the user.

---

## Results

Cluster job 2403769 on 2026-12-14, one A100, 3.1 min. Three of three runs finished, every frame has a pose. Rules and script: commit `1ef1f06`, before the runs. Numbers: `results/seq10/compare.json`, one line per frame: `results/seq10/compare.csv`.

| ID | Result (M) | Verdict | My expectation |
|---|---|---|---|
| E3a | DROID to B3 1.36 / 1.35 / 1.33 mm. DROID to C0 4.00 / 3.99 / 3.99 mm. C0 to B3 3.76 mm | **supports B3** | right |
| E3b | Median sharpness rank of the flagged frames 0.67, p = 0.86 | **blur not supported** | wrong |
| E3c | Three steps confirmed: into frame 186 (6 to 7 mm), 188 (9.7 mm) and 449 (11 to 12 mm) | jumps of the **reference** | right |
| E3d | Without these jumps B3 goes from 7.90 to **9.65** mm, C0 from 8.13 to 9.96, DROID from 8.18 to 9.90 | the jumps do **not** explain the 8 mm | wrong: I expected a small part |

**Score of DROID on seq10:** 8.181 / 8.177 / 8.166 mm, orientation 2.27 deg, P95 13.4 mm. That is 0.27 mm worse than B3 (7.905), worse by the rule of E2, and about equal to C0 (8.128).

### Where B3 and DROID disagree

- Usually 1.2 mm apart (median of the frames), at most 3.5 mm at frame 443.
- The largest block is frames 438 to 450, with a change of up to 5.7 mm within 5 frames. The camera turns at up to 68 deg/s there, close to the fastest of the recording, and the least sharp image of the recording (434) and the one with the fewest keypoints (435, 909 against a median of 2126) come just before it.
- Over the whole recording the flagged frames are not blurred and not poor in features. They are the ones where the camera **turns fast**: median rank 0.25, p = 0.002. This was one of four secondary factors, so it is a hint (H) and not a result.
- Other blocks: 7 to 14, 136 to 148, 183 to 186, 349 to 354, 380 to 405.
- Which of the two is right in frames 438 to 450 is unknown.

### Where the reference leaves both methods (exploratory, after the scores)

- The common part of the errors of B3 and DROID is 7.99 mm, the whole error of B3 is 7.90 mm.
- The difference to the reference changes **slowly**. With one alignment for the whole recording the mean over 50 frames is 3 to 12 mm, largest in frames 100 to 149 (10 mm), 200 to 299 (9 and 12 mm) and 350 to 399 (10 mm). Aligned on frames 0 to 142 alone, B3 fits the reference within about 1 to 5 mm there and is about 20 mm off at frame 375. DROID shows the same. Only frames 200 to 299 of these are covered by the check below.

### Second opinion from the other recordings (exploratory, after the scores)

All recordings show the same rigid room. The frames of seq10 were located in a map made **only from seq06 to seq09**, and the result was compared with each path. Eleven variants: four or fewer rooms, at least 50 or 100 observations per frame, and points, matches and start poses taken from B3 (6 variants) or from the reference (5). `results/seq10/room.json`.

| Distance to the located frames, median, mm (M) | B3 | DROID | C0 | Reference |
|---|---|---|---|---|
| started from B3, middle of 6 (range) | 1.4 (0.8 to 1.9) | 1.5 (0.9 to 1.8) | 3.6 (2.8 to 3.8) | 3.8 (2.6 to 5.7) |
| started from the reference, middle of 5 (range) | 1.7 (1.5 to 2.8) | 1.5 (1.4 to 2.8) | 3.3 (2.9 to 3.5) | 3.4 (3.3 to 4.3) |

- B3 and DROID are closer than the reference in 11 of 11 variants.
- **Share of the difference between B3 and the reference that the second opinion also sees:** middle 1.0, range 0.47 to 1.20 (1 = it belongs to the reference, 0 = to B3).
- With the reference poses the room of seq10 fits the rooms of the others worse (median 21 to 27 mm) than with the B3 poses (10 to 19 mm).
- **Reading (D):** where it can be checked, most of the 8 mm belongs to the reference and not to B3. The second opinion also explains why C0 and B3 differ: C0 is the one that is off.

**Limits of the second opinion**
- It covers 129 to 380 of the 601 frames, mainly 0 to 90, 145 to 350 and 447 to 600. **Frames 91 to 144 and most of 359 to 446 are not covered,** so the fast turn before frame 450 is not checked.
- The maps come from B3 and the same camera calibration. An error that the calibration puts into every recording stays invisible.
- The located positions have errors of their own. A few are far off, so the median is used. By RMSE B3 is closer in 10 of 11 variants.

## What this changes

- **B3 stays,** also for fast recordings. The warning of E1 about blurred frames stays, because the hidden recordings can be worse than seq10.
- **C0 is less safe than B3 on fast recordings.** On this one it is the odd one out by 4 mm.
- **On the frames that can be checked, the score on seq10 mostly measures the reference (D).** The mean over the five fresh recordings is dominated by it. The official scores and verdicts of the final test stay as they are, seq10 included.
- **For the organisers:** add frame 186 and the slow deviation in frames 100 to 149, 200 to 299 and 350 to 399 to the questions.
- **Not claimed:** that B3 is accurate to 1 mm. The second opinion shows agreement at 1 to 3 mm with the same camera, not physical accuracy.

By the rule above the questions for the organisers are again the only open task. No further run is planned.
