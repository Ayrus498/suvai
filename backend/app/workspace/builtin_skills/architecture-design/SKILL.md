---
name: Architecture design (HLD)
description: Design the high-level architecture: modules, layers, key decisions with reasons, data model, folder layout and risks, traced to the requirements and system specification
triggers: architecture, high-level design, hld, modules, layers, design decisions, data model, folder layout, tech stack, component diagram
tags: architecture, design, hld, documents
---
## When to Use
Writing the high-level design after the requirements and the system specification are approved, before the detailed design.

## Procedure
1. Read the SRS and system specification by section (the requirement IDs, the components, the interfaces); do not copy them.
2. Choose the style that fits the size: a single module for a small tool, layers (interface, logic, data) for an app, separate services only when something must scale or deploy alone.
3. Define each module with ONE responsibility, what it offers, what it uses. Dependencies point one way, with no cycles.
4. Record each key decision as: decision, options considered, reason, consequence. Pick boring, well-known technology the machine already has.
5. Data model: entities, relations, where it is stored, who changes it.
6. Folder layout of the code: one line per folder or file, with where the tests go and the one command that starts the program.
7. Add a Mermaid diagram of the modules and a table mapping each FR/NFR to a module.
8. List the top risks and how the design limits them.

## Pitfalls
- Frameworks and patterns the request does not need.
- A module that talks to everything.
- A design that no folder layout matches.

## Verification
Every requirement maps to a module, no dependency cycle exists, each decision has a reason, and the layout is complete enough to start coding.
