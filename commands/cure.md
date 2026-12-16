---
description: Audit Before scores, apply non-destructive scaffold or spawn cure, and verify After score delta
argument-hint: '[--workspace <dir>] [--mode scaffold|spawn] [--agent <name>] [--dry-run]'
allowed-tools: Read, Glob, Grep, Bash(foundry-doctor:*), Bash(python3:*)
---

Run the unified `foundry-doctor cure` closed-loop remediation pipeline.

Raw arguments:
`$ARGUMENTS`

Procedure:
1. Run `foundry-doctor cure $ARGUMENTS` (fallback: `PYTHONPATH="${CLAUDE_PLUGIN_ROOT}" python3 -m foundry_doctor cure $ARGUMENTS`).
2. Present the deterministic `Before -> After` per-agent design score delta and list every file created or upgraded.
3. If code-level loop-agent defects remain and a `blueprints/repair_*.json` blueprint was generated, explain the next step (`--mode spawn --dry-run` first) clearly.
