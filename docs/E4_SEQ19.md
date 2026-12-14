# E4. Stereo DROID-SLAM on seq19, the hidden recording with a warning

Written 2026-12-14, before DROID-SLAM was run on seq19. Results are added below the line at the end and nothing above it is changed afterwards.
Labels: **M** measured, **D** derived, **H** hypothesis.

## Why

seq19 is the only one of the ten recordings without a reference that got a warning (`docs/HIDDEN_SEQ11_20.md`): B3 and C0 are 2.07 mm apart, 0.07 mm above the limit. It is also the fastest of the ten. That alone does not show a tracking failure. A third, independent program can tell which of the two paths is the odd one out.

The same experiment was done on seq10 (`docs/E3_SEQ10.md`). It is not repeated. Its numbers are used for comparison only.

## Setup

- **DROID:** `vggt_bench/droid_stereo.py` unchanged, as in E1 to E3 (code `19a67c5`, DROID-SLAM `2dfd39f`, EuRoC settings). Three runs on one cluster GPU.
- **B3 and C0:** the finished outputs of seq19, unchanged (`results/hidden/sha256.json`).
- **Comparison:** `vggt_bench/method_disagreement.py --reference-free`. The new switch leaves out the parts that need a reference. On seq10 the script still gives the stored result of E3 exactly, with and without the switch.

## Questions and rules

| ID | Question | Rule |
|---|---|---|
| E4a | Does DROID-SLAM support the path of B3? | **supports B3** if in all three runs the distance DROID to B3 is at most 1.04 mm (half of C0 to B3) and smaller than DROID to C0. **Against B3** if in all three runs DROID is closer to C0 than to B3, or 2.07 mm or more away from B3. Otherwise **open** |
| E4b | Do B3 and DROID disagree in blurred frames? | As E3b. Local disagreement: change of the difference of the two paths over 5 frames, the 10% largest are flagged. **Supported** if their median sharpness rank is below 0.25 and p < 0.05 (circular shifts) |
| E4c | Do they disagree where the camera turns fast? This was a hint on seq10 (median rank 0.25, p 0.002) and is tested here | **Supported** if the median rank of the flagged frames is at most 0.30 (0 = fastest turn) and p < 0.05 |

The frames with the largest disagreement are listed and looked at. That part is exploratory.

## Expected (H)

- E4a: supports B3, about 0.5 to 1.3 mm. It was 0.4 mm on slow recordings and 1.35 mm on seq10, which is slightly faster than seq19. This can miss the limit of 1.04 mm and end as open.
- E4b: not supported, as on seq10.
- E4c: supported.

## What it cannot show

- **No accuracy.** There is no reference. If both programs agree, an error that they share stays invisible: they use the same images and the same calibration.
- One recording of one camera.

## What happens next

- **In every case** the path of seq19 and the packed file with the ten paths stay as they are. Nothing is replaced by a DROID-SLAM path and nothing is tuned.
- **Supports B3:** the warning stays in the table, with the note that a third program agrees with B3.
- **Against B3 or open:** seq19 is listed as uncertain.

---
