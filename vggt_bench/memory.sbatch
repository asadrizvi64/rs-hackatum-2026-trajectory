#!/bin/bash
#SBATCH --job-name=vggt-memory
#SBATCH --account=p_scads_mlhpc
#SBATCH --partition=alpha
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=6
#SBATCH --mem=48G
#SBATCH --time=00:15:00
#SBATCH --output=logs/%x_%j.out

# Queue item 2: peak GPU memory of one VGGT forward pass on random images. No recording is read.
# Submit from the workspace folder: sbatch code/vggt_bench/memory.sbatch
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

# Append to a copy of the run log, so the clone stays clean and the run ids continue.
RUNS="$WS/results/vggt_runs_$SLURM_JOB_ID.csv"
cp results/vggt_runs.csv "$RUNS"
python -u vggt_bench/memory_test.py --model "$MODEL" --images 32 64 128 256 --runs-csv "$RUNS" --tag mem-v1
echo "MEMORY_DONE"
