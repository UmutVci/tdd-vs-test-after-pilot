# Decision log

Chronological record of design decisions, what was observed and why things were changed.
Add new entries at the end of "Log"; update "Open decisions" when one is settled.

## Original brief (from the user, Stage 1)

- Pilot goals: (1) can both workflows be applied reliably with a coding agent, (2) can Red-Green-Refactor
  adherence be checked automatically from logs, (3) can functional correctness be measured with an
  independent test suite. The pilot is not meant to produce results.
- The assistant is the orchestrator: it must not solve the task or place any solution code anywhere.
- Each run is a separate, new headless `claude -p` process; no subagents or Task tool.
- SPEC and the three prompt files are used verbatim.
- CLI flags must be checked with `claude --help` / `--version`, not guessed.
- Python + pytest in a virtualenv. Workspaces outside the project folder. Transcripts and logs are
  copied to `runs/<condition>_<n>/` afterwards.
- Hidden tests: about 25-35 tests, normal cases, boundaries, one per error rule, rule id in the
  docstring, nothing beyond the SPEC.
- Stage 1: build and verify, then stop for approval. Stage 2: 3 runs per condition, analysis, report
  with a modest assessment ("3+3 runs allow no statistical conclusions").
- All code and Markdown in English.

## Log

### 2026-11-13 - Stage 1 setup

- Claude Code 2.1.309 (copy bundled with the desktop app; not on `PATH`). Python 3.13.15 via `uv`.
- Model fixed to `claude-sonnet-5-5`, effort `medium` (the user named no model; chosen as a cheaper,
  representative model; can be overridden).
- `--max-turns` is not listed in `claude --help` of 2.1.309, so it is not used; replaced by
  `--max-budget-usd 10` and `timeout 5400`.
- `--bare` not used: in 2.1.309 it authenticates only with `ANTHROPIC_API_KEY`; the user uses a
  claude.ai login. Isolation instead via `--safe-mode`, `--restricted`, `--strict-mcp-config`,
  `--no-session-persistence`, `--disable-slash-commands`, a scrubbed environment and an empty global
  git config.
- Hidden tests: 36 tests (R1-R8, R10; R9 is covered by every invalid-input test). Two deliberate
  interpretations to keep in mind: `1_000s` and the Arabic-Indic digit `٣s` are invalid under R3
  (Python's `int()` would accept them); `"\t45s\n"` treats tab/newline as whitespace under R5.
- Verified: the stub fails all 36 hidden tests with `NotImplementedError`; the checkers detect planted
  violations in a synthetic (task-unrelated) git history.
- The user approved Stage 1.

### 2026-11-13 - Stage 2, configuration v1

- Smoke test passed (commit and `./run_tests.sh` work; reading outside the workspace denied; no MCP
  servers). The only plugins loaded are Claude Code's built-in ones, which `--safe-mode` does not
  remove; accepted.
- First pilot attempt produced no data because of an orchestration bug (a `name` loop variable in the
  sourced `agent_config.sh` overwrote the run name). Fixed; no agent had run.
- Result: 3 of 6 runs (tdd_2, tdd_3, test_after_3) stopped after 3-4 turns without a commit. Cause:
  the agent wrote files with a Bash heredoc chained with test run and commit; v1 allowed only
  `Bash(git *)` and `Bash(./run_tests.sh*)`, so `dontAsk` denied the whole call and the agent gave up.
  The other 3 runs switched to the Write tool and finished (36/36 hidden tests).
- tdd_1 ended with `refactor: add tests covering remaining SPEC rules` adding 17 tests that never
  went through red. The checker did not flag this; rules "green/refactor adds new tests" and metric
  `tests_never_red` were added (post hoc).

### 2026-11-13 - Configuration v2 and re-runs

- Decision (user): widen the permission and re-run the 3 failed runs. v2 = `--allowedTools ... Bash`
  (Bash in general); everything else unchanged. `CONFIG_VERSION` is recorded in `run_meta.json`.
- Trade-off accepted: Bash is not confined to the workspace; access outside is only detected
  afterwards by the transcript scan. File tools remain confined by `--restricted`.
- Smoke test v2 passed, including a heredoc write + commit in one Bash call.
- Failed v1 runs moved to `runs_archive/v1-bash-restricted/` (kept, not summarised).
- All 3 re-runs completed with 0 permission denials and 36/36 hidden tests.
- All 3 TDD runs end with a `refactor:` commit that adds tests (17, 14, 5); 57-68 % of the final TDD
  tests never failed. The agents' own final messages explain it: earlier green steps implemented far
  more than required (one anchored regex), so remaining rules already passed and no red step was
  possible. tdd_2 also amended a broken commit; rule "history rewritten" was added (post hoc).
- The pilot therefore mixes v1 (tdd_1, test_after_1, test_after_2) and v2 (tdd_2, tdd_3,
  test_after_3); stated in the reports.

### 2026-11-13 - Publication

- Public repository `UmutVci/tdd-vs-test-after-pilot`, first commit `17d72d3`: setup code and
  `results/` (reports, assessment, summary.csv). Not included: `runs/`, `runs_archive/`, `.venv`,
  console logs (local paths, personal data in transcripts).
- Commit identity for this repository: `UmutVci` with the GitHub noreply address (the global git
  identity is a work account and must not appear in this public repository).

### 2026-11-14 - Research question and commitments to the supervisor

- Official research question (German, agreed with the supervisor): "Inwieweit unterscheidet sich die
  funktionale Korrektheit von Code, den ein KI-Coding-Agent in einem TDD-Workflow erzeugt, von der eines
  Test-After-Workflows, gemessen an einer unabhängigen, vorab definierten Testsuite?" README and
  AGENTS.md updated.
- Plan communicated to the supervisor before the pilot: same agent, model and settings for both
  workflows; identical requirements and fixed interface; hidden evaluation tests run after each run;
  one commit per TDD phase and logged test runs; check whether hooks can enforce the order; every run
  in a new session with a fresh repository copy (possibly in a container); then several tasks of
  different complexity and requirement detail, with repeated runs; methodology after Wohlin et al.
  (2024).
- Not yet done in the pilot (stated in the e-mail with the pilot results): enforcing the TDD order
  with hooks, running in a container.

### 2026-12-09 - Main experiment design decisions (user)

Diagnosis of the pilot ceiling: `parse_duration` is one pure function whose rules describe one regular
language (solvable with one anchored regex), the SPEC gives examples for almost every rule, and every
hidden test checks exactly one rule. The same property caused the non-minimal green steps (later rules
already passed, so no red step was possible). Decisions taken by the user:

1. **Task set:** two new tasks of graded complexity, A = stateful loyalty points ledger (medium),
   B = cell sheet evaluator (hard). A two-phase change-request task (C) is not part of the main
   experiment. `parse_duration` stays the documented easy pilot task and is not re-run.
2. **Prompts:** task-specific names in `prompts/*.md` are replaced by placeholders filled from the
   task's `task.json`; the text is otherwise unchanged. Settles open decision 3: `tdd.md` states that
   GREEN implements only what the new test requires and that REFACTOR must not add tests. TDD fidelity
   is still measured. Final wording (confirmed by the user): GREEN "Implement only what the new test
   requires, no behavior beyond it."; REFACTOR "Do not add new tests."
3. **Layout:** tasks move to `tasks/<task_id>/`, hidden tests to `hidden_tests/<task_id>/`. The pilot
   state is tagged `pilot-v1` (annotated tag on `19524e7`) and is reproducible from that tag.
4. **SPEC style:** one style for all new tasks: rules stated completely in prose, at most one example
   per complex rule, no examples of rule interactions. Requirement detail is **not** an experimental
   factor (deviation from the plan communicated to the supervisor; to be reported).
5. **Model:** `claude-sonnet-5-5`, effort `medium`, fixed. If calibration still shows a ceiling, the
   task is made harder (rules added), not the model or effort changed.
6. **Calibration:** per task 3 runs per condition, interleaved, read only pooled (blind to condition),
   never reused as main data. Target: pooled median hidden pass rate 0.55-0.90, at most 2 of 6 runs at
   100 %, at most 1 of 6 timeouts/budget stops. Adjust by clarifying the SPEC or changing rules (never
   expected values to match the agents); at most 2 rounds per task; then freeze everything (git tag).
7. **Oracle:** independent hidden test suites as in the pilot, no reference implementation. Safeguards:
   expected value derived step by step from the SPEC in each docstring, invariant tests, the stub fails
   every test, audit of every test failed by most calibration runs, review of the tests against the
   SPEC by the user. Test names carry a category (`single`, `combo`, `error`) and the rule ids.
8. **Sample size:** target 20 runs per condition per task (minimum 10). Fixed after calibration (using
   the measured cost and time, pooled), before any main data; no extension after seeing results.
9. **Analysis:** primary metric hidden pass rate per run and task; two-sided Mann-Whitney U per task,
   alpha 0.05, Holm across the two tasks, Cliff's delta with bootstrap CI. Intention-to-treat primary,
   per-protocol as sensitivity analysis. Infrastructure failures (no agent turn, auth, rate limit) are
   archived and re-run at the end; agent failures (timeout, giving up) count as data.
10. **Checker rules are frozen** before calibration. Hooks and containers stay out (hooks would force
   the treatment and are disabled by `--safe-mode`); stated as limitations.

### 2026-12-09 - Setup committed, smoke test v3

- Setup committed on branch `main-experiment-setup` (`f4f73d6`); not pushed.
- The desktop app had updated the bundled CLI from 2.1.309 (pilot) to 2.1.335. All agent flags are
  still listed in `claude --help` of 2.1.335; `--max-turns` is still absent. Smoke test with config
  `v3-multitask` passed (commit + heredoc, `./run_tests.sh` log line, canary read denied and not
  leaked, no MCP servers, only built-in plugins; 5 turns, $0.02). The CLI version must stay fixed
  for calibration and main data (pin `CLAUDE_BIN`); every `run_meta.json` records it.

### 2026-12-09 - Calibration round 1 (pooled, blind to condition)

- `scripts/run_experiment.sh calibration 3 20261209 ledger sheet`: 12 runs, CLI 2.1.335, config
  v3-multitask, all finished (exit 0, no timeout or budget stop). Read only pooled
  (`results/calibration/pooled_report.md`); no per-condition numbers were looked at.
- ledger: 6/6 runs 88/88 hidden tests (median wall 120 s, median cost $0.29).
- sheet: 6/6 runs 120/120 hidden tests (median wall 143 s, median cost $0.32).
- Every rule and category at 100 %, no test failed by any run. Target band (median 0.55-0.90, at
  most 2 of 6 at 100 %) missed by a wide margin on both tasks: the ceiling persists with
  `claude-sonnet-5-5` / `medium` even for tasks with interacting rules and 88-120 hidden tests.
  Pending user decision on how to proceed (decision 5 allows only adding rules).

### 2026-12-10 - Multi-stage change-request task `ledger_cr` (user, supervisor agreed)

Reaction to the ceiling in calibration round 1. Revises decision 1 of 2026-12-09 ("task C not part of
the main experiment"); model, effort, agent flags, oracle method and analysis plan are unchanged.

1. **Task `ledger_cr`:** stage 1 = task `ledger` unchanged (SPEC, template, prompts, 88 hidden tests);
   stage 2 = `tasks/ledger_cr/changes/CHANGE_1.md` (platinum tier, validity length by earning tier);
   stage 3 = `CHANGE_2.md` (partial refunds). Each stage is a fresh `claude -p` process in the same
   workspace. Before stage k>1 the orchestrator commits `CHANGE_{k-1}.md` ("chore: add ...",
   orchestrator identity). Both change files were reviewed independently for ambiguity; a full
   refund under CHANGE_2 equals the old R13/R14, and all 88 ledger hidden tests stay valid as
   regression tests for stages 2 and 3.
2. **Change-stage prompts** (new verbatim files): `prompts/change_header.md` + blank line +
   `prompts/tdd_change.md` or `prompts/test_after_change.md`, placeholder `{change_file}` in
   addition to the three existing ones. TDD RED may add one test or change one existing test and
   update/remove tests that expect the old behaviour of that piece; Test-After IMPLEMENT must not
   change, add or run tests; Test-After TEST may change, remove and add tests.
3. **Naming:** task steps are called *stages* ("phase" stays calibration/main).
4. **Budget/timeout per stage** (same flags as before). Agent failure in a stage (timeout, budget,
   no commit): the next stages still run (intention-to-treat). Infrastructure failure: the whole
   run is archived and repeated.
5. **Evaluation:** a snapshot of the working tree after each stage is evaluated against that stage's
   hidden suite; the final stage is the primary metric.
6. **Checker:** the frozen rules are applied per stage segment. One documented extension for stages
   k>1: if a red commit adds or changes tests, at least one of them must fail (changed = test
   function AST differs from the parent commit); the "exactly one new test" warning becomes
   "exactly one added or changed test". Orchestrator commits are recognised and skipped.
7. `CONFIG_VERSION` stays `v3-multitask` (agent flags unchanged); stage data are recorded in
   `run_meta.json`.
8. Calibration round 2 (the last allowed round) is run on `ledger_cr` with 3+3 runs, read pooled.
   It uses separate roots so that round-1 data and workspaces stay apart and are not reachable as
   siblings (round-1 `ledger` workspaces would hold finished stage-1 solutions):
   `TDD_PILOT_RUNS_ROOT=/tmp/tdd-pilot-runs-r2`, `TDD_PILOT_DATA_DIR=data/round2`,
   `TDD_PILOT_RESULTS_DIR=results/round2`, seed 20261210. Pipeline reviewed independently in three
   rounds (final: approved).
9. Known false positive: one round-1 run has the violation "transcript references forbidden
   location" only because a pytest traceback printed the project's `.venv` path (the agent's PATH
   uses `<project>/.venv/Scripts`); the agent did not access the project folder. Moving the venv
   out of the project folder before the main experiment would avoid this (needs a config bump and a
   smoke test).

### 2026-12-10 - Calibration round 2 (pooled, blind to condition)

- `ledger_cr`, 6 runs (3 per condition, seed 20261210), each with 3 stages; all finished, no
  infrastructure failure, no timeout or budget stop. Read only pooled
  (`results/round2/calibration/pooled_report.md`).
- Median hidden pass rate 1.0 in every stage (stage 1: 88 tests, stage 2: 102, stage 3: 124);
  6/6 runs at 100 %, every rule and category at 100 %, no test failed by any run. Median wall time
  186 s, median cost $0.47 per 3-stage run.
- The target band is missed again. This was the last calibration round allowed by decision 6 of
  2026-12-09; the ceiling persists for `claude-sonnet-5-5` / `medium` with rule-interaction tasks,
  a larger hidden suite and requirement changes on existing code. Pending user/supervisor decision.

### 2026-12-13 - Weaker model, calibration round 3 (user; recorded before any round-3 data)

Reaction to the ceiling in rounds 1 and 2. Revises decision 5 of 2026-12-09 (model fixed) and goes
beyond the two-round limit of decision 6; both are deviations to be reported in the paper.

1. **Model:** `claude-haiku-5-5`, effort `medium` (only the model changes; effort, flags, prompts,
   tasks, hidden tests and analysis plan stay as they are). Set via `TDD_PILOT_MODEL` for this
   round; `run_meta.json` records the model of every run.
2. **CLI pinned:** the desktop app updated the bundled CLI between rounds (round 1: 2.1.335,
   round 2: 2.1.341, now 2.1.345). A copy of 2.1.345 is kept at
   `C:\Users\<user>\tdd-pilot-cli\2.1.345\claude.exe` (outside AppData: the app sandbox
   virtualises AppData writes, so a copy there is not visible to a normal terminal) and used via `CLAUDE_BIN` from now on. All agent
   flags are still listed in `claude --help` of 2.1.345 (`--max-turns` still absent). A smoke test
   with the new model precedes the round.
3. **Round 3:** tasks `ledger_cr` and `sheet`, 3 runs per condition each (seed 20261213), read
   pooled only; separate roots `TDD_PILOT_RUNS_ROOT=/tmp/tdd-pilot-runs-r3`,
   `TDD_PILOT_DATA_DIR=data/round3`, `TDD_PILOT_RESULTS_DIR=results/round3`. Same target band.
   If the band is hit, the main experiment uses this model and CLI; if not, the ceiling is reported
   as the result (no further rounds).

### 2026-12-13 - Calibration round 3 (pooled, blind to condition)

Smoke test with `claude-haiku-5-5` and pinned CLI 2.1.345 passed (commit, test log, canary denied,
no MCP servers). Round 3 as planned above: 12 runs, 0 infrastructure failures or incomplete runs,
0 timeouts or budget stops. Read only `results/round3/calibration/pooled_report.md`.

- `ledger_cr`: 6/6 runs at 100 % in all three stages (88 / 102 / 124 hidden tests); median wall
  546 s, median cost $0.23.
- `sheet`: 6/6 runs at 100 % (120 hidden tests); median wall 376 s, median cost $0.23.

Target band not hit (ceiling in every task, stage, rule and category). Per the plan recorded before
the round, no further calibration rounds: the ceiling across two models (Sonnet, Haiku) and the single- and multi-stage tasks is reported
as a result. How to continue (e.g. report the ceiling as the main finding, or a main experiment at
the ceiling with process metrics) is open and decided by the user.

## Open decisions (before the main experiment)

1. **Agent configuration:** keep v2 for all runs of the main experiment (recommended); no mixing.
2. **Ceiling effect:** all 6 pilot runs reached 36/36. Options: a harder task with more interacting
   rules, harder hidden tests, or several tasks. Without this, correctness differences cannot appear.
3. **"Refactor adds tests" / non-minimal green steps (3/3 TDD runs):**
   (a) keep the prompts and treat TDD fidelity (`tests_never_red`, compliant cycles) as a measured
   covariate, or (b) clarify in `prompts/tdd.md` that green must be minimal and refactor must not add
   tests. (b) changes a verbatim prompt and must be decided before data collection.
4. **Number of runs / tasks per condition:** runs cost $0.04-0.17 and take 19-86 s, so many more runs
   are affordable.
5. **Freeze the checker rules** (pre-registration) and decide whether non-compliant TDD runs stay in
   the analysis (intention-to-treat) or are analysed separately.
6. Optional: check "minimal green" more strictly (e.g. mutation testing per cycle).
7. **Hooks:** evaluate whether Claude Code hooks can enforce the TDD order (e.g. block edits to `src/`
   until a failing test is logged). Note: `--safe-mode` disables hooks, so enforcing hooks would need
   a different isolation setup. Enforcing the order changes the treatment (process is forced instead
   of measured) and must be decided before data collection.
8. **Container:** decide whether runs move into a container (stronger isolation than v2, where Bash
   is not confined to the workspace).
9. **Task set:** several tasks of different complexity and requirement detail, as promised to the
   supervisor; each needs its own SPEC, template stub and hidden tests.
