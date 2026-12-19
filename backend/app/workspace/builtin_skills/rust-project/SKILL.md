---
name: Rust project
description: Build a Rust program with cargo: crate layout, errors with Result, unit and integration tests, clippy and a single run command
triggers: rust, cargo, cargo.toml, crate, clippy, cargo test, cargo run
tags: rust, build
applies_to: rust
---
## When to Use
The project is written in Rust.

## Procedure
1. `cargo new` (binary) or `--lib`; logic in src/lib.rs and modules, a thin src/main.rs; integration tests in tests/.
2. Use Result and the ? operator; define one error enum for the crate; avoid unwrap outside tests.
3. Unit tests in a #[cfg(test)] module next to the code; run `cargo test`, `cargo clippy -- -D warnings` and `cargo fmt --check`.
4. Prefer borrowing over cloning; keep public types small and documented with /// comments.
5. A server reads its port from the PORT environment variable.
6. One command runs it: `cargo run --release`.

## Pitfalls
- Fighting the borrow checker with clones everywhere: restructure the data instead.
- unwrap and expect on user input.
- Large main.rs.

## Verification
`cargo clippy -- -D warnings` and `cargo test` pass and `cargo run` starts the program.
