---
name: Implementation
description: Build the code from the design in dependency order, run it early, keep files small and the context lean, and write the coding notes
triggers: implement, implementation, write the code, coding, build the project, source code, coding notes, develop the code
tags: build, code, implementation
---
## When to Use
The implementation phase: turning the detailed design into real, runnable code in src/.

## Procedure
1. Read the LLD file list and the build order. Read only the sections you need now (search for the file's name, read that part), not every document again.
2. Create files in dependency order, one complete file per create_file call. Never print code in the reply.
3. Use the exact names and signatures of the design. If the design is wrong, fix the document line, then the code.
4. Run the program after the first file that can run, then after each module; fix what breaks before adding more.
5. One command starts the program from the project root; put it in the coding notes with the build or install steps.
6. Handle the errors the design lists; no placeholder, TODO or stub left behind.
7. Write the coding notes: what was built, how to run it, deviations from the design and why, known limits.

## Pitfalls
- Rewriting a whole file for a one-line change (use edit_file).
- Reading the same file again and again: keep a short list of what each file defines.
- Writing all the code before running any of it.

## Verification
The program starts with one command, every design file exists, and the coding notes match what was built.
