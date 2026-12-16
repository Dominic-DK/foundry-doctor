---
description: One-shot agent-foundry plan, materialize, contract tests, and 5-axis agent-doctor verification
argument-hint: '"<intent or blueprint.json>" [--workspace <dir>] [--offline] [--execute|--dry-run-spawn]'
allowed-tools: Read, Glob, Grep, Bash(foundry-doctor:*), Bash(python3:*)
---

Run the unified `foundry-doctor forge` one-shot pipeline for the requested intent or blueprint.

Raw arguments:
`$ARGUMENTS`

Procedure:
1. Run `foundry-doctor forge $ARGUMENTS` (if `foundry-doctor` is not on PATH, invoke `PYTHONPATH="${CLAUDE_PLUGIN_ROOT}" python3 -m foundry_doctor forge $ARGUMENTS`).
2. Inspect the blueprint gate result, materialized agents, 5-axis `agent-doctor` design score (out of 80.0) and maturity score (out of 20.0), and unit test status.
3. Report concrete numbers honestly without inflating initial `maturity_usage` (0.0 on brand-new agents), and list generated dashboard and blueprint paths.
