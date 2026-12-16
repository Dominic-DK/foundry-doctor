# foundry-doctor

`foundry-doctor` combines **agent-foundry** (intent-based multi-agent team decomposition, reusable module scaffolding, pre-spawn invariant gate, and cross-family critic execution) and **agent-doctor** (deterministic 5-axis static & runtime auditing, NDA-safe dashboards, and weighted repair prescriptions) into a single zero-dependency polyglot plugin.

It ships native manifests for **Claude Code** (including self-hosted Marketplace support), **OpenAI Codex**, **Google Antigravity (`agy`)**, and **Gemini CLI**, sharing one Python stdlib core engine, one set of skills, and one protocol-aware lifecycle guard hook.

## Why One Unified Pipeline

Building an agent harness and auditing it used to be two disconnected steps. `foundry-doctor` closes the loop into three one-shot commands:

- **`forge`**: Turns a natural-language goal or blueprint JSON into disjoint-ownership agents, reusable skills, deterministic contract tests, and hygiene files, then immediately runs a 5-axis `agent-doctor` audit (`--include-drafts`) and verifies all 4 design axes (80.0/80.0) plus `unittest` execution in one shot.
- **`audit`**: Runs deterministic 5-axis scoring across code loop agents, declarative subagents, daemons, and hooks, checks Foundry blueprint invariants, writes both standard and NDA-clean HTML dashboards, and outputs prioritized repair prescriptions.
- **`cure`**: Audits Before scores, applies non-destructive scaffold repairs (missing contract tests, `.env.example`, `README.md`, and declarative subagent sections) or generates a cross-family Foundry repair blueprint for code loop agents, then re-audits After scores to report the exact per-axis delta.

## Quick Start

```bash
# 1. One-shot forge + 5-axis verification + contract tests
foundry-doctor forge "PR 리뷰와 보안 감사를 분리한 교차 검증 팀 구성" --workspace ./my-project --offline

# 2. Audit an existing workspace (or fleet with --fleet)
foundry-doctor audit --root ./my-project --out ./_workspace/audit

# 3. Non-destructive cure with Before -> After score delta
foundry-doctor cure --workspace ./my-project --mode scaffold

# 4. Install or check local registrations across all 4 runtimes
foundry-doctor install --all
foundry-doctor install --status
```

If `foundry-doctor` is not yet on `PATH`, run `PYTHONPATH=/path/to/foundry-doctor python3 -m foundry_doctor <command>`.

## Multi-Runtime Installation

- **Claude Code**: Install in one step on Claude Code 2.1.275+ with `/plugin install foundry-doctor --marketplace Dominic-DK/foundry-doctor`, or add a local checkout via `claude plugin marketplace add <repo-path>` and `claude plugin install foundry-doctor@foundry-doctor-marketplace`. Slash commands `/foundry-doctor:forge`, `/foundry-doctor:audit`, `/foundry-doctor:cure` and the `PostToolUse` guard hook activate automatically.
- **OpenAI Codex**: Register via `.agents/plugins/marketplace.json` or `foundry-doctor install --runtime codex`. Uses `.codex-plugin/plugin.json` and bundled `skills/`.
- **Google Antigravity (`agy`)**: Link into `~/.gemini/config/plugins/foundry-doctor` via `foundry-doctor install --runtime agy`. Loads `plugin.json`, root `hooks.json`, `rules/AGENTS.md`, and `skills/`.
- **Gemini CLI**: Install directly via `gemini extensions install <repo-url>` using `gemini-extension.json` and `GEMINI.md`.

## Hook Kill Switch

The lightweight `PostToolUse` / `PreInvocation` static guard runs in under 150ms and deduplicates warnings by file hash. Disable it anytime with `FOUNDRY_DOCTOR_HOOK=0` or by creating `~/.foundry-doctor/OFF`.

## License

MIT License. Copyright (c) 2026 Dongkyu Lee (Dominic-DK).
