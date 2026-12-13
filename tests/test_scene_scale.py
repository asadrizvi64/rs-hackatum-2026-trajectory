"""Known sizes for scene_scale.factor, and its fallback when the scene is a different one. Run from the repository root."""
import sys; sys.path[:0] = ["vggt_bench", "."]
import numpy as np, scene_scale as S
from scipy.spatial.transform import Rotation as R
rng = np.random.default_rng(0); X = np.c_[rng.uniform(-2, 2, (900, 2)), rng.uniform(.5, 4, 900)]; unit = lambda f: (f / np.linalg.norm(f, axis=1)[:, None]).astype(np.float32); F = unit(rng.normal(size=(900, 128)))
see = lambda size, seed, n=600: (lambda r: (lambda k: dict(X=size * R.random(random_state=seed).apply(X[k]) + r.normal(0, .5, 3) + r.normal(0, .003, (n, 3)), F=unit(F[k] + r.normal(0, .02, (n, 128)))))(r.choice(900, n, replace=False)))(np.random.default_rng(seed))
true = dict(a=1.004, b=1.000, c=1.007); anchors = {k: (see(v, 10 + i), 1 / v) for i, (k, v) in enumerate(true.items())}      # factor 1/size brings every recording to the true size
for size in (1.0, 1.003, 1.009): k, rep = S.factor(see(size, 99), anchors); print(f"size {size}: factor {k:.5f}, should be {1/size:.5f}, spread {rep['spread']}, {rep['source']}, points {[r['points'] for r in rep['anchors']]}"); assert abs(k * size - 1) < 5e-4
other = dict(X=rng.normal(size=(600, 3)), F=unit(rng.normal(size=(600, 128)))); k, rep = S.factor(other, anchors); print("another scene:", rep); assert rep["source"] == "mean of the anchors"
