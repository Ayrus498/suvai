---
name: Detailed design (LLD)
description: Write the low-level design: files, signatures, algorithms, error handling and a test case (TC-n) for every requirement, concrete enough to implement without guessing
triggers: detailed design, low-level design, lld, signatures, algorithm, pseudocode, test cases, error handling, class design, function design
tags: design, lld, documents, tests
---
## When to Use
Writing the low-level design from the high-level design, so the code and the tests can be written without guessing.

## Procedure
1. Take the file list from the HLD folder layout. For each file give its purpose and every public function or class: name, parameters with types, return value, errors raised.
2. For non-trivial logic write the algorithm as numbered steps or pseudocode, with the data structures and their limits.
3. Error handling: for every input and external call, what is invalid, what the code does, and the message the user sees.
4. Define constants, configuration and defaults in one place.
5. Test case plan: a TC-n for each FR-n with input, steps and expected result using concrete values; add boundary values (0, 1, max, empty, wrong type) and one failure case per risk.
6. State the build order: lowest-level files first, so every step can be run.
7. Keep names identical to the HLD and the requirements.

## Pitfalls
- "Handle errors appropriately" or "validate the input": say how.
- Signatures that differ between the design and later files.
- Test cases without a concrete expected value.

## Verification
Every FR has at least one TC; every public function has a signature and error behaviour; a developer could implement each file without asking a question.
