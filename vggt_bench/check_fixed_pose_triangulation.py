#!/usr/bin/env python3
"""Which pycolmap options keep the given poses, rig and intrinsics fixed during triangulation?

Synthetic stereo-rig data only (1 rig, 2 cameras, 12 frames, 400 points). No recording is read.
Used for Method B in docs/PREREG_VGGT.md section 3. Tested with pycolmap 4.2.1.

    python vggt_bench/check_fixed_pose_triangulation.py
"""
import copy
import tempfile
from pathlib import Path

import numpy as np
import pycolmap


def frame_poses(r):
    return {k: np.asarray(f.rig_from_world.matrix()).copy() for k, f in r.frames.items()}


def rig_poses(r):
    return {(a, b): np.asarray(t.matrix()).copy()
            for a, rig in r.rigs.items() for b, t in enumerate(rig.non_ref_sensors.values())}


def intrinsics(r):
    return {k: np.array(c.params) for k, c in r.cameras.items()}


def change(a, b):
    return max(np.abs(a[k] - b[k]).max() for k in a)


def report(label, before, after):
    d = [change(f(before), f(after)) for f in (frame_poses, rig_poses, intrinsics)]
    print(f"{label}: points {after.num_points3D()}, frame poses {d[0]:.1e}, rig {d[1]:.1e}, intrinsics {d[2]:.1e}")
    return d


def main():
    pycolmap.set_random_seed(0)
    print("pycolmap", pycolmap.__version__, "- largest change of any matrix entry or parameter:")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        td = Path(td)
        db_path = td / "database.db"
        o = pycolmap.SyntheticDatasetOptions()
        o.num_rigs, o.num_cameras_per_rig, o.num_frames_per_rig, o.num_points3D = 1, 2, 12, 400
        db = pycolmap.Database.open(db_path)
        init = pycolmap.synthesize_dataset(o, db)
        db.close()
        rng = np.random.default_rng(0)  # imperfect start poses, as from VGGT
        for f in init.frames.values():
            m = f.rig_from_world
            f.rig_from_world = pycolmap.Rigid3d(m.rotation, np.asarray(m.translation) + rng.normal(0, 0.002, 3))

        def triangulate(name, opts):
            (td / name).mkdir()
            return pycolmap.triangulate_points(copy.deepcopy(init), db_path, td, td / name, clear_points=True,
                                               options=opts, refine_intrinsics=False)

        report("triangulation, default options", init, triangulate("default", pycolmap.IncrementalPipelineOptions()))

        opts = pycolmap.IncrementalPipelineOptions()
        opts.ba_refine_sensor_from_rig = False
        tri = triangulate("fixed", opts)
        d_tri = report("triangulation, ba_refine_sensor_from_rig=False", init, tri)

        ba = pycolmap.BundleAdjustmentOptions()
        ba.refine_focal_length = ba.refine_principal_point = ba.refine_extra_params = False
        ba.refine_sensor_from_rig = False
        full = copy.deepcopy(tri)
        pycolmap.bundle_adjustment(full, ba)
        d_ba = report("full BA, rig and intrinsics fixed", tri, full)

    assert max(d_tri) < 1e-9, "triangulation moved something that must stay fixed"
    assert max(d_ba[1:]) < 1e-9 and d_ba[0] > 0, "BA must move the poses only"
    print("ALL PASS")


if __name__ == "__main__":
    main()
