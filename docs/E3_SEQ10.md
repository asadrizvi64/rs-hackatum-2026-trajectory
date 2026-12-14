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
