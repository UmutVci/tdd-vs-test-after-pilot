# Calibration report (rounds 1-3)

Status: 2026-12-13. Descriptive only. Calibration was read pooled over both conditions (blind);
per-condition numbers were not looked at. Details and the reasons for each step are in
`docs/DECISIONS.md`; the pooled reports are in `results/calibration/` (round 1),
`results/round2/calibration/` and `results/round3/calibration/`.

## Summary

Every one of the 30 calibration runs passed 100 % of the hidden tests, in every stage, rule and test
category. Together with the pilot (6/6 runs at 36/36), 36 of 36 runs reached full correctness. The
pre-registered target band (pooled median pass rate 0.55-0.90, at most 2 of 6 runs at 100 % per
task) was missed in every round. As decided before round 3, no further calibration rounds follow.

In this setting, the research question can only be answered with: no difference in functional
correctness was observed, because both workflows produced fully correct code in every run (ceiling
effect). With 3 runs per condition, task and round this is a description, not evidence of equality.

## Tasks

| Task | What the agent builds | Rules | Hidden tests |
|---|---|---|---|
| `duration` (pilot) | `parse_duration` for strings like `1h30m` | 10 | 36 |
| `ledger` | Loyalty points ledger: purchase, redeem, refund, tiers, expiry | 15 | 88 |
| `sheet` | Mini spreadsheet: formulas, ranges, cycles, error values | 13 | 120 |
| `ledger_cr` | `ledger` plus two change requests, each implemented by a new agent process in the same repository | 15 + 2 changes | 88 / 102 / 124 per stage |

`ledger_cr` change requests: stage 2 adds a platinum tier and makes point validity depend on the
tier at purchase; stage 3 adds partial refunds with proportional clawback. Both change existing
rules, so existing tests have to be updated.

## Results (pooled over both conditions)

| Round | Model, CLI | Task | Runs | Runs at 100 % | Median wall | Median cost |
|---|---|---|---|---|---|---|
| Pilot | Sonnet 5.5 | duration | 6 | 6 | 19-86 s (range) | $0.04-0.17 (range) |
| 1 (2026-12-09) | Sonnet 5.5, 2.1.335 | ledger | 6 | 6 | 120 s | $0.29 |
| 1 (2026-12-09) | Sonnet 5.5, 2.1.335 | sheet | 6 | 6 | 143 s | $0.32 |
| 2 (2026-12-10) | Sonnet 5.5, 2.1.341 | ledger_cr | 6 | 6 (every stage) | 186 s | $0.47 |
| 3 (2026-12-13) | Haiku 5.5, 2.1.345 | ledger_cr | 6 | 6 (every stage) | 546 s | $0.23 |
| 3 (2026-12-13) | Haiku 5.5, 2.1.345 | sheet | 6 | 6 | 376 s | $0.23 |

No timeouts, budget stops or infrastructure failures in any round. Effort was `medium` throughout.

## Interpretation

- More interacting rules (round 1), changes to existing code (round 2) and a weaker model (round 3)
  did not produce a single hidden-test failure. The weaker model only changed wall time (about 3x)
  and cost (about half).
- The assumed mechanism (TDD helps when a task cannot be solved correctly in one step and
  incremental feedback reveals mistakes) cannot act here, because no mistakes occur.

## Limitations

- 3 runs per condition, task and round: rare failures (e.g. 1 in 20 runs) would not be visible.
- One provider, two models, Python only; SPECs and hidden tests written by the author; SPECs written
  to be unambiguous (requirement detail is not a factor).
- Tasks, the change-request variant and the model switch were decided after seeing earlier rounds,
  each recorded in `docs/DECISIONS.md` before the next round's data.
- Raw run data (full agent transcripts, workspaces) is not published because it contains local
  paths.
