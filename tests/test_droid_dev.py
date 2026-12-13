"""Tests of the scoring rules of E2 (docs/E2_DROID_DEV.md). Run: python tests/test_droid_dev.py"""
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "vggt_bench")]
import common as C  # noqa: E402
import droid_dev_score as S  # noqa: E402


def test_compare():
    assert S.compare([1.0, 1.1, 1.05], [1.5])[0] == "better"
    assert S.compare([1.0, 1.1, 1.6], [1.5])[0] == "no difference"
    assert S.compare([1.44, 1.45, 1.46], [1.5])[0] == "no difference"  # gain below the limit
    assert S.compare([2.0, 2.1, 2.2], [1.5, 1.6])[0] == "worse"


def test_verdicts_and_failures():
    ok = lambda *v: [dict(rmse_mm=x, native_poses=601, requested_poses=601) for x in v]
    s = {k: dict(DROID=ok(0.9, 0.91, 0.92), B3=ok(1.5)) for k in S.SEQS}
    assert S.verdicts(s)["E2c"] == "candidate" and all(S.verdicts(s)["E2a"].values())
    s["seq03"]["DROID"][1] = dict(failed="no trajectory")
    v = S.verdicts(s)
    assert v["E2c"] == "mixed" and not v["E2a"]["seq03"] and v["E2b"]["seq03"]["verdict"] == "worse"


def test_common_error_is_found():
    """Two paths with a known common error of 0.9 mm and own errors of 0.6 and 0.3 mm."""
    rng, n = np.random.default_rng(0), 6000
    t, noise = [f"{33.366 * k:.3f}" for k in range(n)], lambda mm: rng.normal(size=(n, 3)) * mm / 1000 / np.sqrt(3)
    p = 0.2 * np.c_[np.sin(np.arange(n) / 90), np.cos(np.arange(n) / 70), np.sin(np.arange(n) / 50)]
    q = R.identity(n).as_quat()
    common = noise(0.9)
    with tempfile.TemporaryDirectory() as td:
        f = [Path(td) / f"{k}.txt" for k in "rab"]
        for x, pos in zip(f, (p + common, p + noise(0.6), p + noise(0.3))):
            C.write_trajectory(x, t, C.poses_from_tq(pos, q))
        d = S.shared(*f, False)
    assert abs(d["common_mm"] - 0.9) < 0.03 and abs(d["own_first_mm"] - 0.6) < 0.05 and abs(d["own_second_mm"] - 0.3) < 0.05, d


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok ", name)
