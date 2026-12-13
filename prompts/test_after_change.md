Development method: Test-After.
1. IMPLEMENT: First change {module_file} so that it implements {change_file}.
   Do not change, add or run any tests in this step.
   Commit with the message "impl: <short description of the change>".
2. TEST: Then change, remove and add tests in {test_file} so that they cover every changed or new rule in {change_file}.
   Run ./run_tests.sh. Commit with the message "test: <short description>".
3. FIX: If tests fail, find out whether the code or the test is wrong and fix it.
   Run ./run_tests.sh until all tests pass. Commit each fix with the message
   "fix: <short description>".
