<p align="center">
  <img src="./assets/banner.svg" alt="foundry-doctor v0.2.0 Banner" width="100%" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-0.2.0-10B981?style=flat-square" alt="Version 0.2.0" />
  <img src="https://img.shields.io/badge/python-3.9%2B%20zero--dep-38BDF8?style=flat-square" alt="Python 3.9+ Zero Dependencies" />
  <img src="https://img.shields.io/badge/license-MIT-64748B?style=flat-square" alt="MIT License" />
  <img src="https://img.shields.io/badge/runtimes-Claude%20%C2%B7%20Codex%20%C2%B7%20Antigravity%20%C2%B7%20Gemini-A78BFA?style=flat-square" alt="4 Runtimes" />
</p>

<p align="center">
  <strong>English</strong> ·
  <a href="./README.ko.md">한국어</a> ·
  <a href="./README.ja.md">日本語</a> ·
  <a href="./README.zh-CN.md">简体中文</a> ·
  <a href="https://dominic-dk.github.io/foundry-doctor/">Live NDA Demo</a>
</p>

---

**`foundry-doctor`** unifies **[agent-foundry](https://github.com/Dominic-DK/agent-foundry)** (intent-based multi-agent decomposition, reusable module scaffolding, pre-spawn invariant gate, and cross-family critic execution) and **[agent-doctor](https://github.com/Dominic-DK/agent-doctor)** (deterministic 5-axis static & runtime auditing, NDA-safe HTML dashboards, and weighted repair prescriptions) into a single **zero-dependency polyglot plugin**.

One repository ships native manifests for **Claude Code**, **OpenAI Codex**, **Google Antigravity (`agy`)**, and **Gemini CLI**, sharing one Python 3.9+ standard-library engine, one skill bundle, and one protocol-aware lifecycle guard hook.

## Why One Closed-Loop Pipeline

| Friction in Separate Tools | Solved by `foundry-doctor` |
| --- | --- |
| Newly scaffolded subagents had 0 spawns and got dropped into `archived_drafts` (`0.0 / D`) during audits. | `forge` and `audit` score drafts immediately (`--include-drafts`) and separate **Design Readiness (80 pts)** from **Operational Maturity (20 pts)** honestly. |
| Scaffolds lacked contract tests and hygiene files, triggering immediate audit warnings. | `forge` generates deterministic `unittest` contract tests, `.env.example`, and missing `README.md` so fresh teams verify at **80.0 / 80.0** design score. |
| Mid-pipeline OAuth expiry (`401`) aborted multi-stage spawns and required manual blueprint edits. | `preflight` checks local CLI readiness, and `runner.py` performs 1x **cross-family auth failover** while preserving strict critic separation. |
| Read-only sandbox critics failed `unittest` on `TMPDIR` restrictions or burned 3 retries on GPU `SIGSEGV (-11)`. | Builders capture a **Host Pre-Critic Verification Snapshot** (`host_verification.md`), and a **Circuit Breaker** stops unrecoverable sandbox crashes or zero-diff loops immediately. |
| Auditing agents across two machines (home + work laptops) required manual merging. | `foundry-doctor merge` deduplicates shared Git repos by root commit while keeping each machine's `LaunchAgents` daemons intact. |

## Architecture

```mermaid
flowchart LR
    A["Natural-Language Goal or Blueprint"] --> B["01. FORGE (Plan + Invariant Gate + Scaffold + Tests)"]
    B --> C["02. AUDIT (5-Axis 80+20 Score + NDA Dashboard + Rx)"]
    C --> D{"Design >= 76/80?"}
    D -- "No" --> E["03. CURE (Non-Destructive Scaffold or Repair Blueprint)"]
    E --> C
    D -- "Yes" --> F["04. SPAWN & MERGE (Cross-Family Failover + Host Verify + Circuit Breaker)"]
```

## Multi-Runtime Installation

| Runtime | Native Manifest | One-Line Install |
| --- | --- | --- |
| **Claude Code** | `.claude-plugin/plugin.json` + `marketplace.json` | `/plugin install foundry-doctor --marketplace Dominic-DK/foundry-doctor` |
| **OpenAI Codex** | `.codex-plugin/plugin.json` + `.agents/plugins/marketplace.json` | `foundry-doctor install --runtime codex` |
| **Google Antigravity (`agy`)** | `plugin.json` + root `hooks.json` + `rules/AGENTS.md` | `foundry-doctor install --runtime agy` |
| **Gemini CLI** | `gemini-extension.json` + `GEMINI.md` | `gemini extensions install https://github.com/Dominic-DK/foundry-doctor` |

### Local All-in-One Setup (All 4 Runtimes + CLI Shim)

```bash
git clone https://github.com/Dominic-DK/foundry-doctor.git
cd foundry-doctor
python3 -m foundry_doctor install --all
python3 -m foundry_doctor install --status
```

On Claude Code 2.1.275 or later, you can also install directly from GitHub Marketplace in one step:

```text
/plugin install foundry-doctor --marketplace Dominic-DK/foundry-doctor
```

Slash commands `/foundry-doctor:forge`, `/foundry-doctor:audit`, `/foundry-doctor:cure` and the `PostToolUse` guard hook activate automatically. If `foundry-doctor` is not yet on `PATH`, run `PYTHONPATH=/path/to/foundry-doctor python3 -m foundry_doctor <command>`.

## Quick Start

```bash
# 0. Check local Claude, Codex, and Antigravity CLI readiness
foundry-doctor preflight

# 1. One-shot forge: plan -> gate -> materialize + contract tests -> 5-axis verify
foundry-doctor forge "Split PR code review and security audit with cross-family critique" --workspace ./my-project --offline

# 2. Audit an existing project (or multi-repo fleet with --fleet --include-home)
foundry-doctor audit --root ./my-project --out ./_workspace/audit

# 3. Non-destructive cure with deterministic Before -> After score delta
foundry-doctor cure --workspace ./my-project --mode scaffold

# 4. Merge multi-machine fleet audits (e.g. home + work laptops)
foundry-doctor merge home-candidates.json work-candidates.json --out ./_workspace/merged-audit

# 5. Optional zero-dependency JSON-RPC 2.0 stdio MCP server
foundry-doctor mcp
```

Underlying sub-CLIs remain directly accessible via `foundry-doctor foundry <args>` and `foundry-doctor doctor <args>`.

## 5-Axis Deterministic Scoring & Artifacts

Every agent is scored deterministically offline on **5 axes (20 points each, 100 total)** with transparent separation between design quality and operational history:

| Axis Group | Axes | Max | What Is Checked |
| --- | --- | --- | --- |
| **Design Readiness** | Contract & Determinism, Control & Safety, Observability & Recovery, Harness Modularity | **80.0** | Input/output schemas, unit/contract tests, timeout/max_steps/budget bounds, secret hygiene, structured logging/trace_id, error recovery, spec depth (`>= 45` lines), and docs |
| **Operational Maturity** | Maturity & Usage | **20.0** | Real session spawn counts, sustained Git commit history, and active usage (honestly starts at `0.0` on brand-new agents) |

| Generated Artifact | Purpose | External Sharing |
| --- | --- | --- |
| `dashboard.html` | Interactive self-audit dashboard with real repo names, scores, and prescriptions | Local only |
| `dashboard-nda.html` | Anonymized NDA dashboard (`Agent-01`, verified zero path/secret/repo leaks) | Safe to share |
| `audit-nda.json` | Anonymized JSON payload for static web viewers | Safe to share |
| `share-card.svg` | NDA-clean vector summary card for reports and social posts | Safe to share |
| `prescriptions.md` | Prioritized repair actions ranked by recoverable points with ready-to-use prompts | Local only |
| `cure_report.md` | Deterministic `Before -> After` per-agent score delta report | Local only |

## Production Hardening (v0.2.0)

- **Cross-Family Auth Failover**: If a spawned worker fails mid-pipeline with `401 OAuth`, quota exhaustion, or missing CLI errors, `runner.py` automatically fails over once to a healthy alternative backend whose model family still differs from its builder/critic counterpart.
- **Host Pre-Critic Verification Snapshot**: After a write builder succeeds, safe verification commands run on the host workspace with a writable `TMPDIR` and attach `host_verification.md` to the read-only critic so sandbox temp-directory restrictions never block test verification.
- **Sandbox Crash & Zero-Progress Circuit Breaker**: Unrecoverable sandbox/hardware crashes (`SIGSEGV` / `-11` / GPU Metal failures) or identical blocking findings with zero applied files trip a circuit breaker early instead of wasting retry budget.
- **Polyglot Lifecycle Guard Hook (`< 150ms`)**: Runs on `Write`/`Edit` of agent specs, skills, blueprints, and loop-agent code across Claude Code, Codex, and Antigravity (`PostToolUse` + strict protojson `PreInvocation`), deduplicated by file SHA-256 hash. Disable anytime via `FOUNDRY_DOCTOR_HOOK=0` or by creating `~/.foundry-doctor/OFF`.

## Testing & Validation

```bash
python3 -m unittest discover -s tests -v
claude plugin validate --profile directory --strict .
```

## Dominic Harness Suite (HSO v2.0)

`foundry-doctor` is **Stage 4 (Multi-Model Forging & 5-Axis Audit/Cure)** of the [Dominic Harness Suite](https://github.com/Dominic-DK/harness-ontology), unified under **Harness Standard Ontology (HSO v2.0)**.

| Stage | Repository | Role |
| --- | --- | --- |
| Stage 0 | [harness-ontology](https://github.com/Dominic-DK/harness-ontology) | HSO v2.0 standard vocabulary (`V1`-`V5` · `C1`-`C7` · `S1`-`S4` · `O1`-`O7`) & live X-Ray Atlas |
| Stage 1 | [harness-map](https://github.com/Dominic-DK/harness-map) | Directory (`--cwd`) & spawn propagation map (`P1`-`P4`), cross-runtime drift & 6-area scorecard |
| Stage 2 | [harnist](https://github.com/Dominic-DK/harnist) | Real-usage skill diet (`S4`), `base`/`domain`/`project` modules & `roles:` slimming |
| Stage 3 | [harnel](https://github.com/Dominic-DK/harnel) | 7-layer enterprise multi-machine agent deployment topology |
| **Stage 4** | **foundry-doctor** *(this repo)* | Multi-model team forging (`--owned-path` + cross-family critique) & 5-axis (80+20) audit/cure |

## License

MIT License — see [LICENSE](./LICENSE). Copyright (c) 2026 Dongkyu Lee (Dominic-DK).
