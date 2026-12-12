"""Known answer: fake scene, perturbed calibration, mounting and delay. Does the fit recover them?"""
import sys; sys.path[:0] = ["vggt_bench", "."]  # run from the repository root
import numpy as np, common as C, diag_calibration as Q
from scipy.spatial.transform import Rotation as R
rng = np.random.default_rng(1); n = 200; t = np.arange(n) / 30 * 1000.
T = np.tile(np.eye(4), (n, 1, 1)); s = np.linspace(0, 6, n); T[:, :3, 3] = np.c_[.2 * np.sin(s), .15 * np.cos(1.3 * s), .1 * np.sin(.7 * s)]; T[:, :3, :3] = R.from_rotvec(np.c_[.3 * np.sin(1.1 * s), .3 * np.cos(.9 * s), .2 * np.sin(s)]).as_matrix()
X = np.c_[rng.uniform(-1.5, 1.5, (3000, 2)), rng.uniform(.6, 3, 3000)]
f, r, j = (v.ravel() for v in np.meshgrid(np.arange(0, n, 4), [0, 1], np.arange(len(X)), indexing="ij")); o = np.lexsort((r, f, j)); f, r, j = f[o], r[o].astype(bool), j[o]
K = np.array([370.4, 370.4, 502., 305.]); right = np.c_[np.eye(3), [-.05, 0, 0]]
true = np.array([.004, -.003, .002, .003, -.006, .002, .004, 2e-4, 1e-4, -5e-5, 1e-4, 5e-5, -2e-4, 1., .8, -.5, .004, -.002, 3e-4, -2e-4, .6, .3, -.2, .003, .001, -1e-4, 2e-4])
P = Q.Problem((f, r, j, np.zeros((len(f), 2)), X, K, right), t, T); uv = P.project(true, X)
ok = (uv[:, 0] > 0) & (uv[:, 0] < 960) & (uv[:, 1] > 0) & (uv[:, 1] < 600); size = np.bincount(j[ok], minlength=len(X)); ok &= size[j] >= 8; _, jj = np.unique(j[ok], return_inverse=True)
P = Q.Problem((f[ok], r[ok], jj, uv[ok] + rng.normal(0, .3, (ok.sum(), 2)), X, K, right), t, T); X0 = X[np.unique(j[ok])] + rng.normal(0, .005, (jj.max() + 1, 3))
p, Y, e, c = P.fit(range(Q.N), np.zeros(Q.N), X0, 30); print(len(jj), "obs; error in units of one step (largest)", np.abs((p - true) / Q.UNIT).max().round(3)); print(np.round((p - true) / Q.UNIT, 3)); print("residual median", np.median(np.linalg.norm(e, axis=1)).round(4), "expected", round(.3 * 1.1774, 4))
