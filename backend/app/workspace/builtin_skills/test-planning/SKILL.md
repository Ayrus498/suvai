---
name: Test planning
description: Write the test plan and automated tests from the planned cases: partitions, boundaries, traceability to FR-n, deterministic tests, one command to run them
triggers: test plan, test planning, coverage matrix, boundary values, acceptance tests, test data, regression tests
tags: qa, planning, documents
---
## When to Use
The testing phase: planning and writing the tests of the finished code from the requirements and the planned TC-n.

## Procedure
1. Start from the TC-n list of the detailed design; keep the same IDs. Add a case only for a requirement without one.
2. For each input pick equivalence classes (valid, invalid, empty) and the boundaries (0, 1, max, max+1). Add one failure case for each error the design lists.
3. Write the tests as real files in tests/ in the project's own runner; name each test or cite its TC-n in a comment. Structure: arrange, act, assert, one idea per test.
4. Tests are deterministic: fixed data, temp folders, no real network, clock or randomness without a seed.
5. Run them with one command from the project root and put the command in the plan. Fix a wrong test; record a real defect of src/ under 'Defects' instead of hiding it.
6. Fill the coverage matrix: every FR-n with the TC-n that tests it; also run the program once as a user would.

## Pitfalls
- Tests that only assert "no exception".
- A test that depends on another test's leftovers.
- Changing src/ to make a test pass without noting the defect.

## Verification
Every FR has a passing test, the matrix matches the files, and the run command works from a clean checkout.
