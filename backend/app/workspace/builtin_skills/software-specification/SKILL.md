---
name: Software specification (SRS)
description: Design a Software Requirements Specification: scope, stakeholders, use cases, EARS requirements with IDs, priorities, acceptance criteria and traceability
triggers: software specification, software requirements, srs, requirements document, requirements specification, requirements, user stories, use cases, acceptance criteria, functional requirements, non-functional requirements
tags: requirements, specification, srs, documents
---
## When to Use
Writing or revising the document that says WHAT the software must do (the SRS), before any design.

## Procedure
1. Scope: purpose, what is in and out, who uses it (actors), the environment. Name the KIND of deliverable (window, terminal, web page, library).
2. Discover needs with three methods: actors and goals (a use case list), user stories ("As a <actor> I want <goal> so that <value>"), and a short "what could go wrong" list.
3. Write each requirement as one testable sentence with a stable ID (FR-1, NFR-1). Use EARS patterns: "The <system> shall ..." / "When <event>, the <system> shall ..." / "While <state> ..." / "If <fault>, then ..." / "Where <option> ...".
4. Cover the non-functional kinds that apply, each with a number: performance, security, usability, reliability, portability, maintainability.
5. Rank with MoSCoW (Must, Should, Could, Won't) so the first build is clear.
6. Give every requirement acceptance criteria as Given / When / Then with concrete values.
7. List assumptions, constraints, dependencies, open questions. Decide vague points yourself and record the assumption.
8. Add a traceability table: requirement, source (actor or story), priority, the test that will prove it.

## Pitfalls
- Words that cannot be tested: fast, easy, user-friendly, robust, etc.
- Design hidden in a requirement (naming a database or class): say what, not how.
- Two requirements in one sentence, or the same one twice.

## Verification
Every requirement has an ID, one testable sentence, a priority and acceptance criteria; no vague word is left; every use case maps to at least one requirement.
