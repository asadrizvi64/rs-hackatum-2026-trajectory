#!/bin/bash
#SBATCH --job-name=omega-infer
#SBATCH --account=p_scads_mlhpc
#SBATCH --partition=alpha
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=6
#SBATCH --mem=64G
#SBATCH --time=00:40:00
#SBATCH --output=logs/%x_%j.out

# VGGT-Omega on seq01 (development only). Submit from /data/horse/ws/syas272h-vggt/omega:
#   sbatch scripts/omega_infer.sbatch CHECKPOINT [EXPECTED_SHA256] [PASSES=2] [RESOLUTION=512]
set -eo pipefail
CKPT=$1; SHA=${2:-}; PASSES=${3:-2}; RES=${4:-512}
WS=/data/horse/ws/syas272h-vggt; OM=$WS/omega
[ -f "$CKPT" ] || { echo "no checkpoint: $CKPT"; exit 1; }
module purge
module load release/24.04 GCCcore/12.3.0 Python/3.11.3
source "$OM/venv/bin/activate"
cd "$OM"
echo "job=$SLURM_JOB_ID node=$(hostname) ckpt=$CKPT passes=$PASSES resolution=$RES"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
python -u scripts/omega_infer.py --rec "$WS/data/seq01" --ckpt "$CKPT" --expected-sha256 "$SHA" --window 128 \
  --passes "$PASSES" --resolution "$RES" --out "$OM/results/seq01_w128_omega${RES}_$SLURM_JOB_ID.npz"
sha256sum "$OM/results/seq01_w128_omega${RES}_$SLURM_JOB_ID.npz"
