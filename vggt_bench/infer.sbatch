#!/bin/bash
#SBATCH --job-name=vggt-infer
#SBATCH --account=p_scads_mlhpc
#SBATCH --partition=alpha
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=6
#SBATCH --mem=64G
#SBATCH --time=00:30:00
#SBATCH --output=logs/%x_%j.out

# One recording, one GPU. Submit from the workspace folder:
#   sbatch code/vggt_bench/infer.sbatch seq01 128 2      (recording, window in stereo pairs, passes)
set -eo pipefail
SEQ=$1; W=${2:-128}; PASSES=${3:-1}
WS=${WS:?set WS to the workspace folder}
module purge
module load release/24.04 GCCcore/12.3.0 Python/3.11.3
source "$WS/venv/bin/activate"
export HF_HOME="$WS/hf" HF_HUB_OFFLINE=1
MODEL="$WS/hf/hub/models--facebook--VGGT-1B/snapshots/860abec7937da0a4c03c41d3c269c366e82abdf9"

cd "$WS/code"
echo "job=$SLURM_JOB_ID node=$(hostname) commit=$(git rev-parse --short HEAD) seq=$SEQ window=$W passes=$PASSES"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
python -u vggt_bench/vggt_infer.py --rec "$WS/data/$SEQ" --window "$W" --passes "$PASSES" --model "$MODEL" \
  --out "$WS/results/infer/${SEQ}_w${W}_$SLURM_JOB_ID.npz"
