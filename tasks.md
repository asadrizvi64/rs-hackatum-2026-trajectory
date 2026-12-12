# Active research tasks (at most three)

Decision of the review on 2026-12-13: **PIVOT**, see `docs/RESEARCH_STATE.md`. Finished tasks: `docs/TASK_HISTORY.md`.

## T4. MAP-LOC: who owns the slow error? (diagnostic, uses the reference)

- **Problem:** with scale removed, 75 to 83% of the squared error after frame 45 is slower than 0.5 Hz, and the inertial sensors cannot judge it.
- **Hypothesis:** the slow error belongs mostly to the reference.
- **For:** revisits inside a recording; a fitted calibration does not remove it. **Against:** the recording-dependent scale turned out to be ours.
- **Test:** all recordings show the same rigid scene. Locate each recording in a map made only from another recording. This gives a trajectory that does not use the recording's own 3D points. Two maps per recording, each built once from image poses and once from reference poses. Scale removed, frames 45 and later.
- **Measure:** share of the slow image-reference difference that belongs to the reference, as in `results/diag_attribution_heldout.json`.
- **Decision limits:** share above 0.8 on all three recordings: our shape is not the limit, accuracy work stops and the reference question goes to the organisers. Below 0.5 on any recording: our slow error can be reduced, and a joint adjustment of several recordings is tested next. In between: not decided.
- **Weakness:** a camera error that is the same in all recordings counts as a reference error. T2 limits its size.
- **Cost:** about 30 min on the laptop, no new reconstruction.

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

T4 decides between stopping accuracy work and a joint adjustment. Then the configuration is frozen before any fresh recording is opened. The freeze needs the user's go-ahead, because the fresh recordings can be used only once.
