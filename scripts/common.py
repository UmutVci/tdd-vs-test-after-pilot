"""Shared helpers of the analysis scripts: task definitions, phases, run discovery, test names.

Environment overrides (useful for synthetic fixtures outside the repository):
TDD_PILOT_TASKS_DIR, TDD_PILOT_HIDDEN_DIR, TDD_PILOT_DATA_DIR, TDD_PILOT_RESULTS_DIR, TDD_PILOT_PHASE.
"""
import json
import os
import re
import sys
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
TASKS_DIR = Path(os.environ.get("TDD_PILOT_TASKS_DIR", PROJECT_DIR / "tasks"))
HIDDEN_DIR = Path(os.environ.get("TDD_PILOT_HIDDEN_DIR", PROJECT_DIR / "hidden_tests"))
DATA_DIR = Path(os.environ.get("TDD_PILOT_DATA_DIR", PROJECT_DIR / "data"))
RESULTS_DIR = Path(os.environ.get("TDD_PILOT_RESULTS_DIR", PROJECT_DIR / "results"))

PHASES = ("calibration", "main")
CONDITIONS = ("tdd", "test_after")
CATEGORIES = ("single", "combo", "error")
TASK_FIELDS = ("task_id", "target", "module_file", "test_file", "rule_ids")
PLACEHOLDER = re.compile(r"\{[^{}\n]*\}")

LEGACY_TEST_NAME = re.compile(r"^test_(r\d+)_")
CATEGORY_TEST_NAME = re.compile(r"^test_(single|combo|error)_((?:r\d+_)+)")


def require_phase(value=None):
    phase = value or os.environ.get("TDD_PILOT_PHASE", "")
    if phase not in PHASES:
        sys.exit(f"phase must be one of {', '.join(PHASES)} (--phase or TDD_PILOT_PHASE), got {phase!r}")
    return phase


def load_task(task_id):
    path = TASKS_DIR / task_id / "task.json"
    task = json.loads(path.read_text(encoding="utf-8"))
    missing = [f for f in TASK_FIELDS if f not in task]
    if missing:
        raise ValueError(f"{path}: missing field(s) {', '.join(missing)}")
    if task["task_id"] != task_id:
        raise ValueError(f"{path}: task_id {task['task_id']!r} does not match the folder name")
    if not task["module_file"].startswith("src/") or not task["test_file"].startswith("tests/"):
        raise ValueError(f"{path}: module_file must be under src/ and test_file under tests/")
    if not isinstance(task["rule_ids"], list) or not task["rule_ids"]:
        raise ValueError(f"{path}: rule_ids must be a non-empty list")
    return task


def hidden_test_file(task_id):
    return HIDDEN_DIR / task_id / "test_hidden.py"


def render_prompt(task_id, condition):
    """Prompt = common_header + blank line + condition prompt, placeholders filled from task.json."""
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition {condition!r}")
    task = load_task(task_id)
    prompts = PROJECT_DIR / "prompts"
    text = (prompts / "common_header.md").read_text(encoding="utf-8").rstrip("\n") + "\n\n" \
        + (prompts / f"{condition}.md").read_text(encoding="utf-8").rstrip("\n")
    for key in ("target", "module_file", "test_file"):
        text = text.replace("{" + key + "}", task[key])
    left = PLACEHOLDER.findall(text)
    if left:
        raise ValueError(f"unrendered placeholder(s) in prompt: {', '.join(sorted(set(left)))}")
    return text + "\n"


def parse_test_name(name):
    """Returns (category, [rule ids]) of a hidden test name, or (None, []) if it has no known pattern."""
    match = CATEGORY_TEST_NAME.match(name)
    if match:
        return match.group(1), [r.upper() for r in match.group(2).strip("_").split("_")]
    match = LEGACY_TEST_NAME.match(name)
    if match:
        return "single", [match.group(1).upper()]
    return None, []


def rule_sort_key(rule):
    return int(rule[1:]) if rule[1:].isdigit() else 0


def discover_runs(phase, task_id=None):
    """Run directories data/<phase>/<task_id>/<run>/ that contain a workspace, sorted."""
    base = DATA_DIR / phase
    if not base.is_dir():
        return []
    task_dirs = [base / task_id] if task_id else sorted(p for p in base.iterdir() if p.is_dir())
    return [run for task_dir in task_dirs if task_dir.is_dir()
            for run in sorted(p for p in task_dir.iterdir() if (p / "workspace").is_dir())]


def select_runs(phase, task_id, names):
    """Discovered runs, optionally filtered by task id and run folder names."""
    runs = discover_runs(phase, task_id)
    if names:
        runs = [r for r in runs if r.name in names]
    return runs
