---
name: System specification
description: Design a system specification: context and boundary, component decomposition, interfaces, data dictionary, quality scenarios, failure handling and requirement allocation
triggers: system specification, system design, system spec, system architecture, interfaces, components, context diagram, data dictionary, interface specification, allocation, system requirements
tags: system, design, specification, documents
---
## When to Use
Turning the approved requirements into the system specification: what the parts are, how they talk to each other and which part meets which requirement (before architecture and detailed design).

## Procedure
1. Context: draw the system boundary and everything outside it (users, files, networks, other programs) in a context diagram (a Mermaid flowchart).
2. Decompose top-down into a few components, each with ONE responsibility and a one-line purpose. Prefer 3 to 7.
3. Specify every interface: who calls whom, the inputs, outputs, errors, data format, protocol or function signature, and limits (size, rate, timeouts).
4. Data dictionary: each entity or message with its fields, types, ranges and who owns it. Show the main data flow.
5. Behaviour: the states and events of anything stateful (a small state table), and the main scenarios as sequence steps.
6. Quality: turn each non-functional requirement into a scenario with a measure (stimulus, response, number) and say which component carries it.
7. Failure handling: for each component, what fails, how it is noticed and what the user sees. Name security, privacy and resource limits.
8. Allocation table: every requirement ID maps to the component(s) that meet it. A requirement with no component, or a component with no requirement, is a gap.

## Pitfalls
- Picking technology before the structure is clear: decide the parts first, then record technology as a decision with its reason.
- Interfaces described as prose ("it sends the data"): give fields and errors.
- A component that does everything.

## Verification
Every requirement ID is allocated; every interface lists inputs, outputs and errors; the diagram, the tables and the text agree.
