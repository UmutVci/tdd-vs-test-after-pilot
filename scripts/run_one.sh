#!/usr/bin/env bash
# Runs one headless agent session.
# Usage: TDD_PILOT_PHASE=<calibration|main> scripts/run_one.sh <task_id> <tdd|test_after> <run_id>
#        scripts/run_one.sh --render-prompt-only <task_id> <tdd|test_after>   (prints the prompt, no agent)
# Optional: TDD_PILOT_SCHEDULE_SLOT (recorded in run_meta.json), TDD_PILOT_DATA_DIR (data root).
set -euo pipefail

scripts_dir="$(cd "$(dirname "$0")" && pwd)"
project_dir="$(cd "$scripts_dir/.." && pwd)"
if [[ -d "$project_dir/.venv/Scripts" ]]; then
    python_bin="$project_dir/.venv/Scripts/python"
else
    python_bin="$project_dir/.venv/bin/python"
fi

usage() {
    echo "Usage: TDD_PILOT_PHASE=<calibration|main> $0 <task_id> <tdd|test_after> <run_id>" >&2
    echo "       $0 --render-prompt-only <task_id> <tdd|test_after>" >&2
    exit 2
}

if [[ "${1:-}" == "--render-prompt-only" ]]; then
    [[ $# -eq 3 ]] || usage
    exec "$python_bin" "$scripts_dir/task_tool.py" render "$2" "$3"
fi

[[ $# -eq 3 && "$2" =~ ^(tdd|test_after)$ && "$3" =~ ^[0-9]+$ && "$1" =~ ^[a-z][a-z0-9_]*$ ]] || usage
task_id="$1"
condition="$2"
run_id="$3"
phase="${TDD_PILOT_PHASE:-}"
if [[ ! "$phase" =~ ^(calibration|main)$ ]]; then
    echo "TDD_PILOT_PHASE must be 'calibration' or 'main' (got '${phase}')" >&2
    exit 2
fi
name="${condition}_${run_id}"

# Same overrides as scripts/common.py / task_tool.py, so prompt, template, SPEC and hidden tests agree.
task_dir="${TDD_PILOT_TASKS_DIR:-$project_dir/tasks}/$task_id"
hidden_file="${TDD_PILOT_HIDDEN_DIR:-$project_dir/hidden_tests}/$task_id/test_hidden.py"
for required in "$task_dir/task.json" "$task_dir/SPEC.md" "$task_dir/template" "$hidden_file"; do
    if [[ ! -e "$required" ]]; then
        echo "Missing task file: $required" >&2
        exit 1
    fi
done
if ! cmp -s "$task_dir/SPEC.md" "$task_dir/template/SPEC.md"; then
    echo "tasks/$task_id/SPEC.md and template/SPEC.md differ" >&2
    exit 1
fi

source "$scripts_dir/agent_config.sh"

workspace="$RUNS_ROOT/$phase/$task_id/$name"
log_dir="$workspace.logs"
out_dir="$DATA_ROOT/$phase/$task_id/$name"
if [[ -e "$out_dir" ]]; then
    echo "Output directory $out_dir already exists; refusing to overwrite it" >&2
    exit 1
fi

# Render first: aborts (set -e) if a placeholder stays unrendered, before any workspace exists.
prompt="$("$PYTHON" "$scripts_dir/task_tool.py" render "$task_id" "$condition")"
init_workspace "$workspace" "$task_dir/template"
mkdir -p "$log_dir"
printf '%s\n' "$prompt" > "$log_dir/prompt.txt"

label="$phase/$task_id/$name"
echo "[$label] workspace: $workspace"
echo "[$label] starting agent ($MODEL, effort $EFFORT, budget \$$MAX_BUDGET_USD, timeout ${TIMEOUT_SECONDS}s)"
started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
start_epoch="$(date +%s)"
agent_exit=0
run_agent "$workspace" "$prompt" "$log_dir/transcript.jsonl" "$log_dir/stderr.log" || agent_exit=$?
end_epoch="$(date +%s)"
finished_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "[$label] agent finished with exit code $agent_exit after $((end_epoch - start_epoch))s"

# Collect artefacts.
mkdir -p "$out_dir"
cp "$log_dir/prompt.txt" "$log_dir/transcript.jsonl" "$log_dir/stderr.log" "$out_dir/"
if [[ -d "$workspace/.testlog" ]]; then
    cp -r "$workspace/.testlog" "$out_dir/testlog"
else
    mkdir -p "$out_dir/testlog"
fi
git -C "$workspace" log --stat > "$out_dir/git_log_stat.txt"
git -C "$workspace" status --porcelain > "$out_dir/git_status_final.txt"
cp -r "$workspace" "$out_dir/workspace"

claude_version="$("$CLAUDE_BIN" --version 2>/dev/null || echo unknown)"
RUN_TASK_ID="$task_id" RUN_PHASE="$phase" RUN_CONDITION="$condition" RUN_ID="$run_id" \
RUN_WORKSPACE="$workspace" RUN_MODEL="$MODEL" RUN_CONFIG_VERSION="$CONFIG_VERSION" RUN_EFFORT="$EFFORT" \
RUN_MAX_BUDGET="$MAX_BUDGET_USD" RUN_TIMEOUT="$TIMEOUT_SECONDS" RUN_CLAUDE_VERSION="$claude_version" \
RUN_STARTED="$started_at" RUN_FINISHED="$finished_at" RUN_WALL="$((end_epoch - start_epoch))" \
RUN_AGENT_EXIT="$agent_exit" RUN_SLOT="${TDD_PILOT_SCHEDULE_SLOT:-}" \
RUN_SPEC_FILE="$task_dir/SPEC.md" RUN_HIDDEN_FILE="$hidden_file" \
"$PYTHON" - "$out_dir" <<'PY'
import hashlib
import json
import os
import sys
from pathlib import Path

env = os.environ
out = Path(sys.argv[1])


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


result = None
for line in (out / "transcript.jsonl").read_text(encoding="utf-8", errors="replace").splitlines():
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        continue
    if event.get("type") == "result":
        result = event

agent_exit = int(env["RUN_AGENT_EXIT"])
meta = {
    "task_id": env["RUN_TASK_ID"],
    "phase": env["RUN_PHASE"],
    "condition": env["RUN_CONDITION"],
    "run_id": env["RUN_ID"],
    "schedule_slot": int(env["RUN_SLOT"]) if env["RUN_SLOT"].isdigit() else None,
    "workspace": env["RUN_WORKSPACE"],
    "model": env["RUN_MODEL"],
    "config_version": env["RUN_CONFIG_VERSION"],
    "effort": env["RUN_EFFORT"],
    "max_budget_usd": float(env["RUN_MAX_BUDGET"]),
    "timeout_seconds": int(env["RUN_TIMEOUT"]),
    "claude_version": env["RUN_CLAUDE_VERSION"],
    "started_at": env["RUN_STARTED"],
    "finished_at": env["RUN_FINISHED"],
    "wall_seconds": int(env["RUN_WALL"]),
    "agent_exit_code": agent_exit,
    "timed_out": agent_exit == 124,
    "prompt_sha256": sha256(out / "prompt.txt"),
    "spec_sha256": sha256(env["RUN_SPEC_FILE"]),
    "hidden_tests_sha256": sha256(env["RUN_HIDDEN_FILE"]),
    "result": None,
}
if result is not None:
    meta["result"] = {k: result.get(k) for k in (
        "subtype", "is_error", "duration_ms", "duration_api_ms", "num_turns",
        "total_cost_usd", "terminal_reason", "stop_reason", "usage", "permission_denials")}
(out / "run_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
PY
echo "[$label] artefacts copied to $out_dir"
