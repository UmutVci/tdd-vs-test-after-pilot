# Task: evaluate

Implement the function `evaluate(cells: dict[str, str]) -> dict[str, int | str]` in `src/sheet.py`.
It evaluates a small spreadsheet: `cells` maps cell addresses to the text typed into the cell, and
the result maps the same addresses to the value of each cell, which is an integer or an error value.

Rules:

- R1: **Input types.** If `cells` is not a `dict`, or any key or value of it is not a `str`, raise
  `TypeError` (subclasses of `dict` and `str` are accepted).
- R2: **Addresses.** A valid address is one uppercase letter `A`-`Z` followed by a row number from
  1 to 99 written without leading zeros, e.g. "C7". If any key of `cells` is not a valid address,
  raise `ValueError`. If both R1 and R2 are violated, raise `TypeError`.
- R3: **Result.** The result is a new `dict` with exactly the keys of `cells`. Every value is an `int`
  or one of the error values "#PARSE", "#REF", "#DIV0", "#CYCLE". `cells` is not modified.
- R4: **Cell content.** Leading and trailing space characters (" ") of a cell's text are ignored;
  other whitespace characters, such as tabs and newlines, are not spaces. After that, the cell is
  - *empty* if the text is empty; its value is 0;
  - an *integer* if the text is an optional `-` followed by one or more digits `0`-`9` (leading zeros
    allowed); its value is that integer;
  - a *formula* if the text starts with `=`; its value is described by R5-R12;
  - otherwise invalid; its value is "#PARSE".
  A cell that is not a key of `cells` is also empty.
- R5: **Formula syntax.** The text after `=` is an expression built from these parts:
  integer literals (one or more digits `0`-`9`, leading zeros allowed), references (R7), the binary
  operators `+`, `-`, `*`, `/`, unary minus `-`, parentheses, and function calls (R9). Spaces may
  appear before, between and after these parts, including between a function name and its `(` and
  around the argument of a function call, but not inside a literal, a reference, a range (also not
  around its `:`) or a function name. An expression that does not follow this syntax makes the value
  "#PARSE". This includes an empty expression, unary `+`, an unknown or lowercase function name, a lowercase reference, letters and
  digits that do not form a reference or literal (such as "AA1"), and any character not described
  here (such as a tab).
- R6: **Arithmetic.** Unary minus may be applied to any operand, also directly after a binary
  operator, after `(` or after another unary minus. Unary minus binds stronger than `*` and `/`,
  which bind stronger than `+` and `-`. Binary operators of the same strength are evaluated from left
  to right. `/` is integer division that truncates toward zero: -7/2 is -3.
- R7: **References.** A reference is one uppercase letter followed by one or more digits. If it is a
  valid address (R2), its value is the value of that cell. If it is not a valid address, the
  formula's value is "#REF" (subject to R11).
- R8: **Ranges.** A range is two references joined by `:` (e.g. "A1:B3"). It may only appear as the
  argument of a function; anywhere else it makes the value "#PARSE". It contains every cell whose
  column is between the two columns and whose row is between the two rows (inclusive). The corners
  may be given in any order. If a corner is not a valid address, the range contains no cells, the
  formula depends on neither corner, and the formula's value is "#REF" (subject to R11).
- R9: **Functions.** `SUM`, `MIN` and `MAX` take exactly one argument, which must be a range written
  without surrounding parentheses (otherwise "#PARSE"). They consider the cells of the range that
  are not empty by R4 (decided by the cell's text, not by its value): `SUM` returns the sum, `MIN` the
  smallest and `MAX` the largest of their values. If the range has no such cell, all three return 0.
- R10: **Dependencies.** A formula whose value is not "#PARSE" by R11 step 1 depends directly on
  every valid address it references, as a reference or as a cell of a range (R8). A formula with a syntax
  error depends on no cell. A cell is *on a cycle* if it can be reached from itself by following
  direct dependencies one or more times (e.g. "A1" containing "=A1").
- R11: **Error precedence.** The value of a formula cell is the first of the following that applies:
  1. the formula does not follow the syntax (R5, R8, R9): "#PARSE";
  2. the cell is on a cycle (R10): "#CYCLE";
  3. the formula contains a reference or range corner that is not a valid address: "#REF";
  4. a cell it depends on directly (R10) has an error value: that error value; if several such cells
     have different error values, the first in the order "#CYCLE", "#PARSE", "#REF", "#DIV0";
  5. a division by zero happens while evaluating the formula: "#DIV0";
  6. otherwise the integer result of the formula.
- R12: **All parts are evaluated.** Every part of a formula is evaluated; for example "=0*(1/0)" is
  "#DIV0".
- R13: **No limits.** Integers have no size limit.

Do not change the function signature.
