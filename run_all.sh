#!/usr/bin/env bash
# Convert -> ORB-SLAM3 x RUNS -> postprocess each -> ensemble -> score, for every recording in $DATA.
#   DATA=~/rs/data ORB=~/ORB_SLAM3 CALIB=calib.json RUNS=5 ./run_all.sh
# Optional (only after calib_check.py says CONSISTENT): IMU_SHIFT=-12 SCALE=1.004
# Re-running skips work that already exists (delete work/raw/* to force new VIO runs).
set -euo pipefail
DATA=${DATA:?set DATA=folder containing one sub-folder per recording}
ORB=${ORB:-$HOME/ORB_SLAM3}
RUNS=${RUNS:-3}
IMU_SHIFT=${IMU_SHIFT:-0}
SCALE=${SCALE:-1.0}
WORK=$(realpath -m "${WORK:-./work}")
KIT=$(cd "$(dirname "$0")" && pwd)
CAL=(); [[ -n "${CALIB:-}" ]] && CAL=(--calib "$(realpath "$CALIB")")
mkdir -p "$WORK"/{euroc,raw,runs,submit,logs}

for rec in "$DATA"/*/; do
  rec=${rec%/}; seq=$(basename "$rec")
  echo "=== $seq"
  [[ -f "$WORK/euroc/$seq/times.txt" ]] || \
    python3 "$KIT/to_euroc.py" "$rec" "$WORK/euroc/$seq" ${CAL[@]+"${CAL[@]}"} --gray --undistort \
      --imu-time-shift-ms "$IMU_SHIFT" > "$WORK/logs/$seq.convert.log"
  for k in $(seq 0 $((RUNS - 1))); do
    name="${seq}_run$k"
    if [[ ! -f "$WORK/raw/f_$name.txt" ]]; then
      (cd "$WORK/raw" && timeout 1800 "$ORB/Examples/Stereo-Inertial/stereo_inertial_euroc" \
          "$ORB/Vocabulary/ORBvoc.txt" "$WORK/euroc/$seq/orbslam3.yaml" \
          "$WORK/euroc/$seq" "$WORK/euroc/$seq/times.txt" "$name" > "$WORK/logs/$name.orb.log" 2>&1) \
        || echo "  ORB-SLAM3 exited non-zero on $name (logs/$name.orb.log)"
    fi
    if [[ -f "$WORK/raw/f_$name.txt" ]]; then
      python3 "$KIT/postprocess.py" "$rec" "$WORK/raw/f_$name.txt" \
        "$WORK/runs/$seq/run$k/trajectory.txt" ${CAL[@]+"${CAL[@]}"} --est-frame imu --stitch \
        --imu-time-shift-ms "$IMU_SHIFT" --scale "$SCALE" > "$WORK/logs/$name.post.log" \
        || echo "  postprocess failed: $name (logs/$name.post.log)"
    else
      echo "  no output from $name"
    fi
  done
  shopt -s nullglob; runs=("$WORK"/runs/"$seq"/run*/trajectory.txt); shopt -u nullglob
  if (( ${#runs[@]} )); then
    python3 "$KIT/ensemble.py" "$rec" "${runs[@]}" -o "$WORK/submit/$seq/trajectory.txt" ${CAL[@]+"${CAL[@]}"} \
      | tee "$WORK/logs/$seq.ensemble.log"
  else
    echo "  !!! no usable run for $seq - this sequence needs manual attention"
  fi
done

python3 "$KIT/evaluate.py" --gt-root "$DATA" --est-root "$WORK/submit" --plot "$WORK/plots" --json "$WORK/scores.json"
echo "submission files: $WORK/submit/<seq>/trajectory.txt"
