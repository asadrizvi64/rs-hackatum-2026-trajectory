#!/usr/bin/env python3
"""Add matches between left frames that are far apart in time (development experiment C4).

The C0 database only matches frames up to 128 frames apart, so nothing ties the start of a recording to its end.
Works on a COPY of the database. Features, matcher options and geometric verification stay as in C0.

    python vggt_bench/add_long_range_matches.py --db work/seq01/database.db --out runs/C4/seq01/database.db --step 8
"""
import argparse
import json
import shutil
import sqlite3
import time
from pathlib import Path

import pycolmap

ALREADY_MATCHED = 128  # largest frame distance in the C0 database


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--step", type=int, default=8, help="use every n-th left frame")
    a = ap.parse_args()
    assert not a.out.exists(), f"{a.out} exists"
    a.out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(a.db, a.out)

    c = sqlite3.connect(a.out)
    names = sorted(n for n, in c.execute("select name from images where name like 'left/%'"))
    before = c.execute("select count(*) from two_view_geometries where rows > 0").fetchone()[0]
    c.close()
    frame = {n: int(Path(n).stem) for n in names}
    keys = [n for n in names if frame[n] % a.step == 0]
    pairs = [(p, q) for i, p in enumerate(keys) for q in keys[i + 1:] if frame[q] - frame[p] > ALREADY_MATCHED]
    listing = a.out.parent / "long_range_pairs.txt"
    listing.write_text("".join(f"{p} {q}\n" for p, q in pairs))

    t0 = time.time()
    o = pycolmap.ImportedPairingOptions()
    o.match_list_path = str(listing)
    pycolmap.match_image_pairs(a.out, pairing_options=o)

    c = sqlite3.connect(a.out)
    ident = dict(c.execute("select name, image_id from images"))
    good, inliers = [], 0
    for p, q in pairs:
        i, j = sorted((ident[p], ident[q]))
        row = c.execute("select rows from two_view_geometries where pair_id = ?", (i * 2147483647 + j,)).fetchone()
        if row and row[0]:
            good.append((frame[p], frame[q], row[0]))
            inliers += row[0]
    after = c.execute("select count(*) from two_view_geometries where rows > 0").fetchone()[0]
    c.close()
    info = {"step": a.step, "pairs_tried": len(pairs), "pairs_verified": len(good), "inliers": inliers, "runtime_s": round(time.time() - t0, 1),
            "verified_pairs_before": before, "verified_pairs_after": after, "pycolmap": pycolmap.__version__,
            "verified_by_distance": {f"{lo}-{lo + 99}": [sum(lo <= q - p < lo + 100 for p, q, _ in good), sum(lo <= frame[q] - frame[p] < lo + 100 for p, q in pairs)] for lo in range(100, 601, 100)}}
    (a.out.parent / "long_range_matches.json").write_text(json.dumps(info, indent=2))
    print(info)


if __name__ == "__main__":
    main()
