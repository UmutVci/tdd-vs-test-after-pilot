"""Aggregates run_meta.json, process.json and evaluation.json of all runs of a phase into
results/<phase>/summary.csv and results/<phase>/report.md (one section per task).

If results/<phase>/assessment.md exists, its content is appended to the report as the
qualitative assessment section (written by hand after inspecting the runs).

--pooled (blind calibration): writes only results/<phase>/pooled_summary.csv and
pooled_report.md with numbers pooled over both conditions per task. Neither file contains
per-condition numbers, run names (they contain the condition) or process results.

Multi-stage runs (run_meta.json "stages"): cost, turns and duration come from the totals; summary.csv gets
per-stage columns (hidden_pass_rate_s<k>, process_compliant_s<k>, violations_s<k>, wall_seconds_s<k>,
cost_usd_s<k>, timed_out_s<k>), the report a per-stage table. The pooled files get per-stage median pass rates.

Usage: python scripts/summarize.py [--phase calibration|main] [--task <task_id>] [--pooled]
"""
import argparse
import csv
import json
import statistics
import sys

import common

RESULTS_DIR = common.RESULTS_DIR

POOLED_COLUMNS = [
    "task_id", "phase", "runs", "median_hidden_pass_rate", "min_hidden_pass_rate",
    "max_hidden_pass_rate", "runs_at_100_percent", "runs_stopped_timeout_or_budget",
    "median_wall_seconds", "median_cost_usd",
]

COLUMNS = [
    "task_id", "phase", "run", "condition", "model", "hidden_passed", "hidden_total", "hidden_pass_rate",
    "agent_tests", "agent_tests_all_pass", "line_coverage", "branch_coverage",
    "process_compliant", "violations", "warnings", "tdd_cycles", "tdd_compliant_cycles", "tdd_tests_never_red",
    "commits", "test_runs_logged", "wall_seconds", "duration_ms", "num_turns",
    "total_cost_usd", "result_subtype", "timed_out",
]


STAGE_COLUMNS = ("hidden_pass_rate", "process_compliant", "violations", "wall_seconds", "cost_usd", "timed_out")


def stage_column_names(max_stages):
    extra = ["infra_failure_or_incomplete"] if max_stages else []
    return extra + [f"{c}_s{k}" for k in range(1, max_stages + 1) for c in STAGE_COLUMNS]


def stage_values(meta, process, evaluation):
    """Per-stage columns of a multi-stage run."""
    values = {}
    eval_stages = {e["stage"]: e for e in evaluation.get("stages", [])}
    proc_stages = {p["stage"]: p for p in process.get("stages", [])}
    for st in meta.get("stages", []):
        k = st["stage"]
        hidden = eval_stages.get(k, {}).get("hidden", {})
        proc = proc_stages.get(k)
        values.update({
            f"hidden_pass_rate_s{k}": round(hidden["pass_rate"], 3) if "pass_rate" in hidden else None,
            f"process_compliant_s{k}": proc.get("process_compliant") if proc else None,
            f"violations_s{k}": len(proc.get("violations", [])) if proc else None,
            f"wall_seconds_s{k}": st.get("wall_seconds"),
            f"cost_usd_s{k}": (st.get("result") or {}).get("total_cost_usd"),
            f"timed_out_s{k}": st.get("timed_out"),
        })
    return values


def incomplete_count(details):
    return sum(common.run_incomplete(m) for _, m, _, _ in details)


def stage_stopped(stage):
    return bool(stage.get("timed_out")) or "budget" in str((stage.get("result") or {}).get("subtype"))


def load(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def collect(phase, task_id=None):
    rows, details = [], []
    for run_dir in common.discover_runs(phase, task_id):
        meta, process, evaluation = (load(run_dir / f) for f in
                                     ("run_meta.json", "process.json", "evaluation.json"))
        if not meta:
            continue
        stages = meta.get("stages") or []
        if stages:
            result = {**(meta.get("totals") or {}), "subtype": (stages[-1].get("result") or {}).get("subtype")}
        else:
            result = meta.get("result") or {}
        hidden = evaluation.get("hidden", {})
        own = evaluation.get("agent_tests", {})
        coverage = own.get("coverage") or {}
        rows.append({
            "task_id": meta.get("task_id"),
            "phase": meta.get("phase"),
            "run": run_dir.name,
            "condition": meta.get("condition"),
            "model": meta.get("model"),
            "hidden_passed": hidden.get("passed"),
            "hidden_total": hidden.get("total"),
            "hidden_pass_rate": round(hidden["pass_rate"], 3) if "pass_rate" in hidden else None,
            "agent_tests": own.get("num_tests"),
            "agent_tests_all_pass": own.get("all_pass"),
            "line_coverage": round(coverage["line_coverage"], 3) if coverage.get("line_coverage") is not None else None,
            "branch_coverage": round(coverage["branch_coverage"], 3) if coverage.get("branch_coverage") is not None else None,
            "process_compliant": process.get("process_compliant"),
            "violations": len(process.get("violations", [])),
            "warnings": len(process.get("warnings", [])),
            "tdd_cycles": process.get("num_cycles"),
            "tdd_compliant_cycles": process.get("compliant_cycles"),
            "tdd_tests_never_red": process.get("tests_never_red"),
            "commits": process.get("num_commits"),
            "test_runs_logged": process.get("num_test_runs_logged"),
            "wall_seconds": meta.get("wall_seconds"),
            "duration_ms": result.get("duration_ms"),
            "num_turns": result.get("num_turns"),
            "total_cost_usd": result.get("total_cost_usd"),
            "result_subtype": result.get("subtype"),
            "timed_out": meta.get("timed_out"),
            **({"infra_failure_or_incomplete": common.run_incomplete(meta),
                **stage_values(meta, process, evaluation)} if stages else {}),
        })
        details.append((f"{meta.get('task_id')}/{run_dir.name}", meta, process, evaluation))
    return rows, details


def fmt(value):
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.3f}".rstrip("0").rstrip(".") if value != int(value) else str(int(value))
    return str(value)


def table(headers, rows):
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(fmt(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def by_task(rows, details):
    tasks = {}
    for row, detail in zip(rows, details):
        group = tasks.setdefault(row["task_id"], ([], []))
        group[0].append(row)
        group[1].append(detail)
    return dict(sorted(tasks.items(), key=lambda kv: str(kv[0])))


def write_report(rows, details, phase):
    meta_any = details[0][1] if details else {}
    out = [f"# Report: TDD vs. Test-After ({phase})", ""]
    out.append(f"Model: `{meta_any.get('model')}`, effort `{meta_any.get('effort')}`, "
               f"configuration `{meta_any.get('config_version')}`, Claude Code `{meta_any.get('claude_version')}`. "
               f"{len(rows)} runs. This report is descriptive: no statistical tests, and the "
               "numbers must not be read as effects.")
    for task_id, (task_rows, task_details) in by_task(rows, details).items():
        out += ["", f"# Task `{task_id}` ({len(task_rows)} runs)", ""]
        if any(m.get("stages") for _, m, _, _ in task_details):
            out += [f"Runs with infrastructure failure or incomplete stages: {incomplete_count(task_details)} "
                    "(no final-stage result; their top-level hidden result is n/a).", ""]
        out += ["## Per-run overview", ""]
        out.append(table(
            ["Run", "Hidden tests", "Pass rate", "Agent tests (all pass)", "Line / branch cov.",
             "Workflow compliant", "Violations", "TDD cycles (compliant)", "TDD tests never red",
             "Wall time [s]", "Turns", "Cost [USD]"],
            [[r["run"], f"{fmt(r['hidden_passed'])}/{fmt(r['hidden_total'])}", r["hidden_pass_rate"],
              f"{fmt(r['agent_tests'])} ({fmt(r['agent_tests_all_pass'])})",
              f"{fmt(r['line_coverage'])} / {fmt(r['branch_coverage'])}",
              r["process_compliant"], r["violations"],
              f"{fmt(r['tdd_cycles'])} ({fmt(r['tdd_compliant_cycles'])})" if r["condition"] == "tdd" else "-",
              f"{fmt(r['tdd_tests_never_red'])}/{fmt(r['agent_tests'])}" if r["condition"] == "tdd" else "-",
              r["wall_seconds"], r["num_turns"], r["total_cost_usd"]] for r in task_rows]))

        if any(m.get("stages") for _, m, _, _ in task_details):
            out += ["", "## Per-stage overview", ""]
            stage_rows = []
            for name, meta, process, evaluation in task_details:
                eval_stages = {e["stage"]: e for e in evaluation.get("stages", [])}
                proc_stages = {p["stage"]: p for p in process.get("stages", [])}
                for st in meta.get("stages", []):
                    k = st["stage"]
                    hidden = eval_stages.get(k, {}).get("hidden", {})
                    own = eval_stages.get(k, {}).get("agent_tests", {})
                    proc = proc_stages.get(k, {})
                    result = st.get("result") or {}
                    stage_rows.append([
                        name, k, f"{fmt(hidden.get('passed'))}/{fmt(hidden.get('total'))}", hidden.get("pass_rate"),
                        f"{fmt(own.get('num_tests'))} ({fmt(own.get('all_pass'))})",
                        proc.get("process_compliant"), len(proc.get("violations", [])) if proc else None,
                        st.get("wall_seconds"), result.get("num_turns"), result.get("total_cost_usd"),
                        st.get("timed_out"), result.get("subtype")])
            out.append(table(
                ["Run", "Stage", "Hidden tests", "Pass rate", "Agent tests (all pass)", "Workflow compliant",
                 "Violations", "Wall time [s]", "Turns", "Cost [USD]", "Timed out", "End state"], stage_rows))

        for title, key in (("Hidden tests per rule", "per_rule"), ("Hidden tests per category", "per_category")):
            out += ["", f"## {title}", ""]
            keys = sorted({k for _, _, _, e in task_details for k in e.get("hidden", {}).get(key, {})},
                          key=lambda k: (common.rule_sort_key(k), k))
            out.append(table(["Run", *keys], [
                [name, *(f"{e['hidden'][key][k]['passed']}/{e['hidden'][key][k]['total']}"
                         if k in e.get("hidden", {}).get(key, {}) else "n/a" for k in keys)]
                for name, _, _, e in task_details]))

        out += ["", "## Violations and warnings per run", ""]
        for name, meta, process, evaluation in task_details:
            out.append(f"### {name}")
            if meta.get("stages"):
                for st in meta["stages"]:
                    result = st.get("result") or {}
                    out.append(f"- Stage {st['stage']} agent end state: `{result.get('subtype')}`, exit code "
                               f"{st.get('agent_exit_code')}, timed out: {st.get('timed_out')}")
                if meta.get("infra_failure"):
                    out.append(f"- INFRASTRUCTURE FAILURE in stage {meta.get('infra_failed_stage')}: "
                               f"{meta.get('infra_failure_reason')}")
            else:
                result = meta.get("result") or {}
                out.append(f"- Agent end state: `{result.get('subtype')}`, exit code {meta.get('agent_exit_code')}, "
                           f"timed out: {meta.get('timed_out')}")
            out.append("- Commits: " + ", ".join(f"`{c['type']}`" for c in process.get("commits", [])[1:]))
            failed = evaluation.get("hidden", {}).get("failed_tests", [])
            if len(failed) > 12:
                out.append(f"- Failed hidden tests: {len(failed)} (see {name}/evaluation.json)")
            else:
                out.append("- Failed hidden tests: " + (", ".join(f"`{t}`" for t in failed) if failed else "none"))
            for label, key in (("Violations", "violations"), ("Warnings", "warnings")):
                items = process.get(key, [])
                out.append(f"- {label} ({len(items)}):" + ("" if items else " none"))
                for item in items[:40]:
                    where = (f"[stage {item['stage']}] " if item.get("stage") else "") \
                        + (f"`{item['commit']}` " if item.get("commit") else "")
                    detail = f" ({item['detail']})" if item.get("detail") else ""
                    out.append(f"  - {where}{item['rule']}{detail}")
                if len(items) > 40:
                    out.append(f"  - ... {len(items) - 40} more, see {name}/process.json")
            out.append("")

    assessment = RESULTS_DIR / phase / "assessment.md"
    out += ["## Assessment", ""]
    out.append(assessment.read_text(encoding="utf-8").strip() if assessment.exists()
               else f"_Not written yet (results/{phase}/assessment.md)._")
    (RESULTS_DIR / phase / "report.md").write_text("\n".join(out) + "\n", encoding="utf-8")


def median(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 3) if values else None


def pooled_stats(all_rows, all_details):
    """All statistics use only complete runs; infrastructure-failed or incomplete runs are only counted."""
    kept = [(r, d) for r, d in zip(all_rows, all_details) if not r.get("infra_failure_or_incomplete")]
    task_rows, task_details = [r for r, _ in kept], [d for _, d in kept]
    rates = [r["hidden_pass_rate"] for r in task_rows if r["hidden_pass_rate"] is not None]
    def run_stopped(meta):
        if meta.get("stages"):
            return any(stage_stopped(st) for st in meta["stages"])
        return stage_stopped({"timed_out": meta.get("timed_out"), "result": meta.get("result")})

    stopped = sum(run_stopped(m) for _, m, _, _ in task_details)
    multi = any(m.get("stages") for _, m, _, _ in all_details)
    per_stage = {}
    for k in range(1, max((len(m.get("stages") or []) for _, m, _, _ in task_details), default=0) + 1):
        per_stage[f"median_hidden_pass_rate_s{k}"] = median([r.get(f"hidden_pass_rate_s{k}") for r in task_rows])
    return {
        "runs": len(all_rows),
        "median_hidden_pass_rate": median(rates),
        "min_hidden_pass_rate": min(rates) if rates else None,
        "max_hidden_pass_rate": max(rates) if rates else None,
        "runs_at_100_percent": sum(rate == 1 for rate in rates),
        "runs_stopped_timeout_or_budget": stopped,
        "median_wall_seconds": median([r["wall_seconds"] for r in task_rows]),
        "median_cost_usd": median([r["total_cost_usd"] for r in task_rows]),
        **({"runs_infra_failure_or_incomplete": incomplete_count(all_details)} if multi else {}),
        **per_stage,
    }


def write_pooled(rows, details, phase):
    """Pooled over both conditions; no condition, run name or process data is written."""
    tasks = by_task(rows, details)
    stats = {task_id: pooled_stats(*group) for task_id, group in tasks.items()}
    max_stages = max((len([k for k in v if k.startswith("median_hidden_pass_rate_s")]) for v in stats.values()),
                     default=0)
    extra_columns = ["runs_infra_failure_or_incomplete"] if max_stages else []
    pooled_columns = POOLED_COLUMNS + extra_columns + [f"median_hidden_pass_rate_s{k}" for k in range(1, max_stages + 1)]
    with open(RESULTS_DIR / phase / "pooled_summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=pooled_columns)
        writer.writeheader()
        for task_id, values in stats.items():
            writer.writerow({"task_id": task_id, "phase": phase, **values})

    out = [f"# Pooled report ({phase}, blind to condition)", "",
           "Numbers are pooled over both conditions of each task. Per-condition numbers are not part "
           "of this report on purpose. Descriptive only."]
    for task_id, (task_rows, task_details) in tasks.items():
        values = stats[task_id]
        out += ["", f"## Task `{task_id}`", "", table(
            ["Runs", "Median pass rate", "Min", "Max", "Runs at 100 %", "Stopped (timeout/budget)",
             "Median wall [s]", "Median cost [USD]"],
            [[values["runs"], values["median_hidden_pass_rate"], values["min_hidden_pass_rate"],
              values["max_hidden_pass_rate"], values["runs_at_100_percent"],
              values["runs_stopped_timeout_or_budget"], values["median_wall_seconds"],
              values["median_cost_usd"]]])]
        stage_keys = sorted((k for k in values if k.startswith("median_hidden_pass_rate_s")),
                            key=lambda k: int(k.rsplit("_s", 1)[1]))
        if "runs_infra_failure_or_incomplete" in values:
            out += ["", f"Runs with infrastructure failure or incomplete stages: "
                        f"{values['runs_infra_failure_or_incomplete']} (excluded from the pass-rate statistics)."]
        if stage_keys:
            out += ["", "### Median hidden pass rate per stage (pooled)", "", table(
                ["Stage", "Median pass rate"], [[k.rsplit("_s", 1)[1], values[k]] for k in stage_keys])]
        complete = [(r, d) for r, d in zip(task_rows, task_details) if not r.get("infra_failure_or_incomplete")]
        for title, key in (("Hidden pass rate per rule (pooled)", "per_rule"),
                           ("Hidden pass rate per category (pooled)", "per_category")):
            totals = {}
            for _, _, _, evaluation in [d for _, d in complete]:
                for k, b in evaluation.get("hidden", {}).get(key, {}).items():
                    acc = totals.setdefault(k, [0, 0])
                    acc[0] += b["passed"]
                    acc[1] += b["total"]
            out += ["", f"### {title}", "", table(
                ["Key", "Passed", "Total", "Rate"],
                [[k, p, t, p / t if t else None] for k, (p, t) in
                 sorted(totals.items(), key=lambda kv: (common.rule_sort_key(kv[0]), kv[0]))])]
        failures = {}
        for _, _, _, evaluation in [d for _, d in complete]:
            for test in evaluation.get("hidden", {}).get("failed_tests", []):
                failures[test] = failures.get(test, 0) + 1
        out += ["", "### Hidden tests failed by at least half of the runs", ""]
        frequent = sorted(t for t, n in failures.items() if n * 2 >= len(complete))
        out += [f"- `{t}` ({failures[t]}/{len(complete)})" for t in frequent] or ["none"]
    (RESULTS_DIR / phase / "pooled_report.md").write_text("\n".join(out) + "\n", encoding="utf-8")


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--phase")
    parser.add_argument("--task")
    parser.add_argument("--pooled", action="store_true")
    args = parser.parse_args(argv)
    phase = common.require_phase(args.phase)
    (RESULTS_DIR / phase).mkdir(parents=True, exist_ok=True)
    rows, details = collect(phase, args.task)
    if args.pooled:
        write_pooled(rows, details, phase)
        print(f"Wrote results/{phase}/pooled_summary.csv and pooled_report.md ({len(rows)} runs)")
        return
    max_stages = max((len(m.get("stages") or []) for _, m, _, _ in details), default=0)
    with open(RESULTS_DIR / phase / "summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS + stage_column_names(max_stages))
        writer.writeheader()
        writer.writerows(rows)
    write_report(rows, details, phase)
    print(f"Wrote results/{phase}/summary.csv and report.md ({len(rows)} runs)")


if __name__ == "__main__":
    main(sys.argv[1:])
