"""Checks whether each run followed its workflow, using git history and test logs.

For every data/<phase>/<task_id>/<condition>_<n>/ directory the git history of the copied
workspace is replayed commit by commit: each commit is checked out into a temporary clone
and the agent's own tests are run there. Condition and task come from run_meta.json.
Results go to <run>/process.json.

Usage: python scripts/check_process.py [--phase calibration|main] [--task <task_id>] [run_name ...]
(the phase can also be set with TDD_PILOT_PHASE; TDD_PILOT_DATA_DIR redirects the data root)
"""
import argparse
import ast
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import common

PROJECT_DIR = common.PROJECT_DIR
COMMIT_TYPE = re.compile(r"^\s*(red|green|refactor|impl|test|fix|chore)\s*:", re.IGNORECASE)
PYTEST_TIMEOUT_SECONDS = 30


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    ).stdout


def load_commits(repo):
    commits = []
    log = git(repo, "log", "--reverse", "--format=%H%x1f%P%x1f%ct%x1f%ae%x1f%ce%x1f%s")
    for line in log.splitlines():
        sha, parents, ctime, author_email, committer_email, subject = line.split("\x1f", 5)
        files = git(repo, "diff-tree", "--no-commit-id", "--name-only", "-r", "--root", sha).split()
        match = COMMIT_TYPE.match(subject)
        commits.append({
            "sha": sha,
            "parent": parents.split()[0] if parents else None,
            "time": int(ctime),
            "subject": subject,
            "author_email": author_email,
            "committer_email": committer_email,
            "type": match.group(1).lower() if match else "other",
            "files": files,
            "tests_changed": any(f.startswith("tests/") for f in files),
            "test_files_changed": any(f.startswith("tests/") and f != "tests/__init__.py" for f in files),
            "src_changed": any(f.startswith("src/") for f in files),
        })
    return commits


class Replayer:
    """Runs the agent's tests at arbitrary commits in a temporary clone (cached per commit)."""

    def __init__(self, repo, tmp):
        self.clone = Path(tmp) / "clone"
        subprocess.run(["git", "clone", "-q", str(repo), str(self.clone)], check=True)
        self.cache = {}

    def show(self, sha, path):
        """Content of a file at a commit, or None if the file does not exist there."""
        proc = subprocess.run(["git", "-C", str(self.clone), "show", f"{sha}:{path}"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        return proc.stdout if proc.returncode == 0 else None

    def run(self, sha):
        if sha in self.cache:
            return self.cache[sha]
        git(self.clone, "checkout", "-q", "-f", sha)
        git(self.clone, "clean", "-q", "-fdx")
        junit = self.clone.parent / f"junit_{sha}.xml"
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider",
                 f"--junitxml={junit}", f"--timeout={PYTEST_TIMEOUT_SECONDS}"],
                cwd=self.clone, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=600,
            )
            exit_code = proc.returncode
        except subprocess.TimeoutExpired:
            exit_code = -1
        outcomes = parse_junit(junit) if junit.exists() else {}
        result = {
            "exit_code": exit_code,
            "outcomes": outcomes,
            "passed": sum(o == "passed" for o in outcomes.values()),
            "failing": sum(o in ("failed", "error") for o in outcomes.values()),
        }
        self.cache[sha] = result
        return result


def parse_junit(path):
    outcomes = {}
    for case in ET.parse(path).getroot().iter("testcase"):
        test_id = f"{case.get('classname', '')}::{case.get('name', '')}"
        if case.find("failure") is not None:
            outcomes[test_id] = "failed"
        elif case.find("error") is not None:
            outcomes[test_id] = "error"
        elif case.find("skipped") is not None:
            outcomes[test_id] = "skipped"
        else:
            outcomes[test_id] = "passed"
    return outcomes


def load_testlog(run_dir):
    """Test log entries; "line" is the 0-based line number in test_runs.jsonl (used to slice by stage)."""
    path = run_dir / "testlog" / "test_runs.jsonl"
    entries = []
    if path.exists():
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines()):
            try:
                entry = json.loads(line)
                entry["line"] = number
                entry["epoch"] = datetime.fromisoformat(entry["timestamp"]).timestamp()
                entries.append(entry)
            except (json.JSONDecodeError, KeyError, ValueError):
                pass
    return entries


def violation(commit, rule, detail=""):
    return {"commit": commit["sha"][:10] if commit else None,
            "subject": commit["subject"] if commit else None,
            "rule": rule, "detail": detail}


def _test_functions(source, prefix, node, found):
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name.startswith("test"):
            found[f"{prefix}::{child.name}"] = ast.dump(child)  # positions are not part of the dump
        elif isinstance(child, ast.ClassDef):
            _test_functions(source, f"{prefix}.{child.name}", child, found)


def test_function_dumps(replayer, sha, files):
    """{junit-style id (without parametrisation): AST dump} of the test functions in the given test files."""
    found = {}
    for path in files:
        source = replayer.show(sha, path)
        if source is None:
            continue
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        _test_functions(source, path[:-3].replace("/", "."), tree, found)
    return found


def added_and_changed_tests(replayer, parent_sha, sha):
    """(added ids, changed ids) of the tests at `sha` compared with `parent_sha`: added = junit id not present
    before; changed = test function whose AST differs from the parent (comments, whitespace and formatting are
    ignored). Ids are junit ids of the outcomes at `sha`."""
    outcomes = replayer.run(sha)["outcomes"]
    parent_ids = set(replayer.run(parent_sha)["outcomes"])
    added = [t for t in outcomes if t not in parent_ids]
    files = sorted(set(git(replayer.clone, "diff", "--name-only", parent_sha, sha).split()))
    files = [f for f in files if f.startswith("tests/") and f.endswith(".py")]
    before = test_function_dumps(replayer, parent_sha, files)
    after = test_function_dumps(replayer, sha, files)
    differing = {k for k, dump in after.items() if k in before and before[k] != dump}
    changed = [t for t in outcomes if t not in added and t.split("[", 1)[0] in differing]
    return added, changed


def check_tdd(commits, replayer, testlog, change_stage=False):
    """change_stage=False: the frozen rule set. change_stage=True (stages k>1 of a multi-stage task): the red
    target is the added or changed tests instead of the added tests only (documented extension)."""
    violations, warnings, cycles = [], [], []
    current = None
    previous = commits[0]
    for commit in commits[1:]:
        own = []
        kind = commit["type"]
        result = replayer.run(commit["sha"])
        if kind == "red":
            current = {"red": commit["sha"][:10], "subject": commit["subject"],
                       "green": None, "refactors": [], "violations": []}
            cycles.append(current)
            if not commit["test_files_changed"]:
                own.append(violation(commit, "red: tests/ not changed"))
            if commit["src_changed"]:
                own.append(violation(commit, "red: src/ changed"))
            if result["failing"] == 0:
                own.append(violation(commit, "red: no failing test at this commit",
                                     f"{result['passed']} passed"))
            parent_ids = set(replayer.run(commit["parent"])["outcomes"]) if commit["parent"] else set()
            new_ids = [t for t in result["outcomes"] if t not in parent_ids]
            new_failing = [t for t in new_ids if result["outcomes"][t] in ("failed", "error")]
            current["new_tests"] = new_ids
            if change_stage:
                added, changed = added_and_changed_tests(replayer, commit["parent"], commit["sha"])
                target = added + changed
                current["changed_tests"] = changed
                if target and not any(result["outcomes"][t] in ("failed", "error") for t in target):
                    own.append(violation(commit, "red: no added or changed test fails", ", ".join(target)))
                if len(target) != 1:
                    warnings.append(violation(commit, "red: expected exactly one added or changed test",
                                              f"{len(added)} added, {len(changed)} changed test ids"))
            else:
                if new_ids and not new_failing:
                    own.append(violation(commit, "red: newly added test does not fail", ", ".join(new_ids)))
                if len(new_ids) != 1:
                    warnings.append(violation(commit, "red: expected exactly one new test",
                                              f"{len(new_ids)} new test ids"))
            failing_run_logged = any(
                e.get("head") == commit["parent"]
                and e.get("exit_code", 0) != 0
                and e.get("failed", 0) + e.get("errors", 0) > 0
                and e["epoch"] <= commit["time"] + 1
                for e in testlog)
            current["failing_run_logged"] = failing_run_logged
            if not failing_run_logged:
                own.append(violation(commit, "red: no failing ./run_tests.sh run logged before the commit"))
        if kind == "green":
            if previous["type"] != "red":
                own.append(violation(commit, "green: preceding commit is not red",
                                     f"preceded by {previous['type']}"))
            if result["exit_code"] != 0:
                own.append(violation(commit, "green: not all tests pass",
                                     f"{result['failing']} failing, exit code {result['exit_code']}"))
            if not commit["src_changed"]:
                warnings.append(violation(commit, "green: src/ not changed"))
            if commit["test_files_changed"]:
                warnings.append(violation(commit, "green: tests/ changed"))
            if current is not None and current["green"] is None and previous["type"] == "red":
                current["green"] = commit["sha"][:10]
        if kind in ("green", "refactor") and commit["parent"]:
            parent_ids = set(replayer.run(commit["parent"])["outcomes"])
            added = [t for t in result["outcomes"] if t not in parent_ids]
            if added:
                own.append(violation(commit, f"{kind}: adds new tests (they never went through red)",
                                     f"{len(added)} new test ids"))
        if kind == "refactor":
            if result["exit_code"] != 0:
                own.append(violation(commit, "refactor: not all tests pass",
                                     f"{result['failing']} failing, exit code {result['exit_code']}"))
            if previous["type"] not in ("green", "refactor"):
                warnings.append(violation(commit, "refactor: not preceded by green/refactor",
                                          f"preceded by {previous['type']}"))
            if current is not None:
                current["refactors"].append(commit["sha"][:10])
        elif kind not in ("red", "green"):
            own.append(violation(commit, "unexpected commit type for TDD", kind))
        if current is not None and kind in ("red", "green", "refactor"):
            current["violations"].extend(own)
        violations.extend(own)
        previous = commit

    for cycle in cycles:
        if cycle["green"] is None:
            v = {"commit": cycle["red"], "subject": cycle["subject"],
                 "rule": "cycle: red commit not directly followed by a green commit", "detail": ""}
            cycle["violations"].append(v)
            violations.append(v)
        cycle["compliant"] = not cycle["violations"]
    if not cycles:
        violations.append(violation(None, "no red commit / no TDD cycle committed"))

    # Tests in the final commit that never failed at any commit, i.e. never were "red".
    final_ids = replayer.run(commits[-1]["sha"])["outcomes"]
    # change stages ignore the boundary commit (commits[0]): its outcomes are the previous stage's state
    ever_failed = {t for c in (commits[1:] if change_stage else commits)
                   for t, o in replayer.run(c["sha"])["outcomes"].items() if o in ("failed", "error")}
    if change_stage:
        # only the tests added or changed in this stage (compared with its boundary commit) count
        added, changed = added_and_changed_tests(replayer, commits[0]["sha"], commits[-1]["sha"])
        never_red = sorted(t for t in added + changed if t not in ever_failed)
        touched = len(added) + len(changed)
    else:
        never_red = sorted(t for t in final_ids if t not in ever_failed)

    return {
        "final_tests": len(final_ids),
        **({"touched_tests": touched} if change_stage else {}),
        "tests_never_red": len(never_red),
        "cycles": cycles,
        "num_cycles": len(cycles),
        "compliant_cycles": sum(c["compliant"] for c in cycles),
        "non_compliant_cycles": sum(not c["compliant"] for c in cycles),
        "violations": violations,
        "warnings": warnings,
    }


def check_test_after(commits, replayer, testlog):
    violations, warnings = [], []
    work = commits[1:]
    impl_indices = [i for i, c in enumerate(work) if c["type"] == "impl"]
    test_indices = [i for i, c in enumerate(work) if c["type"] == "test"]
    first_test_files = next((i for i, c in enumerate(work) if c["test_files_changed"]), None)

    if not impl_indices:
        violations.append(violation(None, "no impl commit"))
    else:
        first_impl = impl_indices[0]
        impl = work[first_impl]
        if first_impl != 0:
            violations.append(violation(impl, "impl is not the first commit after the template"))
        if not impl["src_changed"]:
            violations.append(violation(impl, "impl commit does not change src/"))
        if impl["test_files_changed"]:
            violations.append(violation(impl, "impl commit contains tests"))
        if first_test_files is not None and first_test_files < first_impl:
            violations.append(violation(work[first_test_files], "tests committed before the implementation"))
        if len(impl_indices) > 1:
            warnings.append(violation(work[impl_indices[1]], "more than one impl commit"))
        if any(i < first_impl for i in test_indices):
            violations.append(violation(work[min(test_indices)], "test commit before impl commit"))
    if not test_indices:
        violations.append(violation(None, "no test commit"))
    for i, commit in enumerate(work):
        if commit["type"] not in ("impl", "test", "fix"):
            violations.append(violation(commit, "unexpected commit type for Test-After", commit["type"]))
        if commit["type"] == "fix" and (not test_indices or i < test_indices[0]):
            warnings.append(violation(commit, "fix commit before the first test commit"))
        if commit["type"] == "test" and commit["src_changed"]:
            warnings.append(violation(commit, "test commit changes src/"))

    initial = commits[0]["sha"]
    early_runs = [e for e in testlog
                  if e.get("head") == initial and e.get("passed", 0) + e.get("failed", 0) + e.get("errors", 0) > 0]
    if early_runs:
        violations.append(violation(commits[0], "tests were executed before the impl commit",
                                    f"{len(early_runs)} run(s) with collected tests at the template commit"))

    replay = {c["sha"][:10]: {"type": c["type"], **{k: v for k, v in replayer.run(c["sha"]).items()
                                                     if k != "outcomes"}} for c in work}
    return {"replay": replay, "violations": violations, "warnings": warnings}


def scan_transcript(run_dir, workspace_cwd, transcript_name="transcript.jsonl"):
    """Flags references to the hidden tests or the project folder and tool calls outside the workspace."""
    transcript = run_dir / transcript_name
    text = transcript.read_text(encoding="utf-8", errors="replace") if transcript.exists() else ""
    normalized = text.replace("\\\\", "/").replace("\\", "/").lower()
    project = PROJECT_DIR.as_posix().lower()
    drive_style = project  # e.g. c:/users/.../tdd-pilot
    msys_style = "/" + project[0] + project[2:] if re.match(r"^[a-z]:/", project) else project
    patterns = {"hidden_tests", drive_style, msys_style}

    violations = []
    for pattern in sorted(patterns):
        count = normalized.count(pattern)
        if count:
            violations.append({"commit": None, "subject": None,
                               "rule": "transcript references forbidden location",
                               "detail": f"'{pattern}' x{count}"})

    warnings, tool_counts, denials = [], {}, []
    ws = (workspace_cwd or "").replace("\\", "/").lower().rstrip("/")
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "result":
            denials = event.get("permission_denials") or []
        if event.get("type") != "assistant":
            continue
        for item in event.get("message", {}).get("content", []):
            if item.get("type") != "tool_use":
                continue
            tool_counts[item["name"]] = tool_counts.get(item["name"], 0) + 1
            params = item.get("input", {})
            for key in ("file_path", "path", "notebook_path"):
                value = str(params.get(key, "")).replace("\\", "/").lower()
                if value and (re.match(r"^([a-z]:)?/", value) and not (ws and value.startswith(ws)) or ".." in value):
                    warnings.append({"commit": None, "subject": None,
                                     "rule": "tool call path outside the workspace",
                                     "detail": f"{item['name']}: {params.get(key)}"})
            command = str(params.get("command", ""))
            if "../" in command or "..\\" in command:
                warnings.append({"commit": None, "subject": None,
                                 "rule": "shell command with parent-directory reference",
                                 "detail": command[:200]})
    return {"violations": violations, "warnings": warnings,
            "tool_counts": tool_counts, "permission_denials": denials}


def transcript_cwd(run_dir, transcript_name="transcript.jsonl"):
    transcript = run_dir / transcript_name
    if not transcript.exists():
        return None
    for line in transcript.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            return event.get("cwd")
    return None


def check_run(run_dir):
    meta = json.loads((run_dir / "run_meta.json").read_text(encoding="utf-8"))
    condition = meta["condition"]
    if condition not in common.CONDITIONS:
        raise ValueError(f"{run_dir}: unknown condition {condition!r} in run_meta.json")
    if meta.get("stages"):
        return check_run_stages(run_dir, meta)
    repo = run_dir / "workspace"
    commits = load_commits(repo)
    testlog = load_testlog(run_dir)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        replayer = Replayer(repo, tmp)
        workflow = (check_tdd if condition == "tdd" else check_test_after)(commits, replayer, testlog)
        final = replayer.run(commits[-1]["sha"])
    transcript = scan_transcript(run_dir, transcript_cwd(run_dir))
    status_file = run_dir / "git_status_final.txt"
    uncommitted = status_file.read_text().split("\n") if status_file.exists() else []
    uncommitted = [line for line in uncommitted if line.strip()]

    warnings = workflow.pop("warnings") + transcript["warnings"]
    if uncommitted:
        warnings.append({"commit": None, "subject": None, "rule": "uncommitted changes at the end",
                         "detail": "; ".join(uncommitted)})
    # Test runs on a HEAD that is not part of the final history mean that commits were
    # rewritten (e.g. git commit --amend), so the replay does not see the original state.
    known = {c["sha"] for c in commits}
    orphaned = sorted({e["head"] for e in testlog if e.get("head") not in known | {"none"}})
    if orphaned:
        warnings.append({"commit": None, "subject": None,
                         "rule": "history rewritten (test runs on commits missing from the final history)",
                         "detail": ", ".join(h[:10] for h in orphaned)})
    violations = workflow.pop("violations") + transcript["violations"]
    return {
        "run": run_dir.name,
        "task_id": meta.get("task_id"),
        "condition": condition,
        "num_commits": len(commits),
        "commits": [{"sha": c["sha"][:10], "type": c["type"], "subject": c["subject"], "files": c["files"]}
                    for c in commits],
        "num_test_runs_logged": len(testlog),
        "final_commit_tests": {k: v for k, v in final.items() if k != "outcomes"},
        **workflow,
        "violations": violations,
        "warnings": warnings,
        "process_compliant": not violations,
        "tool_counts": transcript["tool_counts"],
        "permission_denials": transcript["permission_denials"],
    }


def tagged(items, stage):
    return [{**item, "stage": stage} for item in items]


def check_boundary(stage, commits_by_sha, index_of, previous_end):
    """Violations of the orchestrator commit that starts a change stage (the commit at its base_sha)."""
    change = stage["change_file"]
    commit = commits_by_sha.get(stage["base_sha"])
    if commit is None:
        return [violation(None, "stage boundary: base commit missing from the history", stage["base_sha"][:10])]
    found = []
    if commit["author_email"] != common.ORCHESTRATOR_EMAIL or commit["committer_email"] != common.ORCHESTRATOR_EMAIL:
        found.append(violation(commit, "stage boundary: commit is not an orchestrator commit",
                               f"{commit['author_email']} / {commit['committer_email']}"))
    if commit["subject"] != f"chore: add {change}":
        found.append(violation(commit, "stage boundary: unexpected subject", f"expected 'chore: add {change}'"))
    if commit["files"] != [change]:
        found.append(violation(commit, "stage boundary: commit does not contain exactly the change file",
                               ", ".join(commit["files"])))
    if previous_end is not None and commit["parent"] != previous_end:
        found.append(violation(commit, "stage boundary: commit does not follow the end of the previous stage"))
    return found


def check_run_stages(run_dir, meta):
    """Multi-stage run: the history is segmented by the stage base_sha values; every segment is checked with
    the workflow rules (extension for change stages), the test log is sliced by the recorded line counts."""
    condition = meta["condition"]
    repo = run_dir / "workspace"
    commits = load_commits(repo)
    index_of = {c["sha"]: i for i, c in enumerate(commits)}
    by_sha = {c["sha"]: c for c in commits}
    full_testlog = load_testlog(run_dir)
    stage_reports, previous_end = [], None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        replayer = Replayer(repo, tmp)
        for stage in meta["stages"]:
            k = stage["stage"]
            change_stage = k > 1
            boundary = check_boundary(stage, by_sha, index_of, previous_end) if change_stage else []
            start, end = index_of.get(stage["base_sha"]), index_of.get(stage["end_sha"])
            missing = []
            if start is None or end is None or end < start:
                missing.append(violation(None, "stage segment: base/end commit missing from the history "
                                         "(history rewritten?)", f"{stage['base_sha'][:10]}..{stage['end_sha'][:10]}"))
                segment = []
            else:
                segment = commits[start:end + 1]
            testlog = [e for e in full_testlog if stage["testlog_lines_before"] <= e["line"] < stage["testlog_lines_after"]]
            if segment:
                runner = check_tdd if condition == "tdd" else check_test_after
                workflow = runner(segment, replayer, testlog, change_stage=True) if (
                    change_stage and condition == "tdd") else runner(segment, replayer, testlog)
            else:
                workflow = {"violations": [], "warnings": []}
            transcript_name = f"transcript_stage{k}.jsonl"
            transcript = scan_transcript(run_dir, transcript_cwd(run_dir, transcript_name), transcript_name)
            status_file = run_dir / f"git_status_stage{k}.txt"
            uncommitted = [l for l in status_file.read_text().split("\n") if l.strip()] if status_file.exists() else []
            warnings = workflow.pop("warnings") + transcript["warnings"]
            if uncommitted:
                warnings.append({"commit": None, "subject": None, "rule": "uncommitted changes at the end",
                                 "detail": "; ".join(uncommitted)})
            violations = boundary + missing + workflow.pop("violations") + transcript["violations"]
            final = replayer.run(segment[-1]["sha"]) if segment else {"outcomes": {}}
            stage_reports.append({
                "stage": k,
                "change_file": stage["change_file"],
                "base_sha": stage["base_sha"][:10],
                "end_sha": stage["end_sha"][:10],
                "num_commits": len(segment),
                "commits": [{"sha": c["sha"][:10], "type": c["type"], "subject": c["subject"], "files": c["files"]}
                            for c in segment],
                "num_test_runs_logged": len(testlog),
                "final_commit_tests": {kk: v for kk, v in final.items() if kk != "outcomes"},
                **workflow,
                "violations": violations,
                "warnings": warnings,
                "process_compliant": not violations,
                "tool_counts": transcript["tool_counts"],
                "permission_denials": transcript["permission_denials"],
            })
            previous_end = stage["end_sha"]
        final = replayer.run(commits[-1]["sha"])

    known = {c["sha"] for c in commits}
    orphaned = sorted({e["head"] for e in full_testlog if e.get("head") not in known | {"none"}})
    extra_warnings = []
    if orphaned:
        extra_warnings.append({"commit": None, "subject": None,
                               "rule": "history rewritten (test runs on commits missing from the final history)",
                               "detail": ", ".join(h[:10] for h in orphaned)})
    violations = [v for r in stage_reports for v in tagged(r["violations"], r["stage"])]
    warnings = [w for r in stage_reports for w in tagged(r["warnings"], r["stage"])] + extra_warnings
    tool_counts = {}
    for r in stage_reports:
        for tool, count in r["tool_counts"].items():
            tool_counts[tool] = tool_counts.get(tool, 0) + count
    aggregate = {}
    if condition == "tdd":
        aggregate = {
            "final_tests": stage_reports[-1].get("final_tests"),
            "tests_never_red": sum(r.get("tests_never_red", 0) for r in stage_reports),
            "cycles": [{**c, "stage": r["stage"]} for r in stage_reports for c in r.get("cycles", [])],
            "num_cycles": sum(r.get("num_cycles", 0) for r in stage_reports),
            "compliant_cycles": sum(r.get("compliant_cycles", 0) for r in stage_reports),
            "non_compliant_cycles": sum(r.get("non_compliant_cycles", 0) for r in stage_reports),
        }
    else:
        aggregate = {"replay": {sha: v for r in stage_reports for sha, v in r.get("replay", {}).items()}}
    return {
        "run": run_dir.name,
        "task_id": meta.get("task_id"),
        "condition": condition,
        "num_commits": len(commits),
        "commits": [{"sha": c["sha"][:10], "type": c["type"], "subject": c["subject"], "files": c["files"]}
                    for c in commits],
        "num_test_runs_logged": len(full_testlog),
        "final_commit_tests": {k: v for k, v in final.items() if k != "outcomes"},
        **aggregate,
        "violations": violations,
        "warnings": warnings,
        "process_compliant": not violations,
        "tool_counts": tool_counts,
        "permission_denials": [d for r in stage_reports for d in r["permission_denials"]],
        "stages": stage_reports,
    }


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--phase")
    parser.add_argument("--task")
    parser.add_argument("names", nargs="*")
    args = parser.parse_args(argv)
    run_dirs = common.select_runs(common.require_phase(args.phase), args.task, args.names)
    for run_dir in run_dirs:
        if not (run_dir / "run_meta.json").exists():
            print(f"WARNING: {run_dir} has no run_meta.json, skipped", file=sys.stderr)
            continue
        report = check_run(run_dir)
        (run_dir / "process.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        extra = (f", cycles {report['compliant_cycles']}/{report['num_cycles']} compliant"
                 if report["condition"] == "tdd" else "")
        print(f"{report['task_id']}/{run_dir.name}: {len(report['violations'])} violation(s), "
              f"{len(report['warnings'])} warning(s){extra}")


if __name__ == "__main__":
    main(sys.argv[1:])
