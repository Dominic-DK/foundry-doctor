# foundry-doctor

`foundry-doctor` combines **agent-foundry** (intent-based multi-agent team decomposition, reusable module scaffolding, pre-spawn invariant gate, and cross-family critic execution) and **agent-doctor** (deterministic 5-axis static & runtime auditing, NDA-safe dashboards, and weighted repair prescriptions) into a single zero-dependency polyglot plugin.

It ships native manifests for **Claude Code** (including self-hosted Marketplace support), **OpenAI Codex**, **Google Antigravity (`agy`)**, and **Gemini CLI**, sharing one Python stdlib core engine, one set of skills, and one protocol-aware lifecycle guard hook.

## Why One Unified Pipeline

Building an agent harness and auditing it used to be two disconnected steps. `foundry-doctor` closes the loop into three one-shot commands:

- **`forge`**: Turns a natural-language goal or blueprint JSON into disjoint-ownership agents, reusable skills, deterministic contract tests, and hygiene files, then immediately runs a 5-axis `agent-doctor` audit (`--include-drafts`) and verifies all 4 design axes (80.0/80.0) plus `unittest` execution in one shot.
- **`audit`**: Runs deterministic 5-axis scoring across code loop agents, declarative subagents, daemons, and hooks, checks Foundry blueprint invariants, writes both standard and NDA-clean HTML dashboards, and outputs prioritized repair prescriptions. Supports `--export-candidates` for multi-machine audits.
- **`cure`**: Audits Before scores, applies non-destructive scaffold repairs (missing contract tests, `.env.example`, `README.md`, and declarative subagent sections) or generates a cross-family Foundry repair blueprint for code loop agents, then re-audits After scores to report the exact per-axis delta.
- **`preflight` & `merge`**: Checks local CLI/credential readiness across Anthropic, OpenAI, and Google families before multi-model spawns, and merges multi-machine `candidates.json` snapshots into one unified NDA-clean fleet dashboard.

## Production Hardening (v0.2.0)

- **Cross-Family Auth Failover**: When a subagent fails mid-pipeline due to expired OAuth tokens or quota errors, the runner automatically fails over once to a healthy alternative backend that still satisfies strict cross-family critic separation.
- **Host Pre-Critic Verification Snapshot**: After a write builder finishes, safe verification commands run on the host workspace with a writable `TMPDIR`, attaching `host_verification.md` to the read-only critic so sandbox `TMPDIR` limits never block test verification.
- **Sandbox Crash & Zero-Progress Circuit Breaker**: Unrecoverable sandbox/hardware crashes (such as GPU `SIGSEGV` / `-11`) or identical zero-diff retry loops trip a circuit breaker early instead of burning retry quota.

## Quick Start

```bash
# 0. Check local multi-family CLI/credential readiness
foundry-doctor preflight

# 1. One-shot forge + 5-axis verification + contract tests
foundry-doctor forge "PR 리뷰와 보안 감사를 분리한 교차 검증 팀 구성" --workspace ./my-project --offline

# 2. Audit an existing workspace (or fleet with --fleet)
foundry-doctor audit --root ./my-project --out ./_workspace/audit

# 3. Non-destructive cure with Before -> After score delta
foundry-doctor cure --workspace ./my-project --mode scaffold

# 4. Merge multi-machine fleet audits (e.g. home + work machines)
foundry-doctor merge home-candidates.json work-candidates.json --out ./_workspace/merged-audit

# 5. Install or check local registrations across all 4 runtimes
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
