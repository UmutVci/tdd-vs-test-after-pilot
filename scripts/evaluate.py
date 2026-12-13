"""Measures functional correctness of each run with the hidden test suite.

For every data/<phase>/<task_id>/<condition>_<n>/ directory:
- the final src/ directory of the workspace is copied into a clean directory and
  hidden_tests/<task_id>/test_hidden.py (the stage's hidden file) is run against it; the path of the task's
  module_file (tasks/<task_id>/task.json) is passed in TASK_MODULE_PATH;
- the agent's own tests are run on a clean copy of the final workspace, with
  line and branch coverage of src/.
Results go to <run>/evaluation.json (hidden tests per rule and per category).

Multi-stage runs (run_meta.json has "stages"): the snapshot snapshots/stage<k>/ is evaluated against the
hidden file of stage k (and the agent's tests on that snapshot); "hidden" and "agent_tests" on the top
level are those of the last recorded stage, "stages" lists all of them. For infrastructure-failed or
incomplete runs (common.run_incomplete) the top-level "hidden" and "agent_tests" only carry
{"incomplete": true}: no final-stage result exists.

Usage: python scripts/evaluate.py [--phase calibration|main] [--task <task_id>] [run_name ...]
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import common

PYTEST_TIMEOUT_SECONDS = 10


def run_pytest(args, cwd, env=None):
    junit = Path(cwd) / "junit.xml"
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", *args, "-q", "-p", "no:cacheprovider",
             f"--junitxml={junit}", f"--timeout={PYTEST_TIMEOUT_SECONDS}"],
            cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=900,
        )
        exit_code, output = proc.returncode, proc.stdout + proc.stderr
    except subprocess.TimeoutExpired:
        exit_code, output = -1, "timeout"
    outcomes = {}
    if junit.exists():
        for case in ET.parse(junit).getroot().iter("testcase"):
            if case.find("failure") is not None or case.find("error") is not None:
                outcome = "failed"
            elif case.find("skipped") is not None:
                outcome = "skipped"
            else:
                outcome = "passed"
            outcomes[case.get("name", "")] = outcome
    return exit_code, outcomes, output


def evaluate_hidden(workspace, task, stage=1):
    hidden_tests = common.hidden_test_file(task["task_id"], stage, task)
    names = hidden_test_names(hidden_tests)
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        sys.exit(f"ERROR: duplicate hidden test names in {hidden_tests}: {', '.join(duplicates)}")
    module_rel = Path(task["module_file"]).relative_to("src")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src_dir = Path(tmp) / "src"
        if (workspace / "src").is_dir():
            shutil.copytree(workspace / "src", src_dir, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            src_dir.mkdir()
        shutil.copy(hidden_tests, Path(tmp) / "test_hidden.py")
        env = dict(os.environ, TASK_MODULE_PATH=str(src_dir / module_rel))
        exit_code, outcomes, output = run_pytest(["test_hidden.py"], tmp, env)

    unmatched = sorted(n for n in names if n not in outcomes)
    if unmatched:
        print(f"WARNING: {len(unmatched)} hidden test name(s) without junit outcome (counted as failed): "
              + ", ".join(unmatched[:5]) + (" ..." if len(unmatched) > 5 else ""), file=sys.stderr)
    total = len(names)
    passed = sum(outcomes.get(n) == "passed" for n in names)
    per_rule, per_category = {}, {}
    for name in names:
        category, rules = common.parse_test_name(name)
        ok = outcomes.get(name) == "passed"
        buckets = [per_category.setdefault(category or "unknown", {"passed": 0, "total": 0})]
        buckets += [per_rule.setdefault(rule, {"passed": 0, "total": 0}) for rule in rules]
        for bucket in buckets:
            bucket["total"] += 1
            bucket["passed"] += ok
    return {
        "passed": passed,
        "total": total,
        "pass_rate": passed / total if total else 0.0,
        "exit_code": exit_code,
        "per_rule": dict(sorted(per_rule.items(), key=lambda kv: common.rule_sort_key(kv[0]))),
        "per_category": dict(sorted(per_category.items())),
        "hidden_unmatched": unmatched,
        "failed_tests": sorted(n for n in names if outcomes.get(n) != "passed"),
        "output_tail": output[-2000:] if passed < total else "",
    }


def hidden_test_names(path):
    return re.findall(r"^\s*def (test_\w+)\(", path.read_text(encoding="utf-8"), re.MULTILINE)


def evaluate_agent_tests(workspace):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        copy = Path(tmp) / "ws"
        shutil.copytree(workspace, copy, ignore=shutil.ignore_patterns(
            ".git", ".testlog", "__pycache__", ".pytest_cache", ".coverage"))
        exit_code, outcomes, output = run_pytest(
            ["tests", "--cov=src", "--cov-branch", "--cov-report=json:coverage.json"], copy)
        coverage = None
        cov_file = copy / "coverage.json"
        if cov_file.exists():
            totals = json.loads(cov_file.read_text(encoding="utf-8"))["totals"]
            statements = totals.get("num_statements", 0)
            branches = totals.get("num_branches", 0)
            coverage = {
                "line_coverage": totals.get("covered_lines", 0) / statements if statements else None,
                "branch_coverage": totals.get("covered_branches", 0) / branches if branches else None,
                "combined_percent": totals.get("percent_covered"),
            }
    return {
        "num_tests": len(outcomes),
        "passed": sum(o == "passed" for o in outcomes.values()),
        "all_pass": exit_code == 0,
        "exit_code": exit_code,
        "coverage": coverage,
        "output_tail": output[-2000:] if exit_code != 0 else "",
    }


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--phase")
    parser.add_argument("--task")
    parser.add_argument("names", nargs="*")
    args = parser.parse_args(argv)
    for run_dir in common.select_runs(common.require_phase(args.phase), args.task, args.names):
        if not (run_dir / "run_meta.json").exists():
            print(f"WARNING: {run_dir} has no run_meta.json, skipped", file=sys.stderr)
            continue
        meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
        task = common.load_task(meta["task_id"])
        workspace = run_dir / "workspace"
        if meta.get("stages"):
            stages = []
            for stage in meta["stages"]:
                snapshot = run_dir / "snapshots" / f"stage{stage['stage']}"
                stages.append({"stage": stage["stage"],
                               "hidden": evaluate_hidden(snapshot, task, stage["stage"]),
                               "agent_tests": evaluate_agent_tests(snapshot)})
            incomplete = common.run_incomplete(meta)
            report = {"run": run_dir.name, "task_id": task["task_id"],
                      "hidden": {"incomplete": True} if incomplete else stages[-1]["hidden"],
                      "agent_tests": {"incomplete": True} if incomplete else stages[-1]["agent_tests"],
                      "stages": stages}
        else:
            report = {
                "run": run_dir.name,
                "task_id": task["task_id"],
                "hidden": evaluate_hidden(workspace, task),
                "agent_tests": evaluate_agent_tests(workspace),
            }
        (run_dir / "evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        hidden, own = report["hidden"], report["agent_tests"]
        if hidden.get("incomplete"):
            hidden = {"passed": "n/a", "total": "n/a"}
            own = {"passed": "n/a", "num_tests": "n/a"}
        per_stage = "".join(f" [s{st['stage']} {st['hidden']['passed']}/{st['hidden']['total']}]"
                            for st in report.get("stages", []))
        print(f"{task['task_id']}/{run_dir.name}: hidden {hidden['passed']}/{hidden['total']}, "
              f"agent tests {own['passed']}/{own['num_tests']} pass{per_stage}")


if __name__ == "__main__":
    main(sys.argv[1:])
