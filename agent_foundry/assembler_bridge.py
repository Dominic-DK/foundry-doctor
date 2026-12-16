"""Bridge to llm-assemble v3.0: 6-field task packets, disjoint ownership checks, cross-family critique DAG."""

from __future__ import annotations

import json
import logging
import os
import posixpath
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_ASSEMBLE_SCRIPT = Path.home() / ".agents" / "skills" / "llm-assemble" / "scripts" / "assemble.py"
PACKET_HEADERS = ("Objective", "Context", "Workspace", "Ownership", "Completion", "Return")
logger = logging.getLogger(__name__)


def _comment_dry_run(command: str) -> list[str]:
    """Safely comment out every line of a shell command in dry_run mode."""
    return [f"# DRY RUN: {line}" for line in command.splitlines() or [""]]


def _validate_owned_path_allowlist(blueprint: dict[str, Any]) -> list[str]:
    """Reject ownership paths containing control chars, backslashes, '..' segments, or escaping the workspace."""
    workspace = Path(blueprint["workspace_root"]).resolve()
    allowed: list[str] = []
    violations: list[str] = []
    for agent in blueprint["agents"]:
        for raw_path in agent["owned_paths"]:
            raw_str = str(raw_path)
            if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_str) or "\\" in raw_str:
                violations.append(f"{agent['id']}: invalid characters in owned path {raw_path!r}")
                continue
            raw_parts = [p for p in raw_str.split("/") if p]
            if ".." in raw_parts:
                violations.append(f"{agent['id']}: parent traversal in owned path {raw_path!r}")
                continue
            normalized = _normalize_rel_path(raw_str)
            candidate = Path(raw_str)
            if candidate.is_absolute() or not normalized or normalized == ".." or normalized.startswith("../"):
                violations.append(f"{agent['id']}: unsafe owned path {raw_path!r}")
                continue
            try:
                resolved = (workspace / raw_str).resolve()
                resolved.relative_to(workspace)
            except (OSError, RuntimeError, ValueError):
                violations.append(f"{agent['id']}: owned path escapes workspace {raw_path!r}")
                continue
            allowed.append(normalized)
    if violations:
        logger.error("assembly_path_guardrail_rejected", extra={"agent_event": "assembly_path_guardrail_rejected", "violations": violations})
        raise ValueError("Assembly path-safety allowlist rejected paths: " + "; ".join(violations))
    logger.info("assembly_path_guardrail_passed", extra={"agent_event": "assembly_path_guardrail_passed", "allowlist_count": len(set(allowed))})
    return allowed


def _normalize_rel_path(raw: str) -> str:
    cleaned = raw.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    cleaned = posixpath.normpath(cleaned)
    return "" if cleaned == "." else cleaned.rstrip("/")


def paths_overlap(path_a: str, path_b: str) -> bool:
    """Return True if two relative paths are identical or one is an ancestor of the other."""
    a = _normalize_rel_path(path_a)
    b = _normalize_rel_path(path_b)
    if not a or not b:
        return True
    if a == b:
        return True
    return a.startswith(b + "/") or b.startswith(a + "/")


def check_assembly_invariants(blueprint: dict[str, Any]) -> dict[str, Any]:
    """Deterministically verify disjoint write ownership and cross-family critique coverage."""
    logger.info("assembly_invariants_check_started", extra={"agent_event": "assembly_invariants_check_started", "agent_count": len(blueprint.get("agents", []))})
    agents_by_id = {a["id"]: a for a in blueprint["agents"]}
    ownership_collisions: list[dict[str, Any]] = []
    readonly_path_violations: list[dict[str, Any]] = []
    writer_missing_paths: list[str] = []
    same_family_critics: list[dict[str, Any]] = []
    invalid_critic_modes: list[dict[str, Any]] = []
    uncritiqued_writers: list[str] = []

    # 1) Individual agent mode/path contracts
    for ag in blueprint["agents"]:
        if ag["mode"] == "read-only" and ag["owned_paths"]:
            readonly_path_violations.append({
                "agent_id": ag["id"],
                "owned_paths": ag["owned_paths"],
                "reason": "read-only agent must not declare writable owned_paths",
            })
        if ag["mode"] == "write" and not ag["owned_paths"]:
            writer_missing_paths.append(ag["id"])

    # 2) Disjoint owned_paths across parallel write workers in the same stage
    for st in blueprint["stages"]:
        writers = [agents_by_id[aid] for aid in st["agent_ids"] if aid in agents_by_id and agents_by_id[aid]["mode"] == "write"]
        if len(writers) < 2:
            continue
        for i in range(len(writers)):
            for j in range(i + 1, len(writers)):
                wa, wb = writers[i], writers[j]
                for pa in wa["owned_paths"]:
                    for pb in wb["owned_paths"]:
                        if paths_overlap(pa, pb):
                            ownership_collisions.append({
                                "stage_id": st["id"],
                                "agent_a": wa["id"],
                                "path_a": pa,
                                "agent_b": wb["id"],
                                "path_b": pb,
                            })

    # 3) Cross-family read-only critique coverage for every write worker
    critics_by_target: dict[str, list[dict[str, Any]]] = {}
    for ag in blueprint["agents"]:
        target_id = ag.get("critic_of")
        if not target_id:
            continue
        target = agents_by_id.get(target_id)
        if not target:
            continue
        if ag["mode"] != "read-only":
            invalid_critic_modes.append({
                "critic_id": ag["id"],
                "target_id": target_id,
                "mode": ag["mode"],
            })
        if ag["family"] == target["family"]:
            same_family_critics.append({
                "critic_id": ag["id"],
                "critic_family": ag["family"],
                "target_id": target_id,
                "target_family": target["family"],
            })
        else:
            critics_by_target.setdefault(target_id, []).append(ag)

    for ag in blueprint["agents"]:
        if ag["mode"] == "write":
            valid_critics = [c for c in critics_by_target.get(ag["id"], []) if c["mode"] == "read-only"]
            if not valid_critics:
                uncritiqued_writers.append(ag["id"])

    passed = not (
        ownership_collisions
        or readonly_path_violations
        or writer_missing_paths
        or same_family_critics
        or invalid_critic_modes
        or uncritiqued_writers
    )
    result = {
        "passed": passed,
        "ownership_collisions": ownership_collisions,
        "readonly_path_violations": readonly_path_violations,
        "writer_missing_paths": writer_missing_paths,
        "same_family_critics": same_family_critics,
        "invalid_critic_modes": invalid_critic_modes,
        "uncritiqued_writers": uncritiqued_writers,
    }
    logger.info("assembly_invariants_check_finished", extra={"agent_event": "assembly_invariants_check_finished", "passed": passed, "violation_count": sum(len(v) for k, v in result.items() if k != "passed")})
    return result


def _render_six_field_packet(blueprint: dict[str, Any], stage: dict[str, Any], agent: dict[str, Any]) -> str:
    io_c = agent["io_contract"]
    bounds = agent["bounds"]
    obs = agent["observability"]

    ownership_lines = (
        ["- Strict `read-only` mode. Do not create, edit, or delete any file in the workspace."]
        if agent["mode"] == "read-only"
        else [f"- `{p}`" for p in agent["owned_paths"]] or ["- (Missing owned_paths — blocked by gate)"]
    )
    completion_lines = [f"- `{cmd}`" for cmd in agent["verification_commands"]] or [
        "- Verify outputs against sealed contracts and record concrete evidence."
    ]
    if agent["critic_of"]:
        completion_lines.append(
            f"- Return `review-json` verdict after reading every file modified by `{agent['critic_of']}`."
        )

    context_lines = [
        f"- Project: `{blueprint['project_name']}` ({blueprint['domain']})",
        f"- Stage: `{stage['id']}` ({stage['name']}, mode=`{stage['execution_mode']}`)",
        f"- Assigned Skills: {', '.join(agent['skill_ids']) or 'none'}",
        f"- Shared Sealed Contracts: {', '.join(blueprint['shared_contracts']) or 'none'}",
        f"- Input Schema: {io_c['input_schema'] or 'unspecified'}",
        f"- Output Schema: {io_c['output_schema'] or 'unspecified'}",
        f"- Worker Spawn Session Bounds (applies to this llm-assemble worker turn only, NOT target application code constants unless Objective explicitly requires them): timeout={bounds.get('timeout_sec')}s, max_steps={bounds.get('max_steps')}, max_budget_usd={bounds.get('max_budget_usd')}",
        f"- Recovery Policy: {obs['recovery_policy'] or 'escalate on repeated failure'}",
    ]
    for rule in bounds.get("forbidden_actions", []):
        context_lines.append(f"- Forbidden: {rule}")

    return "\n".join([
        "## Objective",
        f"{agent['summary'] or agent['role_title']} (Project goal: {blueprint['goal']})",
        "",
        "## Context",
        *context_lines,
        "",
        "## Workspace",
        f"- Root: `{blueprint['workspace_root']}`",
        f"- Artifact Target: `{io_c['artifact_pattern'] or '_workspace/' + agent['id'] + '.md'}`",
        f"- Trace Log: `{obs['log_path'] or '_workspace/logs/' + agent['id'] + '.jsonl'}`",
        "",
        "## Ownership",
        *ownership_lines,
        "",
        "## Completion",
        *completion_lines,
        "",
        "## Return",
        "- Modified paths (or explicit `none` if read-only), executed commands with exit codes, `path:line` evidence, open risks, and assumptions.",
        "",
    ])


def probe_assemble_route(
    *,
    backend: str = "auto",
    mode: str = "read-only",
    effort: str = "high",
    different_from: str | None = None,
    assemble_script: Path = DEFAULT_ASSEMBLE_SCRIPT,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Optionally invoke `llm-assemble/scripts/assemble.py route` to inspect live subscription routing."""
    if dry_run:
        logger.info("assemble_route_probe_skipped", extra={"agent_event": "assemble_route_probe_skipped", "reason": "dry_run"})
        return {"available": False, "reason": "dry_run"}
    if not assemble_script.exists():
        return {"available": False, "reason": f"assemble.py not found at {assemble_script}"}
    cmd = [
        sys.executable,
        str(assemble_script),
        "route",
        "--backend",
        backend,
        "--mode",
        mode,
        "--effort",
        effort,
    ]
    if different_from:
        cmd.extend(["--different-from", different_from])
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15, check=False)
        if proc.returncode != 0:
            return {"available": False, "returncode": proc.returncode, "stderr": proc.stderr.strip()}
        return {"available": True, "route": json.loads(proc.stdout)}
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        logger.exception("assemble_route_probe_failed", extra={"agent_event": "assemble_route_probe_failed"})
        return {"available": False, "reason": str(exc)}


def compile_assembly_plan(
    blueprint: dict[str, Any],
    out_dir: str | Path,
    *,
    assemble_script: Path = DEFAULT_ASSEMBLE_SCRIPT,
    probe_live: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Generate 6-field task packets, dispatch manifest, and runnable shell plan for llm-assemble."""
    out_path = Path(out_dir)
    allowlist = _validate_owned_path_allowlist(blueprint)
    logger.info("assembly_plan_generation_started", extra={"agent_event": "assembly_plan_generation_started", "dry_run": dry_run, "agent_count": len(blueprint["agents"])})
    packets_dir = out_path / "packets"
    dispatch_dir = out_path / "dispatch"
    packets_dir.mkdir(parents=True, exist_ok=True)
    dispatch_dir.mkdir(parents=True, exist_ok=True)

    invariants = check_assembly_invariants(blueprint)
    agents_by_id = {a["id"]: a for a in blueprint["agents"]}
    packet_files: dict[str, str] = {}
    dispatch_nodes: list[dict[str, Any]] = []
    gate_pairs: list[dict[str, str]] = []

    script_lines: list[str] = [
        "#!/usr/bin/env bash",
        "set -euo pipefail",
        "",
        f"ASSEMBLE_PY={shlex.quote(str(assemble_script))}",
        f"WORKSPACE={shlex.quote(blueprint['workspace_root'])}",
        f"RUN_ROOT={shlex.quote(str(out_path / 'runs'))}",
        'LEDGER="$RUN_ROOT/ledger.jsonl"',
        'mkdir -p "$RUN_ROOT"',
        "",
    ]

    for s_idx, stage in enumerate(blueprint["stages"], start=1):
        script_lines.append(f"# --- Stage {s_idx}: {stage['name']} ({stage['id']}) ---")
        stage_cmds: list[str] = []
        for aid in stage["agent_ids"]:
            ag = agents_by_id.get(aid)
            if not ag:
                continue
            packet_path = packets_dir / f"{s_idx:02d}_{aid}.packet.md"
            packet_path.write_text(_render_six_field_packet(blueprint, stage, ag), encoding="utf-8")
            packet_files[aid] = str(packet_path)
            logger.info("assembly_packet_generated", extra={"agent_event": "assembly_packet_generated", "agent_id": aid, "packet_path": str(packet_path)})

            args: list[str] = [
                "python3",
                '"$ASSEMBLE_PY"',
                "run",
                "--backend",
                shlex.quote(ag["backend"]),
            ]
            if ag["model"]:
                args.extend(["--model", shlex.quote(ag["model"])])
            args.extend([
                "--effort",
                shlex.quote(ag["effort"]),
                "--mode",
                shlex.quote(ag["mode"]),
                "--workspace",
                '"$WORKSPACE"',
                "--prompt-file",
                shlex.quote(str(packet_path)),
                "--output-dir",
                f'"$RUN_ROOT/{aid}"',
                "--ledger",
                '"$LEDGER"',
            ])
            if ag["bounds"].get("timeout_sec"):
                args.extend(["--timeout", str(int(ag["bounds"]["timeout_sec"]))])
            if ag["bounds"].get("max_budget_usd") and ag["backend"] == "claude":
                args.extend(["--max-budget-usd", str(ag["bounds"]["max_budget_usd"])])
            for op in ag["owned_paths"]:
                args.extend(["--owned-path", shlex.quote(op)])
            if ag["critic_of"]:
                args.extend([
                    "--critic-of",
                    f'"$RUN_ROOT/{ag["critic_of"]}"',
                    "--result-format",
                    "review-json",
                ])
                gate_pairs.append({"builder": ag["critic_of"], "critic": aid})

            cmd_str = " ".join(args)
            stage_cmds.append(cmd_str)
            logger.info("assembly_command_synthesized", extra={"agent_event": "assembly_command_synthesized", "agent_id": aid, "dry_run": dry_run})

            node_entry: dict[str, Any] = {
                "stage_index": s_idx,
                "stage_id": stage["id"],
                "stage_name": stage["name"],
                "parallel": stage["parallel"],
                "agent_id": aid,
                "backend": ag["backend"],
                "model": ag["model"],
                "family": ag["family"],
                "effort": ag["effort"],
                "mode": ag["mode"],
                "owned_paths": ag["owned_paths"],
                "critic_of": ag["critic_of"],
                "packet_file": str(packet_path),
                "command": cmd_str,
            }
            if probe_live:
                node_entry["live_route_probe"] = probe_assemble_route(
                    backend=ag["backend"],
                    mode=ag["mode"],
                    effort=ag["effort"],
                    assemble_script=assemble_script,
                    dry_run=dry_run,
                )
            dispatch_nodes.append(node_entry)

        if stage["parallel"] and len(stage_cmds) > 1:
            if dry_run:
                for command in stage_cmds:
                    script_lines.extend(_comment_dry_run(f"{command} &"))
            else:
                for c in stage_cmds:
                    script_lines.append(f"{c} &")
                script_lines.append("wait")
        else:
            if dry_run:
                for command in stage_cmds:
                    script_lines.extend(_comment_dry_run(command))
            else:
                script_lines.extend(stage_cmds)
        script_lines.append("")

    if gate_pairs:
        script_lines.append("# --- Deterministic Cross-Family Done Gates ---")
        for pair in gate_pairs:
            gate_command = f'python3 "$ASSEMBLE_PY" gate --builder "$RUN_ROOT/{pair["builder"]}" --critic "$RUN_ROOT/{pair["critic"]}"'
            if dry_run:
                script_lines.extend(_comment_dry_run(gate_command))
            else:
                script_lines.append(gate_command)
        script_lines.append("")

    run_script_path = dispatch_dir / "run_assembly.sh"
    run_script_path.write_text("\n".join(script_lines), encoding="utf-8")
    try:
        os.chmod(run_script_path, 0o755)
    except OSError:
        pass

    manifest = {
        "assemble_script": str(assemble_script),
        "invariants": invariants,
        "nodes": dispatch_nodes,
        "gate_pairs": gate_pairs,
        "dry_run": dry_run,
        "owned_path_allowlist": allowlist,
        "run_script": str(run_script_path),
    }
    manifest_path = dispatch_dir / "dispatch_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    logger.info("assembly_plan_generation_finished", extra={"agent_event": "assembly_plan_generation_finished", "dry_run": dry_run, "packet_count": len(packet_files), "run_script": str(run_script_path)})

    return {
        "invariants": invariants,
        "packet_files": packet_files,
        "dispatch_manifest": str(manifest_path),
        "run_script": str(run_script_path),
        "gate_pairs": gate_pairs,
        "nodes": dispatch_nodes,
        "dry_run": dry_run,
    }
