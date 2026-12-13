#!/usr/bin/env bash
# Runs one headless agent session (one session per stage; most tasks have a single stage).
# Usage: TDD_PILOT_PHASE=<calibration|main> scripts/run_one.sh <task_id> <tdd|test_after> <run_id>
#        scripts/run_one.sh --render-prompt-only <task_id> <tdd|test_after> [<stage>]   (prints the prompt, no agent)
# Optional: TDD_PILOT_SCHEDULE_SLOT (recorded in run_meta.json), TDD_PILOT_DATA_DIR (data root).
#
# Multi-stage tasks (task.json "stages"): all stages run in ONE workspace. Before stage k>1 the
# orchestrator copies tasks/<task>/changes/<change file> into the workspace root and commits only that
# file ("chore: add <file>", identity tdd-pilot-orchestrator). Agent failures (timeout, budget stop, no
# commit) do not stop the run; an infrastructure failure (no result event or 0 turns) does.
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
    echo "       $0 --render-prompt-only <task_id> <tdd|test_after> [<stage>]" >&2
    exit 2
}

if [[ "${1:-}" == "--render-prompt-only" ]]; then
    [[ $# -eq 3 || $# -eq 4 ]] || usage
    exec "$python_bin" "$scripts_dir/task_tool.py" render "${@:2}"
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
hidden_dir="${TDD_PILOT_HIDDEN_DIR:-$project_dir/hidden_tests}/$task_id"
for required in "$task_dir/task.json" "$task_dir/SPEC.md" "$task_dir/template"; do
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

# Stage table (validates task.json) and existence of every stage's hidden test file.
stage_change=()
stage_hidden=()
while read -r stage_index stage_change_file stage_hidden_file; do
    stage_change[stage_index]="$stage_change_file"
    stage_hidden[stage_index]="$hidden_dir/$stage_hidden_file"
done < <("$PYTHON" "$scripts_dir/task_tool.py" stages "$task_id" | tr -d '\r')
num_stages="${#stage_change[@]}"
if [[ "$num_stages" -lt 1 ]]; then
    echo "No stages found for task $task_id" >&2
    exit 1
fi
"$PYTHON" "$scripts_dir/task_tool.py" check-hidden "$task_id"

workspace="$RUNS_ROOT/$phase/$task_id/$name"
out_dir="$DATA_ROOT/$phase/$task_id/$name"
# Logs, snapshots and the stage table are staged OUTSIDE the runs root (an agent must not find earlier
# stages' transcripts or hidden/change file paths via ".."); they are copied to out_dir at the end.
staging="$DATA_ROOT/.staging/$phase/$task_id/$name"
log_dir="$staging/logs"
stages_file="$staging/stages.tsv"
if [[ -e "$out_dir" ]]; then
    echo "Output directory $out_dir already exists; refusing to overwrite it" >&2
    exit 1
fi
if [[ -e "$staging" ]]; then
    echo "Staging directory $staging already exists (interrupted run?); archive it to runs_archive/ first (never delete a run)" >&2
    exit 1
fi

# Render all prompts first: aborts (set -e) if a placeholder stays unrendered, before any workspace exists.
stage_prompt=()
for ((stage = 1; stage <= num_stages; stage++)); do
    stage_prompt[stage]="$("$PYTHON" "$scripts_dir/task_tool.py" render "$task_id" "$condition" "$stage")"
done
init_workspace "$workspace" "$task_dir/template"
mkdir -p "$log_dir"
if [[ "$num_stages" -gt 1 ]]; then
    : > "$stages_file"
fi

# Orchestrator commit of a change file; only that file is committed (pathspec), other staged or
# unstaged agent changes stay untouched. Hooks are disabled. Usage: commit_change_file <workspace> <source> <file>
commit_change_file() {
    # Called inside "if !", where set -e is inactive: every step is part of the && chain.
    local ws="$1" source_file="$2" change="$3"
    cp "$source_file" "$ws/$change" && (
        cd "$ws" \
        && export "${GIT_ISOLATION_ENV[@]}" \
        && export GIT_AUTHOR_NAME=tdd-pilot-orchestrator GIT_AUTHOR_EMAIL=orchestrator@tdd-pilot.invalid \
        && export GIT_COMMITTER_NAME=tdd-pilot-orchestrator GIT_COMMITTER_EMAIL=orchestrator@tdd-pilot.invalid \
        && git add -- "$change" \
        && git -c core.hooksPath=/dev/null commit --no-verify -q -m "chore: add $change" -- "$change"
    )
}

# Native path for the TSV read by Python (Git Bash converts only arguments and environment variables).
native_path() { cygpath -m "$1" 2>/dev/null || printf '%s\n' "$1"; }

testlog_lines() {
    local file="$workspace/.testlog/test_runs.jsonl"
    if [[ -f "$file" ]]; then grep -c '' "$file" || true; else echo 0; fi
}

label="$phase/$task_id/$name"
echo "[$label] workspace: $workspace ($num_stages stage(s))"
infra_stage=""
infra_reason=""
agent_exit=0
for ((stage = 1; stage <= num_stages; stage++)); do
    if [[ "$num_stages" -eq 1 ]]; then suffix=""; else suffix="_stage$stage"; fi
    change_file="${stage_change[stage]}"
    if [[ "$stage" -gt 1 ]]; then
        if [[ -e "$workspace/$change_file" ]] || git -C "$workspace" ls-files --error-unmatch -- "$change_file" >/dev/null 2>&1; then
            infra_stage="$stage"
            infra_reason="$change_file already exists in the workspace"
            echo "[$label] ABORT: $infra_reason" >&2
            break
        fi
        if ! commit_change_file "$workspace" "$task_dir/changes/$change_file" "$change_file"; then
            infra_stage="$stage"
            infra_reason="orchestrator commit of $change_file failed"
            echo "[$label] ABORT: $infra_reason" >&2
            break
        fi
    fi
    printf '%s\n' "${stage_prompt[stage]}" > "$log_dir/prompt$suffix.txt"
    if ! base_sha="$(git -C "$workspace" rev-parse HEAD 2>/dev/null)"; then
        infra_stage="$stage"
        infra_reason="git repository unusable before the stage (rev-parse HEAD failed)"
        echo "[$label] ABORT: $infra_reason" >&2
        break
    fi
    lines_before="$(testlog_lines)"

    echo "[$label] stage $stage: starting agent ($MODEL, effort $EFFORT, budget \$$MAX_BUDGET_USD, timeout ${TIMEOUT_SECONDS}s)"
    started_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    start_epoch="$(date +%s)"
    agent_exit=0
    run_agent "$workspace" "${stage_prompt[stage]}" "$log_dir/transcript$suffix.jsonl" "$log_dir/stderr$suffix.log" || agent_exit=$?
    end_epoch="$(date +%s)"
    finished_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "[$label] stage $stage: agent finished with exit code $agent_exit after $((end_epoch - start_epoch))s"

    if [[ "$num_stages" -gt 1 ]]; then
        # Git or snapshot trouble after the stage (e.g. damaged .git): recorded as infrastructure failure.
        post_stage_problem=""
        end_sha="$(git -C "$workspace" rev-parse HEAD 2>/dev/null)" || { end_sha="unknown"; post_stage_problem="git repository unusable after the stage (rev-parse HEAD failed)"; }
        git -C "$workspace" status --porcelain > "$log_dir/git_status_stage$stage.txt" 2>/dev/null || : > "$log_dir/git_status_stage$stage.txt"
        snapshot="$log_dir/snapshots/stage$stage"
        mkdir -p "$snapshot"
        if ! { (cd "$workspace" && tar --exclude=./.git --exclude=./.testlog --exclude=__pycache__ --exclude=.pytest_cache -cf - .) \
            | tar -xf - -C "$snapshot"; }; then
            post_stage_problem="${post_stage_problem:-snapshot of the working tree failed}"
        fi
        change_path="-"
        [[ "$change_file" == "-" ]] || change_path="$(native_path "$task_dir/changes/$change_file")"
        printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
            "$stage" "$change_file" "$change_path" "$(native_path "${stage_hidden[stage]}")" "$base_sha" "$end_sha" \
            "$lines_before" "$(testlog_lines)" "$started_at" "$finished_at" "$((end_epoch - start_epoch))" "$agent_exit" \
            >> "$stages_file"
        if [[ -n "$post_stage_problem" ]]; then
            infra_stage="$stage"
            infra_reason="$post_stage_problem"
            echo "[$label] ABORT: $infra_reason" >&2
            break
        fi
        # Infrastructure failure: no result event or 0 turns (a timeout is an agent failure).
        if [[ "$agent_exit" -ne 124 ]]; then
            turns="$("$PYTHON" "$scripts_dir/write_run_meta.py" transcript-status "$log_dir/transcript$suffix.jsonl" | tr -d '\r')"
            if [[ "$turns" == "none" || "$turns" == "0" ]]; then
                infra_stage="$stage"
                infra_reason="no result event or 0 turns (agent exit code $agent_exit)"
                echo "[$label] ABORT: infrastructure failure in stage $stage: $infra_reason" >&2
                break
            fi
        fi
    fi
done

# Collect artefacts.
mkdir -p "$out_dir"
cp -r "$log_dir/." "$out_dir/"
if [[ -d "$workspace/.testlog" ]]; then
    cp -r "$workspace/.testlog" "$out_dir/testlog"
else
    mkdir -p "$out_dir/testlog"
fi
git -C "$workspace" log --stat > "$out_dir/git_log_stat.txt" 2>/dev/null || : > "$out_dir/git_log_stat.txt"
git -C "$workspace" status --porcelain > "$out_dir/git_status_final.txt" 2>/dev/null || : > "$out_dir/git_status_final.txt"
cp -r "$workspace" "$out_dir/workspace"

claude_version="$("$CLAUDE_BIN" --version 2>/dev/null || echo unknown)"
if [[ "$num_stages" -gt 1 ]]; then
    export RUN_STAGES_FILE="$stages_file" RUN_NUM_STAGES="$num_stages" \
        RUN_INFRA_FAILED_STAGE="$infra_stage" RUN_INFRA_FAILURE_REASON="$infra_reason"
fi
RUN_TASK_ID="$task_id" RUN_PHASE="$phase" RUN_CONDITION="$condition" RUN_ID="$run_id" \
RUN_WORKSPACE="$workspace" RUN_MODEL="$MODEL" RUN_CONFIG_VERSION="$CONFIG_VERSION" RUN_EFFORT="$EFFORT" \
RUN_MAX_BUDGET="$MAX_BUDGET_USD" RUN_TIMEOUT="$TIMEOUT_SECONDS" RUN_CLAUDE_VERSION="$claude_version" \
RUN_STARTED="${started_at:-}" RUN_FINISHED="${finished_at:-}" RUN_WALL="$((${end_epoch:-0} - ${start_epoch:-0}))" \
RUN_AGENT_EXIT="$agent_exit" RUN_SLOT="${TDD_PILOT_SCHEDULE_SLOT:-}" \
RUN_SPEC_FILE="$task_dir/SPEC.md" RUN_HIDDEN_FILE="${stage_hidden[1]}" \
"$PYTHON" "$scripts_dir/write_run_meta.py" meta "$out_dir"
rm -rf "$staging"
rmdir "$DATA_ROOT/.staging/$phase/$task_id" "$DATA_ROOT/.staging/$phase" "$DATA_ROOT/.staging" 2>/dev/null || true
echo "[$label] artefacts copied to $out_dir"
if [[ -n "$infra_stage" ]]; then
    echo "[$label] infrastructure failure in stage $infra_stage; run_meta.json has infra_failure=true" >&2
    exit 1
fi
