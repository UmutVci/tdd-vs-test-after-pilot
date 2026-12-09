#!/usr/bin/env bash
# Runs one phase of the experiment: reads or generates the schedule, runs every entry
# sequentially via run_one.sh, then runs the analysis.
# Usage: scripts/run_experiment.sh <calibration|main> <runs_per_condition> <seed> <task_id> [<task_id> ...]
#
# Schedule: data/<phase>/schedule.csv (slot,block,task_id,condition,run_id). Per block every
# task x condition appears once, in random order (seeded). An existing schedule is reused
# (arguments after <phase> are then ignored); runs whose output folder exists are skipped,
# so an interrupted phase can be continued with the same command.
# Calibration is read blind to the condition: run and analysis output goes to
# data/<phase>/logs/ and the final summary is the pooled one (summarize.py --pooled).
set -uo pipefail

scripts_dir="$(cd "$(dirname "$0")" && pwd)"
source "$scripts_dir/agent_config.sh"

if [[ $# -lt 4 || ! "$1" =~ ^(calibration|main)$ || ! "$2" =~ ^[0-9]+$ || ! "$3" =~ ^[0-9]+$ ]]; then
    echo "Usage: $0 <calibration|main> <runs_per_condition> <seed> <task_id> [<task_id> ...]" >&2
    exit 2
fi
phase="$1" runs_per_condition="$2" seed="$3"
shift 3
export TDD_PILOT_PHASE="$phase"

phase_dir="$DATA_ROOT/$phase"
schedule="$phase_dir/schedule.csv"
mkdir -p "$phase_dir/logs"
if [[ -e "$schedule" ]]; then
    echo "Reusing existing schedule $schedule"
else
    "$PYTHON" "$scripts_dir/task_tool.py" schedule "$runs_per_condition" "$seed" "$@" > "$schedule.tmp" \
        && mv "$schedule.tmp" "$schedule" || { rm -f "$schedule.tmp"; exit 1; }
    echo "Wrote schedule $schedule (seed $seed)"
fi

while IFS=, read -r slot block task_id condition run_id; do
    out_dir="$DATA_ROOT/$phase/$task_id/${condition}_${run_id}"
    if [[ -e "$out_dir" ]]; then
        echo "slot $slot: already exists, skipped"
        continue
    fi
    log="$phase_dir/logs/slot_$slot.log"
    status=0
    if [[ "$phase" == "calibration" ]]; then
        TDD_PILOT_SCHEDULE_SLOT="$slot" "$scripts_dir/run_one.sh" "$task_id" "$condition" "$run_id" > "$log" 2>&1 || status=$?
        echo "slot $slot: finished (exit $status)"
    else
        TDD_PILOT_SCHEDULE_SLOT="$slot" "$scripts_dir/run_one.sh" "$task_id" "$condition" "$run_id" 2>&1 | tee "$log"
        status=${PIPESTATUS[0]}
        [[ $status -eq 0 ]] || echo "slot $slot ($task_id ${condition}_$run_id) failed with exit $status" >&2
    fi
done < <(tail -n +2 "$schedule" | tr -d '\r')

if [[ "$phase" == "calibration" ]]; then
    {
        "$PYTHON" "$scripts_dir/check_process.py" --phase "$phase"
        "$PYTHON" "$scripts_dir/evaluate.py" --phase "$phase"
    } > "$phase_dir/logs/analysis.log" 2>&1
    "$PYTHON" "$scripts_dir/summarize.py" --phase "$phase" --pooled
else
    "$PYTHON" "$scripts_dir/check_process.py" --phase "$phase"
    "$PYTHON" "$scripts_dir/evaluate.py" --phase "$phase"
    "$PYTHON" "$scripts_dir/summarize.py" --phase "$phase"
fi
