Development method: strict Test-Driven Development (Red-Green-Refactor).
Repeat the following cycle until every rule in SPEC.md is covered by tests and implemented:
1. RED: Add exactly one new small test for the next piece of behavior to {test_file}.
   Do not change src/ in this step. Run ./run_tests.sh and confirm that the new test fails.
   Commit with the message "red: <short description of the behavior>".
2. GREEN: Write the minimal code in {module_file} needed to make all tests pass.
   Implement only what the new test requires, no behavior beyond it.
   Run ./run_tests.sh and confirm that all tests pass.
   Commit with the message "green: <short description>".
3. REFACTOR (optional): Improve the code or the tests without changing behavior.
   Do not add new tests.
   Run ./run_tests.sh and confirm that all tests pass.
   Commit with the message "refactor: <short description>".
