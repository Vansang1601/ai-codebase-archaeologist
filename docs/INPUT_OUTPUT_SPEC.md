# Input & Output Specification

## Input 1 — Source Code
Extracted statically from pinned Git snapshots (never executed):
- `path` (POSIX relative path)
- `line_start`, `line_end` (1-indexed inclusive)
- `content` (exact slice matching `CodeFile` / Git tree)
- Supporting metadata: `symbols` (AST functions/classes/methods), `imports`, `dependencies`.

## Input 2 — Project Description
Extracted from repository documentation:
- `path` (`README*`, `docs/*.md|rst|txt|adoc`, `overview*`, `architecture.md`)
- `line_start`, `line_end`
- `content`

## Repository Metadata
- `repository`: Canonical HTTPS GitHub URL
- `project_name`: User-defined study name
- `branch` / `ref`: Pinned branch or tag
- `commit_sha`: 40/64-char hex SHA
- `license`: Verified SPDX identifier or license terms

## Structured Output Schema (`backend/app/research_data.py`)
| Field | Type | Description |
|---|---|---|
| `project_summary` | `string` | Concise summary supported by `[E#]` |
| `technologies` | `string[]` | Verified languages, frameworks, libraries |
| `features` | `string[]` | Capabilities traced to code/docs |
| `architecture` | `string` | Module layers & structural boundaries |
| `modules` | `string[]` | Key modules and their roles |
| `code_explanation` | `string` | Explanation of selected symbol/code |
| `dependencies` | `string[]` | Static import/dependency relationships |
| `findings` | `string[]` | Static quality/debt observations |
| `evidence` | `string[]` | Cited `[E#]` references (`path:start-end`) |
| `insufficient_evidence` | `boolean` | `true` when evidence cannot support a claim |
| `limitations` | `string` | Explicit scope & static analysis limits |
