# Active tasks (at most three)

Decision on 2026-12-13 after T4: **STOP** work on the trajectory shape, **ESCALATE** the accuracy of the reference to the organisers. See `docs/RESEARCH_STATE.md`. Finished tasks: `docs/TASK_HISTORY.md`.

## T5. SCENE-SCALE: one scale for all recordings through the shared scene

- **Status:** finished as far as development data allow. Fixed settings in `vggt_bench/scene_scale.py`. Leave one recording out, B3 start: 1.651, 0.991 and 1.012 mm, mean 1.218 (no scale 1.432, plain factor 1.261, perfect scale 1.215).
- **Regression:** P95 of seq01 rises from 2.76 to 3.33 mm. It comes from the first 45 frames, where the reference looks faulty. In the other frames it falls from 2.53 to 2.13 mm.
- **Open:** works on new recordings? Only the final test can show it.

## T7. Final test

- **Status:** proposal written in section 12 of `docs/PREREG_VGGT.md`. Script `vggt_bench/final_test.py`, rehearsed on seq03 from the video without errors: C0 1.374, C1 1.040 (its scale was fitted on seq03 too), B3 1.128, B3_plain 1.037, B3_scene 0.986 mm, 51 min. The user approved the freeze and the final test on 2026-12-13. **Running.** Nothing is changed and no reference is opened until all seven recordings have finished.

## Next decision

After the final test: the final engineering review. No further work on the trajectory shape until the reference has been checked independently.
