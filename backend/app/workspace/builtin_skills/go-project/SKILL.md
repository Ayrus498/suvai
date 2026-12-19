---
name: Go project
description: Build a Go program: module layout, packages, errors, tests with go test, formatting and a single run command
triggers: go, golang, go.mod, go module, goroutine, go test, go run
tags: go, build
applies_to: go
---
## When to Use
The project is written in Go.

## Procedure
1. `go mod init <name>`; main package in cmd/<name>/ or the root, logic in small packages; tests next to the code as *_test.go.
2. Return errors, wrap them with fmt.Errorf("...: %w", err); no panic for expected failures.
3. Table-driven tests with t.Run; run `go test ./...` and `go vet ./...`.
4. Format with gofmt; keep exported names documented with a comment starting with the name.
5. A server reads its port from the PORT environment variable and shuts down on a signal.
6. One command runs it: `go run .` or `go run ./cmd/<name>`.

## Pitfalls
- Ignoring returned errors.
- Goroutines without a way to stop or wait.
- Shared maps without a lock.

## Verification
`go vet ./...` and `go test ./...` pass and the one run command starts the program.
