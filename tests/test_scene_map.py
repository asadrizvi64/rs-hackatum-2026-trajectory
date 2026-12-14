"""Known answer for scene_map.locate and judge: synthetic map, true poses, fake image and reference errors. Run from the repository root."""
import sys; sys.path[:0] = ["vggt_bench", "."]
import numpy as np, scene_map as M
from scipy.spatial.transform import Rotation as R
rng = np.random.default_rng(0); n = 601; s = np.linspace(0, 20, n)
T = np.tile(np.eye(4), (n, 1, 1)); T[:, :3, 3] = np.c_[.2 * np.sin(s * .6), .12 * np.cos(.9 * s), .08 * np.sin(.4 * s)]; T[:, :3, :3] = R.from_rotvec(np.c_[.2 * np.sin(.7 * s), .25 * np.cos(.5 * s), .1 * np.sin(s)]).as_matrix()
X = np.c_[rng.uniform(-1.5, 1.5, (400, 2)), rng.uniform(.8, 3, 400)]; F = rng.normal(size=(400, 128)); F /= np.linalg.norm(F, axis=1)[:, None]; K = [370.4, 370.4, 502., 305.]; right = np.array([-.05, 0, 0]); obs = []
for k in range(n):
    x = (X - T[k, :3, 3]) @ T[k, :3, :3]
    for side in (0, 1): q = x + side * right; u = np.c_[K[0] * q[:, 0] / q[:, 2] + K[2], K[1] * q[:, 1] / q[:, 2] + K[3]]; ok = (q[:, 2] > .3) & (u > 0).all(1) & (u[:, 0] < 960) & (u[:, 1] < 600); obs += [(i, k, side, *(u[i] + rng.normal(0, .3, 2))) for i in np.flatnonzero(ok)]
g, t = R.from_rotvec([.3, -.2, .5]), np.array([.4, -.1, .2])                          # the other recording's world frame, 0.4% larger
world = dict(X=1.004 * g.apply(X) + t + rng.normal(0, .002, X.shape), F=F.astype(np.float32)); target = dict(X=X + rng.normal(0, .002, X.shape), F=F.astype(np.float32), obs=np.array(obs))
slow = lambda a: a * np.c_[np.sin(s * .5), np.cos(s * .8), np.sin(s * 1.1 + 1)]
for name, ei, er in (("reference wrong", 0, .0012), ("images wrong", .0012, 0), ("half and half", .00085, .00085)):
    V = T.copy(); V[:, :3, 3] += slow(ei); ref = T[:, :3, 3] - slow(er)[::-1]
    L, used, m = M.locate(target, world, V, K, right, .02); r = M.judge(L[:, :3, 3], V[:, :3, 3], ref)
    print(f"{name:16s} {m} points, share:", {k: (v["reference_share"], "±", v["chance_sd"]) for k, v in r.items()}, "second opinion to truth %.2f mm" % M.judge(L[:, :3, 3], V[:, :3, 3], T[:, :3, 3])["all"]["second_vs_reference_mm"])
