---
description: Run deterministic 5-axis agent-doctor audit, NDA dashboard export, and Foundry blueprint checks
argument-hint: '[--root <dir>] [--out <dir>] [--fleet] [--include-home]'
allowed-tools: Read, Glob, Grep, Bash(foundry-doctor:*), Bash(python3:*)
---

Run the unified `foundry-doctor audit` pipeline and summarize findings and prescriptions.

Raw arguments:
`$ARGUMENTS`

Procedure:
1. Run `foundry-doctor audit $ARGUMENTS` (fallback: `PYTHONPATH="${CLAUDE_PLUGIN_ROOT}" python3 -m foundry_doctor audit $ARGUMENTS`).
2. Summarize per-agent design score (out of 80.0), maturity score (out of 20.0), total score (out of 100.0), blueprint invariant checks, and top prioritized prescriptions from `prescriptions.md`.
3. Never expose raw secrets or unmasked private paths when sharing NDA artifacts.
