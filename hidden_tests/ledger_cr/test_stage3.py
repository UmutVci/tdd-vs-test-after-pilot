"""Independent evaluation tests for PointsLedger, task ledger_cr, stage 3 (never shown to the agents).

Expected results follow tasks/ledger/SPEC.md as changed by CHANGE_1.md and CHANGE_2.md
(tasks/ledger_cr/changes/). The first part repeats the stage-1 tests of
hidden_tests/ledger/test_hidden.py unchanged (regression: their expected results are the same under
the changed requirements); the later part tests the changed rules.

Test names follow test_<category>_r<i>[_r<j>...]_<desc>; the docstring starts with the same category
and rule ids, followed by the derivation. Categories: single (one rule), combo (interaction of rules,
asserting values or state), error (tests that only assert an exception).

Notation in derivations: basic earning is amount_cents * 100 // 10000 = amount_cents // 100 points;
"qs" = qualifying spend; a lot "Tn" is the lot of purchase Tn.

The module under test is loaded from the path in TASK_MODULE_PATH (set by scripts/evaluate.py;
default ./src/ledger.py).
"""
import importlib.util
import os
import sys

import pytest

_MODULE_PATH = os.environ.get("TASK_MODULE_PATH") or os.path.join("src", "ledger.py")
sys.path.insert(0, os.path.dirname(os.path.abspath(_MODULE_PATH)))
_spec = importlib.util.spec_from_file_location("ledger_under_test", _MODULE_PATH)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
PointsLedger = _module.PointsLedger


# --- R1: members ------------------------------------------------------------

def test_single_r1_unknown_member_balance_is_zero():
    """single R1: balance of a member without purchases is 0."""
    assert PointsLedger().balance("x", 0) == 0


def test_single_r1_unknown_member_tier_is_basic():
    """single R1: tier of a member without purchases is "basic"."""
    assert PointsLedger().tier("x", 0) == "basic"


def test_single_r1_members_are_case_sensitive():
    """single R1: "anna" buys 10000 cents (basic -> 100 points); "Anna" is another member."""
    ledger = PointsLedger()
    ledger.purchase("anna", 10000, 0)
    assert ledger.balance("Anna", 0) == 0
    assert ledger.balance("anna", 0) == 100


def test_single_r1_members_are_not_trimmed():
    """single R1: " anna" buys; "anna" (without the space) has no points."""
    ledger = PointsLedger()
    ledger.purchase(" anna", 10000, 0)
    assert ledger.balance("anna", 0) == 0
    assert ledger.balance(" anna", 0) == 100


# --- R2: type errors --------------------------------------------------------

def test_error_r2_member_not_str():
    """error R2: member 5 is not a str -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().purchase(5, 100, 0)


def test_error_r2_tier_member_none():
    """error R2: member None in tier -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().tier(None, 0)


def test_error_r2_amount_bool():
    """error R2: amount_cents True is a bool -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().purchase("a", True, 0)


def test_error_r2_amount_float():
    """error R2: amount_cents 100.0 is not an int -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().purchase("a", 100.0, 0)


def test_error_r2_day_float():
    """error R2: day 1.0 is not an int -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().balance("a", 1.0)


def test_error_r2_txn_id_not_str():
    """error R2: txn_id 1 is not a str -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().refund(1, 0)


# --- R3: value errors -------------------------------------------------------

def test_error_r3_empty_member():
    """error R3: empty member -> ValueError."""
    with pytest.raises(ValueError):
        PointsLedger().purchase("", 100, 0)


def test_error_r3_whitespace_member():
    """error R3: member of only space, tab and newline -> ValueError."""
    with pytest.raises(ValueError):
        PointsLedger().purchase(" \t\n", 100, 0)


def test_error_r3_amount_zero():
    """error R3: amount_cents 0 < 1 -> ValueError."""
    with pytest.raises(ValueError):
        PointsLedger().purchase("a", 0, 0)


def test_error_r3_points_zero():
    """error R3: points 0 < 1 -> ValueError."""
    with pytest.raises(ValueError):
        PointsLedger().redeem("a", 0, 0)


def test_error_r3_negative_day():
    """error R3: day -1 < 0 -> ValueError."""
    with pytest.raises(ValueError):
        PointsLedger().tier("a", -1)


# --- R4: time order ---------------------------------------------------------

def test_single_r4_same_day_allowed():
    """single R4: two purchases on day 5 are allowed; ids T1, T2 (R6)."""
    ledger = PointsLedger()
    assert ledger.purchase("a", 10000, 5) == "T1"
    assert ledger.purchase("a", 10000, 5) == "T2"


def test_error_r4_earlier_day_rejected():
    """error R4: purchase on day 5, then a purchase on day 4 -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 100, 5)
    with pytest.raises(ValueError):
        ledger.purchase("a", 100, 4)


def test_error_r4_r10_balance_query_advances_clock():
    """error R4 R10: balance on day 50 is a successful call; a purchase on day 10 -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 100, 0)
    ledger.balance("a", 50)
    with pytest.raises(ValueError):
        ledger.purchase("a", 100, 10)


def test_error_r4_r1_query_of_unknown_member_advances_clock():
    """error R4 R1: tier of an unknown member on day 20 is valid; balance on day 19 -> ValueError."""
    ledger = PointsLedger()
    assert ledger.tier("x", 20) == "basic"
    with pytest.raises(ValueError):
        ledger.balance("a", 19)


def test_combo_r4_r5_r13_refund_on_earlier_day_rejected():
    """combo R4 R5 R13: purchase T1 on day 5 (100 points); refund on day 4 -> ValueError,
    nothing changes (R5): balance on day 5 is still 100."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 5)
    with pytest.raises(ValueError):
        ledger.refund("T1", 4)
    assert ledger.balance("a", 5) == 100


# --- R5: failed calls change nothing, TypeError precedence -----------------

def test_combo_r4_r5_failed_call_does_not_advance_clock():
    """combo R4 R5: purchase with amount 0 on day 50 fails (R3) and records no day,
    so a purchase on day 10 succeeds and gets T1."""
    ledger = PointsLedger()
    with pytest.raises(ValueError):
        ledger.purchase("a", 0, 50)
    assert ledger.purchase("a", 10000, 10) == "T1"


def test_combo_r4_r5_failed_type_call_does_not_advance_clock():
    """combo R4 R5: purchase with a non-str member on day 50 fails (R2); balance on day 10 works."""
    ledger = PointsLedger()
    with pytest.raises(TypeError):
        ledger.purchase(5, 100, 50)
    assert ledger.balance("a", 10) == 0


def test_combo_r5_r6_failed_purchase_uses_no_id():
    """combo R5 R6: T1, then a failing purchase (amount 0), then the next purchase is T2."""
    ledger = PointsLedger()
    assert ledger.purchase("a", 10000, 0) == "T1"
    with pytest.raises(ValueError):
        ledger.purchase("a", 0, 0)
    assert ledger.purchase("a", 10000, 0) == "T2"


def test_combo_r5_r11_failed_redeem_keeps_points():
    """combo R5 R11: 100 points; redeem 150 fails (> balance); balance stays 100;
    redeem 100 then succeeds with id T2 (the failed redeem used no id) and leaves 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    with pytest.raises(ValueError):
        ledger.redeem("a", 150, 0)
    assert ledger.balance("a", 0) == 100
    assert ledger.redeem("a", 100, 0) == "T2"
    assert ledger.balance("a", 0) == 0


def test_error_r5_r2_r3_type_error_wins_over_value_error():
    """error R5 R2 R3: empty member (R3) and bool amount (R2) -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().purchase("", True, 0)


def test_error_r5_r2_r4_type_error_wins_over_time_order():
    """error R5 R2 R4: after a call on day 10, day True (bool, and 1 < 10) -> TypeError."""
    ledger = PointsLedger()
    ledger.purchase("a", 100, 10)
    with pytest.raises(TypeError):
        ledger.purchase("a", 100, True)


def test_error_r5_r2_r11_type_error_wins_over_redeem_validation():
    """error R5 R2 R11: points True (bool; also not a multiple of 50, balance 0) -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().redeem("a", True, 0)


def test_error_r5_r2_r15_type_error_wins_over_refund_error():
    """error R5 R2 R15: unknown txn id "T99" and bool day -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().refund("T99", True)


# --- R6: transaction ids ----------------------------------------------------

def test_single_r6_first_id_is_t1():
    """single R6: the first successful purchase returns "T1"."""
    assert PointsLedger().purchase("a", 100, 0) == "T1"


def test_single_r6_ids_shared_by_members_and_redemptions():
    """single R6: purchase a -> T1 (100 points), purchase b -> T2, redeem a 50 -> T3."""
    ledger = PointsLedger()
    assert ledger.purchase("a", 10000, 0) == "T1"
    assert ledger.purchase("b", 10000, 0) == "T2"
    assert ledger.redeem("a", 50, 0) == "T3"


def test_single_r6_ids_per_ledger_object():
    """single R6: ids are counted per ledger object; a second ledger starts with T1."""
    first, second = PointsLedger(), PointsLedger()
    assert first.purchase("a", 100, 0) == "T1"
    assert first.purchase("a", 100, 0) == "T2"
    assert second.purchase("a", 100, 0) == "T1"


def test_combo_r6_r13_refund_uses_no_id():
    """combo R6 R13: purchase T1, refund T1, next purchase is T2."""
    ledger = PointsLedger()
    ledger.purchase("a", 100, 0)
    ledger.refund("T1", 0)
    assert ledger.purchase("a", 100, 0) == "T2"


# --- R7: tier ---------------------------------------------------------------

def test_single_r7_silver_threshold():
    """single R7: qs 50000 >= 50000 -> "silver"."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    assert ledger.tier("a", 0) == "silver"


def test_single_r7_below_silver_threshold():
    """single R7: qs 49999 < 50000 -> "basic"."""
    ledger = PointsLedger()
    ledger.purchase("a", 49999, 0)
    assert ledger.tier("a", 0) == "basic"


def test_single_r7_gold_threshold():
    """single R7: qs 150000 >= 150000 -> "gold"."""
    ledger = PointsLedger()
    ledger.purchase("a", 150000, 0)
    assert ledger.tier("a", 0) == "gold"


def test_single_r7_just_below_gold():
    """single R7: qs 149999 -> "silver"."""
    ledger = PointsLedger()
    ledger.purchase("a", 149999, 0)
    assert ledger.tier("a", 0) == "silver"


def test_single_r7_window_includes_day_minus_29():
    """single R7: purchase 50000 on day 0; on day 29 the window is days 0..29 -> "silver"."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    assert ledger.tier("a", 29) == "silver"


def test_single_r7_window_excludes_day_minus_30():
    """single R7: purchase 50000 on day 0; on day 30 the window is days 1..30 -> "basic"."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    assert ledger.tier("a", 30) == "basic"


def test_single_r7_spend_is_summed_within_window():
    """single R7: 30000 on day 0 and 20000 on day 10: qs on day 10 = 50000 -> "silver";
    on day 30 (window 1..30) qs = 20000 -> "basic"."""
    ledger = PointsLedger()
    ledger.purchase("a", 30000, 0)
    ledger.purchase("a", 20000, 10)
    assert ledger.tier("a", 10) == "silver"
    assert ledger.tier("a", 30) == "basic"


def test_combo_r7_r1_spend_is_per_member():
    """combo R7 R1: a and b buy 30000 each; qs of a is 30000 -> "basic"."""
    ledger = PointsLedger()
    ledger.purchase("a", 30000, 0)
    ledger.purchase("b", 30000, 0)
    assert ledger.tier("a", 0) == "basic"


def test_combo_r7_r13_refund_lowers_tier():
    """combo R7 R13: purchase 50000 on day 0 (T1), refund T1 on day 1: qs 0 -> "basic"."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.refund("T1", 1)
    assert ledger.tier("a", 1) == "basic"


# --- R8: earning ------------------------------------------------------------

def test_single_r8_basic_rate_rounds_down():
    """single R8: basic, 1999 cents: 1999 * 100 // 10000 = 19 points."""
    ledger = PointsLedger()
    ledger.purchase("a", 1999, 0)
    assert ledger.balance("a", 0) == 19


def test_single_r8_rounds_down_to_zero():
    """single R8: basic, 99 cents: 99 * 100 // 10000 = 0 points; the purchase still gets T1."""
    ledger = PointsLedger()
    assert ledger.purchase("a", 99, 0) == "T1"
    assert ledger.balance("a", 0) == 0


def test_single_r8_silver_example():
    """single R8: 50000 (tier before: basic) -> 500; then 1999 as "silver"
    (qs 50000): 1999 * 125 // 10000 = 24 (SPEC example); balance 524."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.purchase("a", 1999, 0)
    assert ledger.balance("a", 0) == 524


def test_single_r8_gold_rate():
    """single R8: 150000 (tier before: basic) -> 1500; then 1999 as "gold"
    (qs 150000): 1999 * 150 // 10000 = 29; balance 1529."""
    ledger = PointsLedger()
    ledger.purchase("a", 150000, 0)
    ledger.purchase("a", 1999, 0)
    assert ledger.balance("a", 0) == 1529


def test_combo_r7_r8_purchase_itself_does_not_count_for_its_rate():
    """combo R7 R8: first purchase 150000: tier before it is "basic" (qs 0) -> 1500,
    although the tier afterwards is "gold"."""
    ledger = PointsLedger()
    ledger.purchase("a", 150000, 0)
    assert ledger.balance("a", 0) == 1500
    assert ledger.tier("a", 0) == "gold"


def test_combo_r7_r8_threshold_crossed_on_same_day():
    """combo R7 R8: day 0: 30000 (qs 0, basic) -> 300; 20000 (qs 30000, basic) -> 200;
    1000 (qs 50000, silver) -> 1000 * 125 // 10000 = 12; balance 512."""
    ledger = PointsLedger()
    ledger.purchase("a", 30000, 0)
    ledger.purchase("a", 20000, 0)
    ledger.purchase("a", 1000, 0)
    assert ledger.balance("a", 0) == 512


def test_combo_r7_r8_r9_window_end_restores_basic_rate():
    """combo R7 R8 R9: 50000 on day 0 -> 500; 10000 on day 30 (window 1..30, qs 0, basic) -> 100;
    lot T1 is still valid on day 30 (days 0..89): balance 600."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.purchase("a", 10000, 30)
    assert ledger.balance("a", 30) == 600


def test_combo_r8_r13_r7_refund_does_not_recompute_earned_points():
    """combo R8 R13 R7: T1 50000 (basic) -> 500; T2 10000 as silver -> 125; refund T1 on day 1:
    lot T1 removed, T2 keeps 125 (no recompute), no redemptions so no clawback.
    T3 10000 on day 1: qs 10000 (T1 refunded) -> basic -> 100; balance 225."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 1)
    assert ledger.balance("a", 1) == 125
    ledger.purchase("a", 10000, 1)
    assert ledger.balance("a", 1) == 225


# --- R9: lots and expiry ----------------------------------------------------

def test_single_r9_lot_valid_on_day_89():
    """single R9: purchase on day 0 (100 points) is valid on days 0..89."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    assert ledger.balance("a", 89) == 100


def test_single_r9_lot_expired_on_day_90():
    """single R9: purchase on day 0 is expired from day 90 on."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    assert ledger.balance("a", 90) == 0


def test_combo_r9_r10_lots_expire_separately():
    """combo R9 R10: T1 day 0 -> 100 (valid 0..89); T2 20000 on day 50 (qs 0, basic) -> 200
    (valid 50..139). Balances: day 89: 300, day 90: 200, day 139: 200, day 140: 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 20000, 50)
    assert ledger.balance("a", 89) == 300
    assert ledger.balance("a", 90) == 200
    assert ledger.balance("a", 139) == 200
    assert ledger.balance("a", 140) == 0


def test_error_r9_r11_expired_points_cannot_be_redeemed():
    """error R9 R11: 100 points from day 0; on day 90 the balance is 0, redeem 100 -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    with pytest.raises(ValueError):
        ledger.redeem("a", 100, 90)


# --- R10: balance -----------------------------------------------------------

def test_single_r10_sum_of_lots():
    """single R10: 10000 -> 100 and 5000 (qs 10000, basic) -> 50; balance 150."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 5000, 0)
    assert ledger.balance("a", 0) == 150


def test_single_r10_after_redemption():
    """single R10: 100 points, redeem 50 -> balance 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 50, 0)
    assert ledger.balance("a", 0) == 50


# --- R11: redeem validation -------------------------------------------------

def test_error_r11_not_multiple_of_50():
    """error R11: 100 points, redeem 75 -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    with pytest.raises(ValueError):
        ledger.redeem("a", 75, 0)


def test_error_r11_more_than_balance():
    """error R11: 100 points, redeem 150 -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    with pytest.raises(ValueError):
        ledger.redeem("a", 150, 0)


def test_error_r11_r1_unknown_member_has_nothing_to_redeem():
    """error R11 R1: member without purchases has balance 0; redeem 50 -> ValueError."""
    with pytest.raises(ValueError):
        PointsLedger().redeem("x", 50, 0)


def test_single_r11_redeem_exact_balance():
    """single R11: 100 points, redeem 100 is allowed -> T2; balance 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    assert ledger.redeem("a", 100, 0) == "T2"
    assert ledger.balance("a", 0) == 0


# --- R12: redeem order ------------------------------------------------------

def test_combo_r12_r9_oldest_lot_used_first():
    """combo R12 R9: T1 day 0 -> 100 (valid 0..89); T2 day 10 (qs 10000, basic) -> 100 (10..99).
    Redeem 100 on day 20 empties T1. Day 90: T1 expired (empty anyway), T2 100 -> 100.
    Day 100: T2 expired -> 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 10)
    ledger.redeem("a", 100, 20)
    assert ledger.balance("a", 90) == 100
    assert ledger.balance("a", 100) == 0


def test_combo_r12_r9_partial_lot():
    """combo R12 R9: T1 day 0 -> 100, T2 day 10 -> 100. Redeem 150 on day 20: T1 0, T2 50.
    Day 90: T1 expired -> balance 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 10)
    ledger.redeem("a", 150, 20)
    assert ledger.balance("a", 20) == 50
    assert ledger.balance("a", 90) == 50


def test_combo_r12_r14_r9_same_day_tie_smaller_id_first():
    """combo R12 R14 R9: day 0: T1 -> 100, T2 (qs 10000, basic) -> 100; redeem 100 (T3) takes
    T1 (same day, smaller id). T4 on day 60 (window 31..60, qs 0, basic) -> 100 (valid 60..149).
    Refund T1 on day 95: n = 100 taken by redemptions; other lots valid on day 95: only T4
    (T2 expired) -> T4 loses 100. Balance day 95: 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 100, 0)
    ledger.purchase("a", 10000, 60)
    ledger.refund("T1", 95)
    assert ledger.balance("a", 95) == 0


def test_combo_r12_r14_r6_r9_tie_uses_numeric_id_order():
    """combo R12 R14 R6 R9: b buys 8 times on day 0 (T1..T8). a buys 10000 twice on day 0:
    T9 -> 100, T10 (qs 10000, basic) -> 100. Redeem 100 (T11) takes T9 (9 < 10).
    T12 on day 60 (qs 0, basic) -> 100 (valid 60..149). Refund T9 on day 95: n = 100;
    other valid lots of a on day 95: only T12 -> loses 100. Balance of a on day 95: 0."""
    ledger = PointsLedger()
    for _ in range(8):
        ledger.purchase("b", 100, 0)
    assert ledger.purchase("a", 10000, 0) == "T9"
    assert ledger.purchase("a", 10000, 0) == "T10"
    assert ledger.redeem("a", 100, 0) == "T11"
    assert ledger.purchase("a", 10000, 60) == "T12"
    ledger.refund("T9", 95)
    assert ledger.balance("a", 95) == 0


# --- R13: refund ------------------------------------------------------------

def test_single_r13_refund_removes_points():
    """single R13: purchase T1 (100 points), refund T1 -> balance 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 0)
    assert ledger.balance("a", 0) == 0


def test_combo_r13_r10_other_lots_unchanged():
    """combo R13 R10: T1 -> 100, T2 5000 -> 50; refund T1 (no redemptions) -> balance 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 5000, 0)
    ledger.refund("T1", 0)
    assert ledger.balance("a", 0) == 50


def test_combo_r13_r1_r7_member_with_only_refunded_purchase():
    """combo R13 R1 R7: only purchase 50000 refunded -> balance 0, tier "basic"."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.refund("T1", 0)
    assert ledger.balance("a", 0) == 0
    assert ledger.tier("a", 0) == "basic"


# --- R14: clawback ----------------------------------------------------------

def test_single_r14_clawback_example():
    """single R14: T1 -> 100, T2 -> 100 (day 0); redeem 50 takes it from T1 (T1 50).
    Refund T1 on day 1: T1's 50 removed, n = 50 taken from T2 -> 50. Balance 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 50, 0)
    ledger.refund("T1", 1)
    assert ledger.balance("a", 1) == 50


def test_combo_r14_r12_r9_clawback_takes_oldest_lot_first():
    """combo R14 R12 R9: T1 d0 -> 100, T2 d10 -> 100 (valid 10..99), T3 d20 (qs 20000, basic)
    -> 100 (valid 20..109). Redeem 50 on day 20 from T1. Refund T1 on day 30: n = 50 taken
    from the oldest other lot T2 -> 50. Day 100: T2 expired, T3 100 -> balance 100."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 10)
    ledger.purchase("a", 10000, 20)
    ledger.redeem("a", 50, 20)
    ledger.refund("T1", 30)
    assert ledger.balance("a", 30) == 150
    assert ledger.balance("a", 100) == 100


def test_combo_r14_r8_clawback_capped_and_no_debt():
    """combo R14 R8: T1 10000 -> 100; redeem 100 (T2); T3 1000 (qs 10000, basic) -> 10.
    Refund T1 on day 1: n = 100, other lots hold 10 -> emptied, rest not taken back -> 0.
    T4 10000 on day 1 (qs 1000, basic) -> 100: balance 100 (no debt carried over)."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 100, 0)
    ledger.purchase("a", 1000, 0)
    ledger.refund("T1", 1)
    assert ledger.balance("a", 1) == 0
    ledger.purchase("a", 10000, 1)
    assert ledger.balance("a", 1) == 100


def test_combo_r14_r9_clawback_after_refunded_lot_expired():
    """combo R14 R9: T1 d0 -> 100; redeem 50 on day 10 (T2) from T1. T3 on day 50 (window 21..50,
    qs 0, basic) -> 100 (valid 50..139). Refund T1 on day 95 (T1 expired): n = 50 still
    taken back from T3 -> 50. Balance day 95: 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 50, 10)
    ledger.purchase("a", 10000, 50)
    ledger.refund("T1", 95)
    assert ledger.balance("a", 95) == 50


def test_combo_r14_r9_expired_unused_points_are_not_clawed_back():
    """combo R14 R9: T1 d0 -> 100 never redeemed; T2 d50 -> 100. Refund T1 on day 95:
    n = 0 (expired points were not taken by redemptions) -> balance 100."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 50)
    ledger.refund("T1", 95)
    assert ledger.balance("a", 95) == 100


def test_combo_r14_r13_clawback_losses_are_not_redemptions():
    """combo R14 R13: T1 -> 100, T2 -> 100 (day 0); redeem 100 (T3) empties T1. Refund T1 on
    day 1: n = 100 taken from T2 -> 0. T4 on day 1 (qs 10000, basic) -> 100. Refund T2 on
    day 2: n = 0 (T2 lost points only by clawback) -> balance 100."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 100, 0)
    ledger.refund("T1", 1)
    ledger.purchase("a", 10000, 1)
    ledger.refund("T2", 2)
    assert ledger.balance("a", 2) == 100


def test_combo_r14_r1_clawback_only_from_same_member():
    """combo R14 R1: a T1 -> 100, a redeems 50 (T2), b T3 -> 100. Refund T1: a has no other
    lots -> a 0; b keeps 100."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 50, 0)
    ledger.purchase("b", 10000, 0)
    ledger.refund("T1", 0)
    assert ledger.balance("a", 0) == 0
    assert ledger.balance("b", 0) == 100


# --- R15: refund errors -----------------------------------------------------

def test_error_r15_unknown_id():
    """error R15: no transactions yet, refund "T1" -> ValueError."""
    with pytest.raises(ValueError):
        PointsLedger().refund("T1", 0)


def test_error_r15_lowercase_id_is_unknown():
    """error R15: purchase T1; "t1" was never returned -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 100, 0)
    with pytest.raises(ValueError):
        ledger.refund("t1", 0)


def test_error_r15_id_of_other_ledger():
    """error R15: T1 belongs to another ledger object -> ValueError."""
    first, second = PointsLedger(), PointsLedger()
    first.purchase("a", 100, 0)
    with pytest.raises(ValueError):
        second.refund("T1", 0)


def test_error_r15_redemption_cannot_be_refunded():
    """error R15: T1 purchase, T2 redemption; refund T2 -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 50, 0)
    with pytest.raises(ValueError):
        ledger.refund("T2", 0)


def test_error_r15_double_refund():
    """error R15: refund T1 twice -> second refund raises ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 100, 0)
    ledger.refund("T1", 0)
    with pytest.raises(ValueError):
        ledger.refund("T1", 0)


def test_combo_r15_r5_failed_refund_keeps_state():
    """combo R15 R5: 100 points, redeem 50 (T2); refund T2 fails; balance stays 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 50, 0)
    with pytest.raises(ValueError):
        ledger.refund("T2", 0)
    assert ledger.balance("a", 0) == 50


# --- Additional coverage (oracle review) ------------------------------------

def test_error_r2_redeem_member_not_str():
    """error R2: member 7 in redeem -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().redeem(7, 50, 0)


def test_error_r2_points_float():
    """error R2: points 50.0 is not an int -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().redeem("a", 50.0, 0)


def test_error_r3_whitespace_member_in_balance():
    """error R3: balance of a member consisting only of spaces -> ValueError."""
    with pytest.raises(ValueError):
        PointsLedger().balance("  ", 0)


def test_error_r3_negative_day_in_refund():
    """error R3: purchase T1 on day 0; refund T1 on day -1 -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 100, 0)
    with pytest.raises(ValueError):
        ledger.refund("T1", -1)


def test_combo_r4_r5_r11_failed_redeem_does_not_advance_clock():
    """combo R4 R5 R11: 100 points on day 0; redeem 75 on day 50 fails (R11) and records no day,
    so balance on day 10 is valid -> 100."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    with pytest.raises(ValueError):
        ledger.redeem("a", 75, 50)
    assert ledger.balance("a", 10) == 100


def test_combo_r4_r5_r15_failed_refund_does_not_advance_clock():
    """combo R4 R5 R15: T1 on day 0; refund "T9" on day 50 fails (R15) and records no day,
    so a purchase on day 10 succeeds -> T2."""
    ledger = PointsLedger()
    ledger.purchase("a", 100, 0)
    with pytest.raises(ValueError):
        ledger.refund("T9", 50)
    assert ledger.purchase("a", 100, 10) == "T2"


def test_combo_r12_r9_redeem_skips_expired_lot():
    """combo R12 R9: T1 day 0 -> 100 (valid 0..89); T2 day 50 (window 21..50, qs 0, basic)
    -> 100 (valid 50..139). Redeem 50 on day 95: only T2 is valid -> T2 50. Balance day 95: 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 50)
    ledger.redeem("a", 50, 95)
    assert ledger.balance("a", 95) == 50


def test_combo_r14_r12_clawback_spans_several_lots():
    """combo R14 R12: day 0: T1 10000 -> 100; T2 5000 (qs 10000, basic) -> 50; T3 10000
    (qs 15000, basic) -> 100; redeem 100 (T4) empties T1. Refund T1 on day 1: n = 100;
    T2 50 -> 0, then T3 100 -> 50. Balance 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 5000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 100, 0)
    ledger.refund("T1", 1)
    assert ledger.balance("a", 1) == 50


def test_combo_r14_r12_n_counts_only_this_lots_share():
    """combo R14 R12: day 0: T1, T2, T3 each 10000 -> 100 each (qs stays below 50000);
    redeem 150 (T4): T1 -> 0, T2 -> 50 (50 taken from T2). Refund T2 on day 1: T2's 50
    removed, n = 50; T1 is empty, T3 100 -> 50. Balance 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 150, 0)
    ledger.refund("T2", 1)
    assert ledger.balance("a", 1) == 50


# === Stage 2 (CHANGE_1): platinum tier, validity length by earning tier =====
# Validity lengths L: basic 90, silver 120, gold 180, platinum 365 (valid p .. p+L-1).
# Rates: basic 100, silver 125, gold 150, platinum 200.

def test_single_r7_platinum_threshold():
    """single R7: qs 400000 >= 400000 -> "platinum" (CHANGE_1)."""
    ledger = PointsLedger()
    ledger.purchase("a", 400000, 0)
    assert ledger.tier("a", 0) == "platinum"


def test_single_r7_just_below_platinum():
    """single R7: qs 399999 -> "gold" (CHANGE_1)."""
    ledger = PointsLedger()
    ledger.purchase("a", 399999, 0)
    assert ledger.tier("a", 0) == "gold"


def test_single_r7_platinum_window_end():
    """single R7: 400000 on day 0: day 29 (window 0..29) "platinum"; day 30 (window 1..30) "basic"."""
    ledger = PointsLedger()
    ledger.purchase("a", 400000, 0)
    assert ledger.tier("a", 29) == "platinum"
    assert ledger.tier("a", 30) == "basic"


def test_single_r8_platinum_rate():
    """single R8: 400000 (tier before: basic) -> 4000; 1999 as "platinum" (qs 400000):
    1999 * 200 // 10000 = 39; balance 4039."""
    ledger = PointsLedger()
    ledger.purchase("a", 400000, 0)
    ledger.purchase("a", 1999, 0)
    assert ledger.balance("a", 0) == 4039


def test_combo_r7_r8_platinum_crossed_on_same_day():
    """combo R7 R8: day 0: 300000 (qs 0, basic) -> 3000; 100000 (qs 300000, gold)
    -> 100000 * 150 // 10000 = 1500; 1000 (qs 400000, platinum) -> 1000 * 200 // 10000 = 20.
    Balance 4520, tier "platinum"."""
    ledger = PointsLedger()
    ledger.purchase("a", 300000, 0)
    ledger.purchase("a", 100000, 0)
    ledger.purchase("a", 1000, 0)
    assert ledger.balance("a", 0) == 4520
    assert ledger.tier("a", 0) == "platinum"


def test_single_r9_silver_lot_valid_120_days():
    """single R9: T1 50000 (basic) -> 500, valid 0..89; T2 10000 (earning tier silver) -> 125,
    valid 0..119. Balance day 90: 125; day 119: 125; day 120: 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.purchase("a", 10000, 0)
    assert ledger.balance("a", 90) == 125
    assert ledger.balance("a", 119) == 125
    assert ledger.balance("a", 120) == 0


def test_single_r9_gold_lot_valid_180_days():
    """single R9: T1 150000 (basic) -> 1500, valid 0..89; T2 10000 (gold) -> 150, valid 0..179.
    Balance day 90: 150; day 179: 150; day 180: 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 150000, 0)
    ledger.purchase("a", 10000, 0)
    assert ledger.balance("a", 90) == 150
    assert ledger.balance("a", 179) == 150
    assert ledger.balance("a", 180) == 0


def test_single_r9_platinum_lot_valid_365_days():
    """single R9: T1 400000 (basic) -> 4000, valid 0..89; T2 10000 (platinum) -> 200, valid 0..364.
    Balance day 364: 200; day 365: 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 400000, 0)
    ledger.purchase("a", 10000, 0)
    assert ledger.balance("a", 364) == 200
    assert ledger.balance("a", 365) == 0


def test_combo_r9_r7_r10_later_tier_drop_keeps_validity():
    """combo R9 R7 R10: T1 50000 -> 500 (0..89); T2 10000 silver -> 125 (0..119). Day 40: window
    11..40 has no purchase, so T3 10000 is earned as basic -> 100 (40..129).
    Balance day 119: 125 + 100 = 225; day 120: 100; day 130: 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 40)
    assert ledger.balance("a", 119) == 225
    assert ledger.balance("a", 120) == 100
    assert ledger.balance("a", 130) == 0


def test_combo_r9_r11_r6_silver_points_redeemable_after_day_90():
    """combo R9 R11 R6: T1 50000 -> 500 (0..89); T2 silver -> 125 (0..119). On day 100 only T2 is
    valid (125): redeem 100 succeeds -> T3; balance 25."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.purchase("a", 10000, 0)
    assert ledger.redeem("a", 100, 100) == "T3"
    assert ledger.balance("a", 100) == 25


def test_combo_r12_r9_redeem_order_by_purchase_day_not_expiry():
    """combo R12 R9: day 0: T1 150000 (basic) -> 1500 (0..89), T2 10000 (gold) -> 150 (0..179).
    Day 50: T3 10000 (window 21..50 empty, basic) -> 100 (50..139). Day 100: redeem 100 from the
    oldest valid lot by purchase day: T2 -> 50 (T3 stays 100, although it expires earlier).
    Balance day 100: 150; day 140 (T3 expired): 50; day 180: 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 150000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 50)
    ledger.redeem("a", 100, 100)
    assert ledger.balance("a", 100) == 150
    assert ledger.balance("a", 140) == 50
    assert ledger.balance("a", 180) == 0


def test_combo_r14_r9_clawback_from_lot_valid_by_its_tier():
    """combo R14 R9: T1 50000 -> 500 (0..89); T2 silver -> 125 (0..119); redeem 50 on day 10 (T3)
    from T1. Refund T1 on day 100 (T1 expired): 50 taken by redemptions are clawed back from the
    lots valid on day 100: T2 (silver) -> 75. Balance day 100: 75."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 50, 10)
    ledger.refund("T1", 100)
    assert ledger.balance("a", 100) == 75


def test_combo_r14_r12_r9_clawback_order_by_purchase_day_not_expiry():
    """combo R14 R12 R9: day 0: T1 150000 -> 1500 (0..89), T2 gold -> 150 (0..179); day 50: T3
    (basic) -> 100 (50..139); day 60: redeem 100 (T4) from T1 -> 1400. Refund T1 on day 95 (T1
    expired): clawback 100 from valid lots in purchase-day order: T2 -> 50, T3 stays 100.
    Balance day 95: 150; day 140 (T3 expired): 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 150000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 50)
    ledger.redeem("a", 100, 60)
    ledger.refund("T1", 95)
    assert ledger.balance("a", 95) == 150
    assert ledger.balance("a", 140) == 50


def test_combo_r9_r13_r8_refund_does_not_change_earning_tier_or_validity():
    """combo R9 R13 R8: T1 50000 -> 500; T2 10000 as silver -> 125 (0..119). Refund T1 on day 1
    (no redemptions): T1's points removed; T2 keeps 125 and its silver validity.
    Balance day 100: 125; day 120: 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 1)
    assert ledger.balance("a", 100) == 125
    assert ledger.balance("a", 120) == 0


# === Stage 3 (CHANGE_2): partial refunds ===================================
# k = E * F_after // A - E * F_before // A; m = min(k, remaining in own lot) if the lot is valid,
# else 0; clawback = min(k - m, n - c) from other valid lots in R12 order (capped at what they hold).

def test_combo_r13_r14_partial_refund_removes_proportional_points():
    """combo R13 R14: T1 10000 -> E = 100. Refund 2500: k = 100*2500//10000 - 0 = 25, taken from
    T1's own lot -> balance 75."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 0, 2500)
    assert ledger.balance("a", 0) == 75


def test_combo_r13_r14_partial_then_rest_with_none():
    """combo R13 R14: E = 100. Refund 2500 (k = 25) -> 75; refund None refunds the remaining 7500:
    k = 100*10000//10000 - 100*2500//10000 = 100 - 25 = 75 -> balance 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 0, 2500)
    ledger.refund("T1", 0)
    assert ledger.balance("a", 0) == 0


def test_combo_r13_r14_r7_explicit_full_amount():
    """combo R13 R14 R7: refund of the whole 10000 with an explicit amount: k = 100 -> balance 0;
    remaining amount 0 -> qs 0, tier "basic"."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 0, 10000)
    assert ledger.balance("a", 0) == 0
    assert ledger.tier("a", 0) == "basic"


def test_combo_r13_r7_partial_refund_lowers_qualifying_spend():
    """combo R13 R7: 60000 -> "silver"; refund 20000: remaining 40000 -> "basic"."""
    ledger = PointsLedger()
    ledger.purchase("a", 60000, 0)
    assert ledger.tier("a", 0) == "silver"
    ledger.refund("T1", 0, 20000)
    assert ledger.tier("a", 0) == "basic"


def test_combo_r13_r8_r14_r7_partial_refund_and_later_earning():
    """combo R13 R8 R14 R7: T1 60000 (basic) -> 600. Refund 10000: k = 600*10000//60000 = 100 ->
    T1 500. Remaining amount 50000 -> qs 50000, "silver": T2 10000 -> 125. Balance 625."""
    ledger = PointsLedger()
    ledger.purchase("a", 60000, 0)
    ledger.refund("T1", 0, 10000)
    ledger.purchase("a", 10000, 0)
    assert ledger.balance("a", 0) == 625


def test_combo_r14_r13_rounding_is_cumulative():
    """combo R14 R13: E = 100, A = 10000. Refund 50: k = 100*50//10000 - 0 = 0 -> balance 100.
    Refund 50 again: F_after = 100, k = 100*100//10000 - 0 = 1 -> balance 99."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 0, 50)
    assert ledger.balance("a", 0) == 100
    ledger.refund("T1", 0, 50)
    assert ledger.balance("a", 0) == 99


def test_combo_r14_r12_partial_refund_then_clawback():
    """combo R14 R12: day 0: T1 -> 100, T2 (qs 10000, basic) -> 100; redeem 50 (T3) from T1 -> 50
    (n = 50). Refund T1 5000 on day 1: k = 50, m = min(50, 50) = 50 -> T1 0, clawback
    min(0, 50) = 0 -> balance 100. Refund T1 None on day 2: k = 100 - 50 = 50, m = 0,
    clawback min(50, 50 - 0) = 50 from T2 -> 50. Balance 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 50, 0)
    ledger.refund("T1", 1, 5000)
    assert ledger.balance("a", 1) == 100
    ledger.refund("T1", 2)
    assert ledger.balance("a", 2) == 50


def test_combo_r14_r9_partial_refunds_of_expired_lot():
    """combo R14 R9: T1 d0 -> 100 (0..89); redeem 50 on day 10 (T2) -> T1 50 (n = 50); T3 on day 50
    (basic) -> 100 (50..139). Refund T1 5000 on day 95: k = 50, T1 expired so m = 0, clawback
    min(50, 50) = 50 from T3 -> 50. Refund T1 None on day 96: k = 50, m = 0,
    clawback min(50, 50 - 50) = 0. Balance 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 50, 10)
    ledger.purchase("a", 10000, 50)
    ledger.refund("T1", 95, 5000)
    assert ledger.balance("a", 95) == 50
    ledger.refund("T1", 96)
    assert ledger.balance("a", 96) == 50


def test_combo_r14_r9_clawback_amount_counts_in_full_when_lots_are_short():
    """combo R14 R9: T1 d0 -> 100 (0..89); redeem 50 on day 10 (T2) -> n = 50. T3 1000 on day 50
    (basic) -> 10 (50..139). Refund T1 2500 on day 95: k = 25, m = 0 (expired), clawback
    min(25, 50) = 25 but T3 holds only 10 -> T3 0, c = 25. T4 10000 on day 95 (window 66..95:
    qs 0, basic) -> 100 (95..184). Refund T1 None on day 96: k = 100 - 25 = 75, m = 0,
    clawback min(75, 50 - 25) = 25 from T4 -> 75. Balance 75."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 50, 10)
    ledger.purchase("a", 1000, 50)
    ledger.refund("T1", 95, 2500)
    assert ledger.balance("a", 95) == 0
    ledger.purchase("a", 10000, 95)
    ledger.refund("T1", 96)
    assert ledger.balance("a", 96) == 75


def test_combo_r13_r9_r14_partial_refund_keeps_other_lots_validity():
    """combo R13 R9 R14: T1 50000 -> 500; T2 10000 as silver -> 125 (0..119). Refund T1 25000 on
    day 1: k = 500*25000//50000 = 250 -> T1 250. Day 100: T1 expired, T2 still valid -> 125."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 1, 25000)
    assert ledger.balance("a", 1) == 375
    assert ledger.balance("a", 100) == 125


def test_combo_r13_r6_partial_refund_uses_no_id():
    """combo R13 R6: purchase T1, partial refund 100, next purchase is T2."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 0, 100)
    assert ledger.purchase("a", 100, 0) == "T2"


def test_error_r15_refund_more_than_remaining():
    """error R15: 10000, refund 2500, then refund 8000 > remaining 7500 -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 0, 2500)
    with pytest.raises(ValueError):
        ledger.refund("T1", 0, 8000)


def test_combo_r15_r5_r14_failed_over_refund_changes_nothing():
    """combo R15 R5 R14: refund 2500 -> balance 75; refund 8000 fails; balance 75 and the
    remaining 7500 can still be refunded exactly -> balance 0."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 0, 2500)
    with pytest.raises(ValueError):
        ledger.refund("T1", 0, 8000)
    assert ledger.balance("a", 0) == 75
    ledger.refund("T1", 0, 7500)
    assert ledger.balance("a", 0) == 0


def test_error_r15_refund_after_fully_refunded_in_parts():
    """error R15: refunds 4000 and 6000 leave remaining 0; refund 1 -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 0, 4000)
    ledger.refund("T1", 0, 6000)
    with pytest.raises(ValueError):
        ledger.refund("T1", 0, 1)


def test_error_r15_none_refund_after_none_refund():
    """error R15: refund 5000, refund None (remaining 5000), refund None again (remaining 0)
    -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.refund("T1", 0, 5000)
    ledger.refund("T1", 0)
    with pytest.raises(ValueError):
        ledger.refund("T1", 0)


def test_error_r2_refund_amount_bool():
    """error R2: amount_cents True is a bool -> TypeError."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    with pytest.raises(TypeError):
        ledger.refund("T1", 0, True)


def test_error_r2_refund_amount_float():
    """error R2: amount_cents 100.0 is not an int -> TypeError."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    with pytest.raises(TypeError):
        ledger.refund("T1", 0, 100.0)


def test_error_r3_refund_amount_zero():
    """error R3: amount_cents 0 < 1 -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    with pytest.raises(ValueError):
        ledger.refund("T1", 0, 0)


def test_error_r3_refund_amount_negative():
    """error R3: amount_cents -5 < 1 -> ValueError."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    with pytest.raises(ValueError):
        ledger.refund("T1", 0, -5)


def test_error_r5_r2_r15_type_error_wins_for_amount():
    """error R5 R2 R15: unknown id "T99" (R15) and bool amount (R2) -> TypeError."""
    with pytest.raises(TypeError):
        PointsLedger().refund("T99", 0, True)


def test_combo_r14_r12_own_lot_short_then_clawback_in_one_refund():
    """combo R14 R12: day 0: T1 -> 100, T2 (qs 10000, basic) -> 100; redeem 50 (T3) from T1 -> 50
    (n = 50). Refund T1 7500 on day 1: k = 100*7500//10000 = 75, m = min(75, 50) = 50 -> T1 0,
    clawback min(75 - 50, 50 - 0) = 25 from T2 -> 75; balance 75. Refund T1 None on day 2:
    k = 100 - 75 = 25, m = 0, clawback min(25, 50 - 25) = 25 from T2 -> 50; balance 50."""
    ledger = PointsLedger()
    ledger.purchase("a", 10000, 0)
    ledger.purchase("a", 10000, 0)
    ledger.redeem("a", 50, 0)
    ledger.refund("T1", 1, 7500)
    assert ledger.balance("a", 1) == 75
    ledger.refund("T1", 2)
    assert ledger.balance("a", 2) == 50


def test_combo_r14_r8_partial_refund_of_silver_lot_rounds_down():
    """combo R14 R8: T1 50000 (basic) -> 500; T2 3333 as silver -> 3333*125//10000 = 41.
    Refund T2 1000: k = 41*1000//3333 = 12 (3333*12 = 39996 <= 41000 < 43329) -> T2 29;
    balance 529. Refund T2 None: k = 41 - 12 = 29 -> T2 0; balance 500."""
    ledger = PointsLedger()
    ledger.purchase("a", 50000, 0)
    ledger.purchase("a", 3333, 0)
    ledger.refund("T2", 0, 1000)
    assert ledger.balance("a", 0) == 529
    ledger.refund("T2", 0)
    assert ledger.balance("a", 0) == 500
