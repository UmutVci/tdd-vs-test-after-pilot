"""Independent evaluation tests for evaluate (never shown to the agents).

Test names follow test_<category>_r<i>[_r<j>...]_<desc>; the docstring starts with the
same category and rule ids, followed by the derivation of the expected result from
tasks/sheet/SPEC.md. Categories: error (the call must raise TypeError or ValueError),
single (one rule), combo (interaction of rules). Error *values* such as "#PARSE" are
ordinary results and appear in single and combo tests. Every test compares the complete
result dict (R3).

The module under test is loaded from the path in TASK_MODULE_PATH (set by
scripts/evaluate.py; default ./src/sheet.py).
"""
import collections
import importlib.util
import os
import sys

import pytest

_MODULE_PATH = os.environ.get("TASK_MODULE_PATH") or os.path.join("src", "sheet.py")
sys.path.insert(0, os.path.dirname(os.path.abspath(_MODULE_PATH)))
_spec = importlib.util.spec_from_file_location("sheet_under_test", _MODULE_PATH)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
evaluate = _module.evaluate


def _one(text):
    """Value of a single cell A1 with the given text."""
    return evaluate({"A1": text})["A1"]


# --- R1: input types --------------------------------------------------------

def test_error_r1_input_not_dict():
    """error R1: a list of pairs is not a dict -> TypeError."""
    with pytest.raises(TypeError):
        evaluate([("A1", "1")])


def test_error_r1_key_not_str():
    """error R1: key 1 is not a str -> TypeError."""
    with pytest.raises(TypeError):
        evaluate({1: "1"})


def test_error_r1_value_not_str():
    """error R1: value 1 is not a str -> TypeError."""
    with pytest.raises(TypeError):
        evaluate({"A1": 1})


def test_error_r1_r2_type_error_wins():
    """error R1 R2: key "a1" is not a valid address (R2) and value 1 is not a str (R1) -> TypeError."""
    with pytest.raises(TypeError):
        evaluate({"a1": 1})


def test_single_r1_dict_subclass_accepted():
    """single R1: an OrderedDict is accepted; "5" -> 5."""
    assert evaluate(collections.OrderedDict([("A1", "5")])) == {"A1": 5}


# --- R2: addresses ----------------------------------------------------------

def test_error_r2_lowercase_key():
    """error R2: "a1" (lowercase letter) -> ValueError."""
    with pytest.raises(ValueError):
        evaluate({"a1": "1"})


def test_error_r2_row_zero():
    """error R2: row 0 is not in 1..99 -> ValueError."""
    with pytest.raises(ValueError):
        evaluate({"A0": "1"})


def test_error_r2_row_100():
    """error R2: row 100 is not in 1..99 -> ValueError."""
    with pytest.raises(ValueError):
        evaluate({"A100": "1"})


def test_error_r2_row_leading_zero():
    """error R2: "A01" has a leading zero -> ValueError."""
    with pytest.raises(ValueError):
        evaluate({"A01": "1"})


def test_error_r2_two_letters():
    """error R2: "AA1" has two letters -> ValueError."""
    with pytest.raises(ValueError):
        evaluate({"AA1": "1"})


def test_error_r2_empty_key():
    """error R2: "" is not an address -> ValueError."""
    with pytest.raises(ValueError):
        evaluate({"": "1"})


def test_error_r2_one_invalid_key_among_valid():
    """error R2: "B2" is valid, "B0" is not -> ValueError for the whole call."""
    with pytest.raises(ValueError):
        evaluate({"B2": "1", "B0": "2"})


def test_single_r2_z99_is_valid():
    """single R2: "Z99" is valid; "7" -> 7."""
    assert evaluate({"Z99": "7"}) == {"Z99": 7}


# --- R3: result -------------------------------------------------------------

def test_single_r3_empty_input():
    """single R3: no cells -> empty result."""
    assert evaluate({}) == {}


def test_combo_r3_r7_new_dict_and_input_unchanged():
    """combo R3 R7: A1 "=B1" with B1 "2" -> both 2; the input is not modified and not returned."""
    cells = {"A1": "=B1", "B1": "2"}
    result = evaluate(cells)
    assert result == {"A1": 2, "B1": 2}
    assert cells == {"A1": "=B1", "B1": "2"}
    assert result is not cells


def test_combo_r3_r7_referenced_absent_cell_not_in_result():
    """combo R3 R7: "=C5" where C5 is not a key: C5 is empty (0); the result has only A1."""
    assert evaluate({"A1": "=C5"}) == {"A1": 0}


# --- R4: cell content -------------------------------------------------------

def test_single_r4_empty_text():
    """single R4: "" is empty -> 0."""
    assert _one("") == 0


def test_single_r4_spaces_only():
    """single R4: "   " is empty after removing spaces -> 0."""
    assert _one("   ") == 0


def test_single_r4_integer_with_spaces():
    """single R4: "  42 " -> 42."""
    assert _one("  42 ") == 42


def test_single_r4_negative_integer():
    """single R4: "-17" -> -17."""
    assert _one("-17") == -17


def test_single_r4_leading_zeros():
    """single R4: "007" -> 7."""
    assert _one("007") == 7


def test_single_r4_minus_zero():
    """single R4: "-0" -> 0."""
    assert _one("-0") == 0


def test_single_r4_plus_sign_invalid():
    """single R4: "+5" is not an integer (only "-" allowed) -> "#PARSE"."""
    assert _one("+5") == "#PARSE"


def test_single_r4_decimal_invalid():
    """single R4: "1.5" -> "#PARSE"."""
    assert _one("1.5") == "#PARSE"


def test_single_r4_text_invalid():
    """single R4: "hello" -> "#PARSE"."""
    assert _one("hello") == "#PARSE"


def test_single_r4_tab_is_not_a_space():
    """single R4: "\\t5": a tab is not removed -> "#PARSE"."""
    assert _one("\t5") == "#PARSE"


def test_single_r4_underscore_invalid():
    """single R4: "1_000" contains "_" -> "#PARSE"."""
    assert _one("1_000") == "#PARSE"


def test_single_r4_error_text_invalid():
    """single R4: the text "#REF" is not an integer or formula -> "#PARSE"."""
    assert _one("#REF") == "#PARSE"


def test_single_r4_space_after_minus_invalid():
    """single R4: "- 3": "-" must be followed by digits -> "#PARSE"."""
    assert _one("- 3") == "#PARSE"


# --- R5: formula syntax -----------------------------------------------------

def test_single_r5_literal():
    """single R5: "=42" -> 42."""
    assert _one("=42") == 42


def test_combo_r5_r4_spaces_around_parts():
    """combo R5 R4: "= 1 +  2 ": trailing space removed (R4), spaces before/between parts -> 3."""
    assert _one("= 1 +  2 ") == 3


def test_single_r5_leading_zero_literal():
    """single R5: "=007+1": literal 007 is 7 -> 8."""
    assert _one("=007+1") == 8


def test_single_r5_empty_expression():
    """single R5: "=" -> "#PARSE"."""
    assert _one("=") == "#PARSE"


def test_single_r5_unary_plus():
    """single R5: "=+1" -> "#PARSE"."""
    assert _one("=+1") == "#PARSE"


def test_single_r5_space_inside_literal():
    """single R5: "=1 2" -> "#PARSE"."""
    assert _one("=1 2") == "#PARSE"


def test_single_r5_space_inside_reference():
    """single R5: "=B 1" -> "#PARSE"."""
    assert _one("=B 1") == "#PARSE"


def test_single_r5_lowercase_reference():
    """single R5: "=b1" -> "#PARSE"."""
    assert _one("=b1") == "#PARSE"


def test_single_r5_two_letter_reference():
    """single R5: "=AA1" does not form a reference -> "#PARSE"."""
    assert _one("=AA1") == "#PARSE"


def test_single_r5_unknown_function():
    """single R5: "=AVG(B1:B2)" -> "#PARSE"."""
    assert _one("=AVG(B1:B2)") == "#PARSE"


def test_single_r5_tab_inside_formula():
    """single R5: "=1\\t+2": a tab is not described -> "#PARSE"."""
    assert _one("=1\t+2") == "#PARSE"


def test_single_r5_unbalanced_parenthesis():
    """single R5: "=(1+2" -> "#PARSE"."""
    assert _one("=(1+2") == "#PARSE"


def test_single_r5_trailing_operator():
    """single R5: "=1+" -> "#PARSE"."""
    assert _one("=1+") == "#PARSE"


# --- R6: arithmetic ---------------------------------------------------------

def test_single_r6_multiplication_before_addition():
    """single R6: "=2+3*4" = 2 + 12 = 14."""
    assert _one("=2+3*4") == 14


def test_single_r6_subtraction_left_to_right():
    """single R6: "=10-4-3" = (10-4)-3 = 3."""
    assert _one("=10-4-3") == 3


def test_single_r6_division_left_to_right():
    """single R6: "=100/10/5" = (100/10)/5 = 2."""
    assert _one("=100/10/5") == 2


def test_single_r6_division_then_multiplication():
    """single R6: "=7/2*2" = (7/2)*2 = 3*2 = 6."""
    assert _one("=7/2*2") == 6


def test_single_r6_parentheses():
    """single R6: "=(2+3)*4" = 20."""
    assert _one("=(2+3)*4") == 20


def test_single_r6_truncates_positive():
    """single R6: "=7/2" = 3."""
    assert _one("=7/2") == 3


def test_single_r6_truncates_negative_dividend():
    """single R6: "=-7/2" = (-7)/2 = -3 (toward zero)."""
    assert _one("=-7/2") == -3


def test_single_r6_truncates_negative_divisor():
    """single R6: "=7/-2" = 7/(-2) = -3 (toward zero)."""
    assert _one("=7/-2") == -3


def test_single_r6_truncation_then_multiplication():
    """single R6: "=-7/2*2" = ((-7)/2)*2 = -3*2 = -6."""
    assert _one("=-7/2*2") == -6


def test_single_r6_unary_minus_before_addition():
    """single R6: "=-2+3" = (-2)+3 = 1."""
    assert _one("=-2+3") == 1


def test_single_r6_double_unary_minus():
    """single R6: "=--3" = -(-3) = 3."""
    assert _one("=--3") == 3


def test_single_r6_unary_minus_after_binary_minus():
    """single R6: "=2--3" = 2 - (-3) = 5."""
    assert _one("=2--3") == 5


def test_single_r6_unary_minus_after_times():
    """single R6: "=2*-3" = 2 * (-3) = -6."""
    assert _one("=2*-3") == -6


def test_single_r6_unary_minus_before_parenthesis():
    """single R6: "=-(-3)" = 3."""
    assert _one("=-(-3)") == 3


# --- R7: references ---------------------------------------------------------

def test_single_r7_reference_value():
    """single R7: A1 "=B1", B1 "5" -> A1 5."""
    assert evaluate({"A1": "=B1", "B1": "5"}) == {"A1": 5, "B1": 5}


def test_combo_r7_r4_reference_to_absent_cell():
    """combo R7 R4: B1 is not a key (empty, 0): "=B1*2+1" = 1."""
    assert evaluate({"A1": "=B1*2+1"}) == {"A1": 1}


def test_single_r7_invalid_reference_row_zero():
    """single R7: "=A0" -> "#REF"."""
    assert evaluate({"A1": "=A0"}) == {"A1": "#REF"}


def test_single_r7_invalid_reference_row_100():
    """single R7: "=B100" -> "#REF"."""
    assert evaluate({"A1": "=B100"}) == {"A1": "#REF"}


def test_single_r7_invalid_reference_leading_zero():
    """single R7: "=B01" -> "#REF"."""
    assert evaluate({"A1": "=B01"}) == {"A1": "#REF"}


def test_combo_r7_r4_reference_to_present_empty_cell():
    """combo R7 R4: B1 "  " is empty (0); A1 "=B1+1" = 1."""
    assert evaluate({"A1": "=B1+1", "B1": "  "}) == {"A1": 1, "B1": 0}


def test_combo_r7_r6_chain_of_references():
    """combo R7 R6: C1 3; B1 "=C1*2" = 6; A1 "=B1+1" = 7."""
    assert evaluate({"A1": "=B1+1", "B1": "=C1*2", "C1": "3"}) == {"A1": 7, "B1": 6, "C1": 3}


# --- R8: ranges -------------------------------------------------------------

_GRID = {"A1": "1", "A2": "2", "B1": "10", "B2": "20", "C1": "100"}


def test_combo_r8_r9_rectangle():
    """combo R8 R9: A1:B2 = {A1, A2, B1, B2}; C1 is outside: SUM = 1+2+10+20 = 33."""
    cells = dict(_GRID, D1="=SUM(A1:B2)")
    assert evaluate(cells) == {"A1": 1, "A2": 2, "B1": 10, "B2": 20, "C1": 100, "D1": 33}


def test_combo_r8_r9_reversed_corners():
    """combo R8 R9: B2:A1 is the same range as A1:B2 -> 33."""
    cells = dict(_GRID, D1="=SUM(B2:A1)")
    assert evaluate(cells)["D1"] == 33


def test_combo_r8_r9_mixed_corners():
    """combo R8 R9: A2:B1 covers columns A..B and rows 1..2 -> 33."""
    cells = dict(_GRID, D1="=SUM(A2:B1)")
    assert evaluate(cells)["D1"] == 33


def test_combo_r8_r9_one_cell_range():
    """combo R8 R9: A1:A1 contains only A1 (5) -> 5."""
    assert evaluate({"A1": "5", "B1": "=SUM(A1:A1)"}) == {"A1": 5, "B1": 5}


def test_single_r8_range_outside_function():
    """single R8: "=B1:B2" (range not as a function argument) -> "#PARSE"."""
    assert evaluate({"A1": "=B1:B2"}) == {"A1": "#PARSE"}


def test_combo_r8_r5_space_around_colon():
    """combo R8 R5: "=SUM(B1 :B2)": no spaces around ":" -> "#PARSE"."""
    assert evaluate({"A1": "=SUM(B1 :B2)"}) == {"A1": "#PARSE"}


def test_combo_r8_r9_invalid_corner():
    """combo R8 R9: A1:A100 has an invalid corner -> "#REF"."""
    assert evaluate({"A1": "1", "B1": "=SUM(A1:A100)"}) == {"A1": 1, "B1": "#REF"}


def test_combo_r8_r10_r11_invalid_corner_range_has_no_cells():
    """combo R8 R10 R11: A5 "=SUM(A1:A100)": the range contains no cells and A5 depends on
    neither corner, so A5 is not on a cycle -> step 3 "#REF"."""
    assert evaluate({"A5": "=SUM(A1:A100)"}) == {"A5": "#REF"}


def test_combo_r8_r10_r11_invalid_corner_does_not_depend_on_valid_corner():
    """combo R8 R10 R11: A1 "=SUM(A1:A100)": A1 does not depend on corner A1 -> not on a
    cycle -> "#REF"."""
    assert evaluate({"A1": "=SUM(A1:A100)"}) == {"A1": "#REF"}


# --- R9: functions ----------------------------------------------------------

def test_single_r9_min():
    """single R9: MIN of 5, -3, 8 -> -3."""
    assert evaluate({"A1": "5", "A2": "-3", "A3": "8", "B1": "=MIN(A1:A3)"})["B1"] == -3


def test_single_r9_max():
    """single R9: MAX of 5, -3, 8 -> 8."""
    assert evaluate({"A1": "5", "A2": "-3", "A3": "8", "B1": "=MAX(A1:A3)"})["B1"] == 8


def test_combo_r9_r4_min_ignores_absent_cell():
    """combo R9 R4: A2 is not a key (empty): MIN of 5, 8 -> 5."""
    assert evaluate({"A1": "5", "A3": "8", "B1": "=MIN(A1:A3)"}) == {"A1": 5, "A3": 8, "B1": 5}


def test_combo_r9_r4_min_ignores_present_empty_cell():
    """combo R9 R4: A2 "  " is empty (value 0) and ignored: MIN of 5 -> 5."""
    assert evaluate({"A1": "5", "A2": "  ", "B1": "=MIN(A1:A2)"}) == {"A1": 5, "A2": 0, "B1": 5}


def test_combo_r9_r4_max_with_empty_cells_and_negative_values():
    """combo R9 R4: A1 -5, A2 "" (empty), A3 absent: MAX of -5 -> -5 (empty cells are not 0 here)."""
    assert evaluate({"A1": "-5", "A2": "", "B1": "=MAX(A1:A3)"}) == {"A1": -5, "A2": 0, "B1": -5}


def test_single_r9_empty_range_returns_zero():
    """single R9: no non-empty cell in A1:A3 -> MIN 0."""
    assert evaluate({"B1": "=MIN(A1:A3)"}) == {"B1": 0}


def test_single_r9_sum_ignores_nothing_but_empty():
    """single R9: SUM of -5 and 3 with A2 absent -> -2."""
    assert evaluate({"A1": "-5", "A3": "3", "B1": "=SUM(A1:A3)"})["B1"] == -2


def test_combo_r9_r4_r7_formula_with_value_zero_is_not_empty():
    """combo R9 R4 R7: A1 "=C1" (C1 absent) = 0 but A1 is not empty by its text;
    MIN of 0 and 5 -> 0."""
    assert evaluate({"A1": "=C1", "A2": "5", "B1": "=MIN(A1:A2)"}) == {"A1": 0, "A2": 5, "B1": 0}


def test_combo_r9_r5_spaces_in_function_call():
    """combo R9 R5: "=SUM ( A1:A2 )": spaces before "(" and around the argument -> 1+2 = 3."""
    assert evaluate({"A1": "1", "A2": "2", "B1": "=SUM ( A1:A2 )"})["B1"] == 3


def test_combo_r9_r5_lowercase_function_name():
    """combo R9 R5: "=sum(A1:A2)" -> "#PARSE"."""
    assert evaluate({"A1": "1", "B1": "=sum(A1:A2)"})["B1"] == "#PARSE"


def test_single_r9_argument_not_a_range():
    """single R9: "=SUM(A1)" (single reference, not a range) -> "#PARSE"."""
    assert evaluate({"A1": "1", "B1": "=SUM(A1)"})["B1"] == "#PARSE"


def test_single_r9_parenthesized_range():
    """single R9: "=SUM((A1:A2))" -> "#PARSE"."""
    assert evaluate({"A1": "1", "B1": "=SUM((A1:A2))"})["B1"] == "#PARSE"


def test_combo_r9_r5_two_arguments():
    """combo R9 R5: "=SUM(A1:A2,A3:A4)": "," is not described -> "#PARSE"."""
    assert evaluate({"A1": "1", "B1": "=SUM(A1:A2,A3:A4)"})["B1"] == "#PARSE"


def test_single_r9_no_argument():
    """single R9: "=SUM()" -> "#PARSE"."""
    assert evaluate({"B1": "=SUM()"}) == {"B1": "#PARSE"}


def test_combo_r9_r6_function_inside_expression():
    """combo R9 R6: A1 4, A2 6: "=-SUM(A1:A2)/3" = (-10)/3 = -3 (toward zero)."""
    assert evaluate({"A1": "4", "A2": "6", "B1": "=-SUM(A1:A2)/3"})["B1"] == -3


# --- R10: dependencies and cycles -------------------------------------------

def test_combo_r10_r11_self_reference():
    """combo R10 R11: A1 "=A1" is on a cycle -> "#CYCLE"."""
    assert evaluate({"A1": "=A1"}) == {"A1": "#CYCLE"}


def test_combo_r10_r11_two_cell_cycle():
    """combo R10 R11: A1 -> B1 -> A1: both on a cycle -> "#CYCLE"."""
    assert evaluate({"A1": "=B1", "B1": "=A1"}) == {"A1": "#CYCLE", "B1": "#CYCLE"}


def test_combo_r10_r11_three_cell_cycle_and_unrelated_cell():
    """combo R10 R11: A1 -> B1 -> C1 -> A1 are on a cycle; D1 "=1" is not -> 1."""
    result = evaluate({"A1": "=B1", "B1": "=C1", "C1": "=A1", "D1": "=1"})
    assert result == {"A1": "#CYCLE", "B1": "#CYCLE", "C1": "#CYCLE", "D1": 1}


def test_combo_r10_r8_r9_r11_range_contains_own_cell():
    """combo R10 R8 R9 R11: A2 "=SUM(A1:A3)" depends on A2 itself -> "#CYCLE"; A1 1."""
    assert evaluate({"A1": "1", "A2": "=SUM(A1:A3)"}) == {"A1": 1, "A2": "#CYCLE"}


def test_combo_r10_r8_r9_r11_reversed_range_contains_own_cell():
    """combo R10 R8 R9 R11: B2 "=SUM(C3:A1)" covers A..C, 1..3, including B2 -> "#CYCLE"."""
    assert evaluate({"B2": "=SUM(C3:A1)"}) == {"B2": "#CYCLE"}


def test_combo_r10_r11_cell_depending_on_cycle():
    """combo R10 R11: A1, B1 on a cycle; C1 "=A1+1" is not on it but depends directly on A1
    ("#CYCLE") -> step 4 "#CYCLE"."""
    result = evaluate({"A1": "=B1", "B1": "=A1", "C1": "=A1+1"})
    assert result == {"A1": "#CYCLE", "B1": "#CYCLE", "C1": "#CYCLE"}


def test_combo_r10_r11_r7_cycle_before_ref():
    """combo R10 R11 R7: A1 "=A1+Z0": on a cycle (step 2) before invalid reference (step 3) -> "#CYCLE"."""
    assert evaluate({"A1": "=A1+Z0"}) == {"A1": "#CYCLE"}


def test_combo_r10_r11_r5_syntax_error_breaks_cycle():
    """combo R10 R11 R5: B1 "=A1+" is "#PARSE" and depends on no cell, so there is no cycle;
    A1 "=B1" depends on B1 -> step 4 "#PARSE"."""
    assert evaluate({"A1": "=B1", "B1": "=A1+"}) == {"A1": "#PARSE", "B1": "#PARSE"}


def test_combo_r10_r9_r11_wrong_function_argument_breaks_cycle():
    """combo R10 R9 R11: A1 "=SUM(B1)" is "#PARSE" (R9) and depends on no cell; B1 "=A1"
    -> step 4 "#PARSE"."""
    assert evaluate({"A1": "=SUM(B1)", "B1": "=A1"}) == {"A1": "#PARSE", "B1": "#PARSE"}


# --- R11: error precedence --------------------------------------------------

def test_combo_r11_r7_r12_ref_before_div0():
    """combo R11 R7 R12: "=Z0+1/0": invalid reference (step 3) before division by zero (step 5) -> "#REF"."""
    assert evaluate({"A1": "=Z0+1/0"}) == {"A1": "#REF"}


def test_combo_r11_r4_dependency_error_before_own_div0():
    """combo R11 R4: A1 "x" is "#PARSE"; B1 "=A1/0" depends on it -> step 4 "#PARSE" before step 5."""
    assert evaluate({"A1": "x", "B1": "=A1/0"}) == {"A1": "#PARSE", "B1": "#PARSE"}


def test_combo_r11_r7_r4_own_ref_before_dependency_error():
    """combo R11 R7 R4: B1 "=A1+Z0" with A1 "#PARSE": step 3 "#REF" comes before step 4."""
    assert evaluate({"A1": "x", "B1": "=A1+Z0"}) == {"A1": "#PARSE", "B1": "#REF"}


def test_combo_r11_r9_r10_order_cycle_first():
    """combo R11 R9 R10: A1 "=A1" "#CYCLE", B1 "x" "#PARSE"; C1 "=SUM(A1:B1)" is not on a cycle
    and depends on both -> "#CYCLE" (first in the order)."""
    result = evaluate({"A1": "=A1", "B1": "x", "C1": "=SUM(A1:B1)"})
    assert result == {"A1": "#CYCLE", "B1": "#PARSE", "C1": "#CYCLE"}


def test_combo_r11_r7_r4_order_parse_before_ref():
    """combo R11 R7 R4: A1 "#PARSE", B1 "=Z0" "#REF"; C1 "=B1+A1" -> "#PARSE" (before "#REF")."""
    result = evaluate({"A1": "x", "B1": "=Z0", "C1": "=B1+A1"})
    assert result == {"A1": "#PARSE", "B1": "#REF", "C1": "#PARSE"}


def test_combo_r11_r7_order_ref_before_div0():
    """combo R11 R7: A1 "=1/0" "#DIV0", B1 "=Z0" "#REF"; C1 "=A1+B1" -> "#REF" (before "#DIV0")."""
    result = evaluate({"A1": "=1/0", "B1": "=Z0", "C1": "=A1+B1"})
    assert result == {"A1": "#DIV0", "B1": "#REF", "C1": "#REF"}


def test_combo_r11_r7_div0_propagates():
    """combo R11 R7: A1 "=1/0" "#DIV0"; B1 "=A1+1" -> "#DIV0"."""
    assert evaluate({"A1": "=1/0", "B1": "=A1+1"}) == {"A1": "#DIV0", "B1": "#DIV0"}


def test_combo_r11_r7_r4_only_direct_dependencies_count():
    """combo R11 R7 R4: C1 "x" "#PARSE"; B1 "=Z0+C1": step 3 "#REF"; A1 "=B1" depends directly
    only on B1 -> "#REF" (C1's "#PARSE" is not a direct dependency of A1)."""
    result = evaluate({"A1": "=B1", "B1": "=Z0+C1", "C1": "x"})
    assert result == {"A1": "#REF", "B1": "#REF", "C1": "#PARSE"}


def test_combo_r11_r9_r4_error_in_range_propagates():
    """combo R11 R9 R4: A2 "x" "#PARSE" is in A1:A2 -> MAX cell "#PARSE"."""
    assert evaluate({"A1": "5", "A2": "x", "B1": "=MAX(A1:A2)"}) == {"A1": 5, "A2": "#PARSE", "B1": "#PARSE"}


def test_combo_r11_r7_division_by_referenced_zero():
    """combo R11 R7: A1 0; B1 "=10/A1" -> "#DIV0"."""
    assert evaluate({"A1": "0", "B1": "=10/A1"}) == {"A1": 0, "B1": "#DIV0"}


def test_combo_r11_r4_r7_division_by_absent_cell():
    """combo R11 R4 R7: A1 is not a key (0); B1 "=10/A1" -> "#DIV0"."""
    assert evaluate({"B1": "=10/A1"}) == {"B1": "#DIV0"}


def test_combo_r11_r8_r4_invalid_corner_before_dependency_error():
    """combo R11 R8 R4: B1 "=A1+SUM(A1:A100)" with A1 "#PARSE": invalid corner (step 3) -> "#REF"."""
    assert evaluate({"A1": "x", "B1": "=A1+SUM(A1:A100)"}) == {"A1": "#PARSE", "B1": "#REF"}


# --- R12: all parts are evaluated -------------------------------------------

def test_single_r12_zero_times_division_by_zero():
    """single R12: "=0*(1/0)" -> "#DIV0"."""
    assert _one("=0*(1/0)") == "#DIV0"


def test_combo_r12_r6_division_by_zero_in_later_part():
    """combo R12 R6: "=1+0*(5/(2-2))": 2-2 = 0, 5/0 -> "#DIV0"."""
    assert _one("=1+0*(5/(2-2))") == "#DIV0"


# --- R13: no limits ---------------------------------------------------------

def test_combo_r13_r4_big_integer_cell():
    """combo R13 R4: a 30-digit integer cell keeps its exact value."""
    assert _one("123456789012345678901234567890") == 123456789012345678901234567890


def test_single_r13_big_multiplication():
    """single R13: (10**20 - 1)**2 = 10**40 - 2*10**20 + 1
    = 9999999999999999999800000000000000000001."""
    assert _one("=99999999999999999999*99999999999999999999") == 9999999999999999999800000000000000000001


def test_combo_r13_r6_big_truncating_division():
    """combo R13 R6: -100000000000000000003/2 = -50000000000000000001.5, toward zero
    -> -50000000000000000001 (floor would give ...002; float division would lose the 3)."""
    assert _one("=-100000000000000000003/2") == -50000000000000000001


# --- Additional coverage (oracle review) ------------------------------------

def test_combo_r13_r6_big_division_by_one_is_exact():
    """combo R13 R6: "=99999999999999999999/1" = 99999999999999999999 (exact, no float rounding)."""
    assert _one("=99999999999999999999/1") == 99999999999999999999


def test_combo_r4_r5_spaces_before_equals_sign():
    """combo R4 R5: "  =1+1": leading spaces removed (R4), then a formula -> 2."""
    assert _one("  =1+1") == 2


def test_combo_r5_r6_space_after_unary_minus_in_formula():
    """combo R5 R6: "=- 3": spaces may appear between unary minus and its operand -> -3."""
    assert _one("=- 3") == -3


def test_single_r4_non_ascii_digit_cell():
    """single R4: "\\u0663" (Arabic-Indic digit three) is not a digit 0-9 -> "#PARSE"."""
    assert _one("٣") == "#PARSE"


def test_single_r5_non_ascii_digit_in_formula():
    """single R5: "=\\u0661+1": the Arabic-Indic digit one is not described -> "#PARSE"."""
    assert _one("=١+1") == "#PARSE"


def test_single_r4_trailing_newline():
    """single R4: "5\\n": a newline is not a space and is not removed -> "#PARSE"."""
    assert _one("5\n") == "#PARSE"


def test_combo_r10_r11_r8_cycle_before_invalid_corner():
    """combo R10 R11 R8: A1 "=B1+SUM(A1:A100)" depends on B1 (the range has no cells);
    B1 "=A1" depends on A1: both on a cycle; step 2 comes before step 3 -> both "#CYCLE"."""
    assert evaluate({"A1": "=B1+SUM(A1:A100)", "B1": "=A1"}) == {"A1": "#CYCLE", "B1": "#CYCLE"}
