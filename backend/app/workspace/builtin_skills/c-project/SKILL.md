---
name: C project
description: Build a C (C11) program: layout, header and source split, Makefile, warnings as errors, sanitizers, tests and GTK basics
triggers: c code, c program, c project, c11, gcc, makefile, gtk, header file, malloc, pointer, cmake
tags: c, build, native
applies_to: c
---
## When to Use
The project is written in C, with or without GTK.

## Procedure
1. Layout: src/ (.c), include/ or src/ (.h with include guards), tests/, Makefile. One module per .c/.h pair; the header holds only the interface.
2. Makefile targets: all, test, clean, run. Flags: -std=c11 -Wall -Wextra -Wpedantic -Werror -g; add -fsanitize=address,undefined for the test target.
3. Memory: every malloc has one owner and one free; check each return value; use snprintf with sizes; initialise variables.
4. Keep the logic (calculations, parsing, history) apart from the user interface so it can be tested without a window.
5. Tests: a small test .c per module with assert(), built and run by `make test`; the exit code is the result.
6. GTK 3: get the flags with `pkg-config --cflags --libs gtk+-3.0`; build widgets in one function, connect signals, run gtk_main or g_application_run. Check `gtk_init_check` so a headless run reports a clear error.
7. Document public functions with Doxygen comments; list the build dependencies (gcc, make, libgtk-3-dev).

## Pitfalls
- Defining variables in headers (define them in the .c, declare with extern).
- Unchecked buffers and unchecked malloc.
- A Makefile that rebuilds everything or ignores header changes.

## Verification
`make` builds with no warning, `make test` passes under the sanitizers, and the program starts or says why it cannot.
