# Active tasks (at most three)

Decision on 2026-12-13 after T4: **STOP** work on the trajectory shape, **ESCALATE** the accuracy of the reference to the organisers. See `docs/RESEARCH_STATE.md`. Finished tasks: `docs/TASK_HISTORY.md`.

## T5. SCENE-SCALE: one scale for all recordings through the shared scene

- **Problem:** the best scale differs by 0.4% between recordings, 0.1 to 0.4 mm in the score.
- **Hypothesis:** the size of the shared scene shows each recording's scale relative to the others.
- **For:** after scaling to the reference the scene has the same size in all recordings within 0.1%. With the scale carried over from the other two recordings: 1.668, 0.989 and 1.013 mm, mean 1.223, against 1.261 with a plain factor and 1.216 with a perfect scale. **Against:** three recordings only; the size ratio itself is uncertain by about 0.1%, more than its formal error of 0.03%.
- **Accept:** on recordings not used so far, a smaller scale error than the plain factor. This can only be tested after the freeze.
- **Now:** put the method into the repository with fixed settings. No tuning on scores.

## T6. TIME: clean runtime and memory of each stage

- **Problem:** all runtimes in the log were measured while other jobs ran.
- **Measure:** decoding, features, matching, mapping, start poses and refinement on one recording with nothing else running.
- **Decision:** matching took 72% of the time on seq06. If that holds, only fewer image pairs make the method much faster.
- **Cost:** about 2 h on the laptop.

## Next decision

After T6: freeze the configuration and test it once on the fresh recordings. The freeze needs the user's go-ahead, because those recordings can be used only once. No further work on the trajectory shape until the reference has been checked independently.
