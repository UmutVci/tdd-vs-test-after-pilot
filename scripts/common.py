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
DEFAULT_HIDDEN_TESTS = "test_hidden.py"
CHANGE_FILE_NAME = re.compile(r"^CHANGE_[0-9]+\.md$")
ORCHESTRATOR_EMAIL = "orchestrator@tdd-pilot.invalid"
PLACEHOLDER = re.compile(r"\{[^{}\n]*\}")

LEGACY_TEST_NAME = re.compile(r"^test_(r\d+)_")
CATEGORY_TEST_NAME = re.compile(r"^test_(single|combo|error)_((?:r\d+_)+)")


def require_phase(value=None):
    phase = value or os.environ.get("TDD_PILOT_PHASE", "")
    if phase not in PHASES:
        sys.exit(f"phase must be one of {', '.join(PHASES)} (--phase or TDD_PILOT_PHASE), got {phase!r}")
    return phase


def load_task(task_id):
    """Task definition from tasks/<task_id>/task.json; adds the normalised list task["stages"].

    stages (optional): [{"change_file": null | "CHANGE_<n>.md", "hidden_tests": "<file>"}, ...]. Without it the
    task has one stage with hidden_tests/<task_id>/test_hidden.py and no change file. Change files live in
    tasks/<task_id>/changes/. With base_task, SPEC.md, the template and the stage-1 hidden file must be
    byte-identical to those of the base task. Existence of the hidden files is NOT checked here
    (see check_hidden_files).
    """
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
    task["stages"] = _validate_stages(path, task_id, task.get("stages"))
    if "base_task" in task:
        _validate_base_task(path, task_id, task)
    return task


def _validate_stages(path, task_id, stages):
    if stages is None:
        return [{"index": 1, "change_file": None, "hidden_tests": DEFAULT_HIDDEN_TESTS}]
    if not isinstance(stages, list) or not stages:
        raise ValueError(f"{path}: stages must be a non-empty list")
    result, seen_hidden = [], set()
    for index, stage in enumerate(stages, start=1):
        if not isinstance(stage, dict) or set(stage) != {"change_file", "hidden_tests"}:
            raise ValueError(f"{path}: stage {index} must be an object with exactly change_file and hidden_tests")
        change, hidden = stage["change_file"], stage["hidden_tests"]
        if not isinstance(hidden, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.py", hidden):
            raise ValueError(f"{path}: stage {index}: invalid hidden_tests {hidden!r}")
        if hidden in seen_hidden:
            raise ValueError(f"{path}: stage {index}: hidden_tests {hidden!r} is used by more than one stage")
        seen_hidden.add(hidden)
        if index == 1:
            if change is not None:
                raise ValueError(f"{path}: stage 1 must have change_file null")
        else:
            if not isinstance(change, str) or not CHANGE_FILE_NAME.match(change):
                raise ValueError(f"{path}: stage {index}: change_file must be a name like CHANGE_<n>.md, got {change!r}")
            if change in [s["change_file"] for s in result]:
                raise ValueError(f"{path}: stage {index}: change_file {change!r} is used by more than one stage")
            if not (TASKS_DIR / task_id / "changes" / change).is_file():
                raise ValueError(f"{path}: stage {index}: missing tasks/{task_id}/changes/{change}")
        result.append({"index": index, "change_file": change, "hidden_tests": hidden})
    return result


def _tree(root):
    return {p.relative_to(root).as_posix(): p for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def _validate_base_task(path, task_id, task):
    base_id = task["base_task"]
    if not isinstance(base_id, str) or base_id == task_id:
        raise ValueError(f"{path}: invalid base_task {base_id!r}")
    base_dir, own_dir = TASKS_DIR / base_id, TASKS_DIR / task_id
    base = load_task(base_id)
    if "base_task" in base:
        raise ValueError(f"{path}: base_task {base_id!r} must not have a base_task itself")
    for name in ("SPEC.md",):
        if (base_dir / name).read_bytes() != (own_dir / name).read_bytes():
            raise ValueError(f"{path}: {name} differs from base task {base_id!r}")
    base_tree, own_tree = _tree(base_dir / "template"), _tree(own_dir / "template")
    if set(base_tree) != set(own_tree):
        diff = sorted(set(base_tree) ^ set(own_tree))
        raise ValueError(f"{path}: template file list differs from base task {base_id!r}: {', '.join(diff)}")
    different = sorted(n for n in base_tree if base_tree[n].read_bytes() != own_tree[n].read_bytes())
    if different:
        raise ValueError(f"{path}: template differs from base task {base_id!r}: {', '.join(different)}")
    own_first, base_first = hidden_test_file(task_id, 1, task), hidden_test_file(base_id, 1, base)
    if not own_first.is_file() or not base_first.is_file() or own_first.read_bytes() != base_first.read_bytes():
        raise ValueError(f"{path}: stage-1 hidden tests ({own_first}) must exist and be identical to {base_first}")


def hidden_test_file(task_id, stage=1, task=None):
    """Path of the hidden test file of a stage (1-based) of the task."""
    task = task or load_task(task_id)
    return HIDDEN_DIR / task_id / task["stages"][stage - 1]["hidden_tests"]


def check_hidden_files(task_id):
    """Raises ValueError unless the hidden test file of every stage exists (called by run_one.sh)."""
    task = load_task(task_id)
    missing = [str(hidden_test_file(task_id, s["index"], task)) for s in task["stages"]
               if not hidden_test_file(task_id, s["index"], task).is_file()]
    if missing:
        raise ValueError("missing hidden test file(s): " + ", ".join(missing))


def run_incomplete(meta):
    """True for a multi-stage run with an infrastructure failure or fewer recorded stages than planned."""
    if not meta.get("stages"):
        return False
    return bool(meta.get("infra_failure")) or len(meta["stages"]) < int(meta.get("num_stages_planned") or 0)


def change_file_path(task_id, change_file):
    return TASKS_DIR / task_id / "changes" / change_file


def render_prompt(task_id, condition, stage=1):
    """Stage 1: common_header + blank line + condition prompt. Stage k>1: change_header + blank line +
    <condition>_change prompt. Placeholders are filled from task.json (and the stage's change file)."""
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition {condition!r}")
    task = load_task(task_id)
    if not 1 <= stage <= len(task["stages"]):
        raise ValueError(f"task {task_id!r} has no stage {stage}")
    prompts = PROJECT_DIR / "prompts"
    if stage == 1:
        header, body = "common_header.md", f"{condition}.md"
        values = {key: task[key] for key in ("target", "module_file", "test_file")}
    else:
        header, body = "change_header.md", f"{condition}_change.md"
        values = {key: task[key] for key in ("target", "module_file", "test_file")}
        values["change_file"] = task["stages"][stage - 1]["change_file"]
    text = (prompts / header).read_text(encoding="utf-8").rstrip("\n") + "\n\n" \
        + (prompts / body).read_text(encoding="utf-8").rstrip("\n")
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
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
