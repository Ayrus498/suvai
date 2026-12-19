---
name: Working with context
description: Keep prompts small and runs fast: read by section, search before reading, do not repeat, summarize, and write each file once
triggers: context, context window, slow, faster, large project, many files, big codebase, long conversation, token, summarize, compact
tags: context, speed, efficiency
---
## When to Use
The project is large, the conversation is long, or a model with a small context window is slow or starts forgetting.

## Procedure
1. Look before you read: list_files, then search_files for the name or word, then read_file only the file that matched.
2. Read the part you need (a section of a document, the one function), not whole documents again; keep a few lines of notes of what you learned.
3. Do not read a file you wrote in this run: you know its content.
4. Use the design IDs (FR-n, TC-n) instead of copying their text.
5. Make a change with one call: a whole file with create_file when it is new, edit_file for a small change.
6. Run commands with quiet flags and look at the tail of long output; do not paste it back.
7. Finish with one short sentence. The documents hold the detail, the reply does not.

## Pitfalls
- Opening every file to "get oriented".
- Printing code or long logs in the answer.
- Asking a question the documents already answer.

## Verification
The run used few tool calls, no file was read twice without a change, and the answer is short.
