#!/bin/bash
#SBATCH --job-name=vggt-probe
#SBATCH --account=p_scads_mlhpc
#SBATCH --partition=alpha
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=6
#SBATCH --mem=48G
#SBATCH --time=00:10:00
#SBATCH --output=logs/%x_%j.out

# Queue item 1: VGGT API probe on random images. No recording is read.
# Submit from the workspace folder: sbatch code/vggt_bench/probe.sbatch
set -eo pipefail
WS=${WS:?set WS to the workspace folder}
module purge
module load release/24.04 GCCcore/12.3.0 Python/3.11.3
source "$WS/venv/bin/activate"
export HF_HOME="$WS/hf" HF_HUB_OFFLINE=1
MODEL="$WS/hf/hub/models--facebook--VGGT-1B/snapshots/860abec7937da0a4c03c41d3c269c366e82abdf9"

cd "$WS/code"
echo "job=$SLURM_JOB_ID node=$(hostname) commit=$(git rev-parse --short HEAD)"
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv
python --version
pip freeze | grep -iE '^(torch|torchvision|numpy|vggt|huggingface)'

start=$SECONDS
python -u vggt_bench/vggt_probe.py --model "$MODEL" --out "$WS/results/vggt_probe.json"
echo "PROBE_OK runtime_s=$((SECONDS - start))"
