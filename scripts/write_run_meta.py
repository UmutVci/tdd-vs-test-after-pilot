"""Helpers of run_one.sh: writes run_meta.json and classifies a stage transcript.

Usage:
  python scripts/write_run_meta.py meta <out_dir>             (parameters come from RUN_* environment variables)
  python scripts/write_run_meta.py transcript-status <file>   prints "none" if the transcript has no result
                                                              event, else the num_turns of the result event

Single-stage runs (no RUN_STAGES_FILE) get exactly the run_meta.json of the single-task setup. For
multi-stage runs RUN_STAGES_FILE is a TSV with one line per executed stage:
index, change_file (or -), change_path (or -), hidden_path, base_sha, end_sha, testlog_lines_before,
testlog_lines_after, started_at, finished_at, wall_seconds, agent_exit_code.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

RESULT_KEYS = ("subtype", "is_error", "duration_ms", "duration_api_ms", "num_turns",
               "total_cost_usd", "terminal_reason", "stop_reason", "usage", "permission_denials")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def last_result(transcript):
    result = None
    if Path(transcript).exists():
        for line in Path(transcript).read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict) and event.get("type") == "result":
                result = event
    return result


def summarize_result(result):
    return {k: result.get(k) for k in RESULT_KEYS} if result is not None else None


def stage_records(out, stages_file):
    records = []
    for line in Path(stages_file).read_text(encoding="utf-8").splitlines():
        (index, change, change_path, hidden_path, base_sha, end_sha, tl_before, tl_after,
         started, finished, wall, exit_code) = line.split("\t")
        index, exit_code = int(index), int(exit_code)
        result = summarize_result(last_result(out / f"transcript_stage{index}.jsonl"))
        records.append({
            "stage": index,
            "change_file": None if change == "-" else change,
            "change_sha256": None if change_path == "-" else sha256(change_path),
            "prompt_sha256": sha256(out / f"prompt_stage{index}.txt"),
            "hidden_tests": Path(hidden_path).name,
            "hidden_tests_sha256": sha256(hidden_path),
            "base_sha": base_sha,
            "end_sha": end_sha,
            "testlog_lines_before": int(tl_before),
            "testlog_lines_after": int(tl_after),
            "started_at": started,
            "finished_at": finished,
            "wall_seconds": int(wall),
            "agent_exit_code": exit_code,
            "timed_out": exit_code == 124,
            "result": result,
        })
    return records


def write_meta(out):
    env = os.environ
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
    }
    stages_file = env.get("RUN_STAGES_FILE")
    if not stages_file:
        result = last_result(out / "transcript.jsonl")
        agent_exit = int(env["RUN_AGENT_EXIT"])
        meta.update({
            "started_at": env["RUN_STARTED"],
            "finished_at": env["RUN_FINISHED"],
            "wall_seconds": int(env["RUN_WALL"]),
            "agent_exit_code": agent_exit,
            "timed_out": agent_exit == 124,
            "prompt_sha256": sha256(out / "prompt.txt"),
            "spec_sha256": sha256(env["RUN_SPEC_FILE"]),
            "hidden_tests_sha256": sha256(env["RUN_HIDDEN_FILE"]),
            "result": summarize_result(result),
        })
    else:
        stages = stage_records(out, stages_file)
        results = [s["result"] for s in stages if s["result"]]

        def total(key):
            values = [r[key] for r in results if r.get(key) is not None]
            return sum(values) if values else None

        meta.update({
            "started_at": stages[0]["started_at"] if stages else env["RUN_STARTED"],
            "finished_at": stages[-1]["finished_at"] if stages else env["RUN_FINISHED"],
            "wall_seconds": sum(s["wall_seconds"] for s in stages),
            "timed_out": any(s["timed_out"] for s in stages),
            "spec_sha256": sha256(env["RUN_SPEC_FILE"]),
            "num_stages_planned": int(env["RUN_NUM_STAGES"]),
            "infra_failure": bool(env.get("RUN_INFRA_FAILED_STAGE")),
            "infra_failed_stage": int(env["RUN_INFRA_FAILED_STAGE"]) if env.get("RUN_INFRA_FAILED_STAGE") else None,
            "infra_failure_reason": env.get("RUN_INFRA_FAILURE_REASON") or None,
            "totals": {k: total(k) for k in ("total_cost_usd", "num_turns", "duration_ms", "duration_api_ms")},
            "stages": stages,
        })
    (out / "run_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def main(argv):
    if len(argv) == 2 and argv[0] == "meta":
        write_meta(Path(argv[1]))
    elif len(argv) == 2 and argv[0] == "transcript-status":
        result = last_result(argv[1])
        print("none" if result is None else int(result.get("num_turns") or 0))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
