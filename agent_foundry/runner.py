"""Real orchestrated spawner over llm-assemble (assemble.py run + gate + critique-fix retry loop)."""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import json
import logging
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from .assembler_bridge import DEFAULT_ASSEMBLE_SCRIPT, _render_six_field_packet
from .doctor_gate import check_plan_ready
from .registry import DEFAULT_LIBRARY_ROOT, resolve_skill_file
from .telemetry import new_trace_id, record_audit_event

logger = logging.getLogger("agent_foundry.runner")

FAILOVER_PATTERNS = re.compile(
    r"(?i)(401|oauth|token has expired|unauthorized|not logged in|quota exceeded|rate[ _-]?limit|command not found|enoent)"
)
SANDBOX_CRASH_PATTERNS = re.compile(
    r"(?i)(sigsegv|returncode\s*[:=]\s*-11|returncode\s+-11|metal\s+device|windowserver|operation not permitted.{0,40}(gpu|metal|keychain|device))"
)
SAFE_HOST_VERIFY_PREFIXES = ("python", "python3", "pytest", "node", "npm test")


def _record_run_event(
    audit_log_path: Path,
    trace_id: str,
    event: str,
    **fields: Any,
) -> dict[str, Any]:
    record = record_audit_event(audit_log_path, trace_id, event, **fields)
    logger.info(
        "run event",
        extra={"event": event, "trace_id": trace_id, "telemetry_fields": fields},
    )
    return record


def _load_json_if_exists(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _build_run_cmd(
    *,
    assemble_script: Path,
    agent: dict[str, Any],
    workspace: Path,
    packet_file: Path,
    output_dir: Path,
    ledger_file: Path,
    context_files: list[Path],
    critic_of_dir: Path | None = None,
) -> list[str]:
    cmd: list[str] = [
        sys.executable,
        str(assemble_script),
        "run",
        "--backend",
        agent["backend"],
    ]
    if agent.get("model"):
        cmd.extend(["--model", agent["model"]])
    cmd.extend([
        "--effort",
        agent.get("effort", "high"),
        "--mode",
        agent["mode"],
        "--workspace",
        str(workspace),
        "--prompt-file",
        str(packet_file),
        "--output-dir",
        str(output_dir),
        "--ledger",
        str(ledger_file),
    ])
    if agent["bounds"].get("timeout_sec"):
        cmd.extend(["--timeout", str(int(agent["bounds"]["timeout_sec"]))])
    if agent["bounds"].get("max_budget_usd") and agent["backend"] == "claude":
        cmd.extend(["--max-budget-usd", str(agent["bounds"]["max_budget_usd"])])
    for op in agent.get("owned_paths", []):
        cmd.extend(["--owned-path", op])
    for cf in context_files:
        if cf.exists():
            cmd.extend(["--context-file", str(cf)])
    if critic_of_dir is not None:
        cmd.extend([
            "--critic-of",
            str(critic_of_dir),
            "--result-format",
            "review-json",
        ])
    return cmd


def _collect_skill_context_files(
    agent: dict[str, Any],
    workspace: Path,
    library_root: Path,
    shared_contracts: list[str] | None = None,
) -> list[Path]:
    files: list[Path] = []
    for sid in agent.get("skill_ids", []):
        sf = resolve_skill_file(sid, workspace, library_root)
        if sf and sf.exists() and sf not in files:
            files.append(sf)
    for rel in shared_contracts or []:
        cp = workspace / rel
        if cp.exists() and cp.is_file() and cp not in files:
            files.append(cp)
    return files


def _run_subprocess(cmd: list[str], timeout_sec: int) -> dict[str, Any]:
    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=max(30, timeout_sec + 30),
            check=False,
        )
        return {
            "returncode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "duration_sec": round(time.monotonic() - t0, 2),
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "returncode": 124,
            "stdout": (exc.stdout or "") if isinstance(exc.stdout, str) else "",
            "stderr": f"timeout after {timeout_sec}s",
            "duration_sec": round(time.monotonic() - t0, 2),
        }


def _extract_critic_findings(critic_dir: Path) -> str:
    rep = _load_json_if_exists(critic_dir / "report.json") or {}
    structured = rep.get("structured_output") if isinstance(rep.get("structured_output"), dict) else {}
    findings = structured.get("findings") or []
    lines: list[str] = ["## Critic Findings to Fix"]
    if structured.get("summary"):
        lines.append(f"- Critic summary: {structured['summary']}")
    for f in findings:
        if isinstance(f, dict):
            lines.append(
                f"- [{f.get('severity', 'major')}] {f.get('file', '?')}:{f.get('line', '?')} — "
                f"{f.get('title', '')}: {f.get('evidence', '')} | "
                f"Fix: {f.get('recommendation', f.get('fix', ''))}"
            )
    if len(lines) == 1:
        lines.append("- Gate failed. Re-check all requirements, verification tests, and edge cases.")
    return "\n".join(lines) + "\n"


def _is_failover_trigger(result: dict[str, Any], rep: dict[str, Any]) -> str | None:
    if result.get("returncode", 0) == 0:
        return None
    blob = " ".join(
        str(x or "")
        for x in (
            result.get("stderr"),
            rep.get("error_excerpt"),
            rep.get("stderr_excerpt"),
            rep.get("failure_class"),
        )
    )
    m = FAILOVER_PATTERNS.search(blob)
    return m.group(0) if m else None


def _run_host_verification(agent: dict[str, Any], workspace: Path, out_dir: Path) -> dict[str, Any] | None:
    cmds = [str(c).strip() for c in agent.get("verification_commands") or [] if str(c).strip()]
    safe_cmds = [c for c in cmds if any(c.startswith(pfx) for pfx in SAFE_HOST_VERIFY_PREFIXES)]
    if not safe_cmds:
        return None
    records: list[dict[str, Any]] = []
    env = dict(os.environ)
    tmp_dir = out_dir / ".host_tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    env["TMPDIR"] = str(tmp_dir)
    for cmd_str in safe_cmds[:3]:
        t0 = time.monotonic()
        try:
            argv = shlex.split(cmd_str)
            if argv and argv[0] in ("python", "python3"):
                argv[0] = sys.executable
            proc = subprocess.run(
                argv,
                cwd=str(workspace),
                env=env,
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
            records.append({
                "command": cmd_str,
                "returncode": proc.returncode,
                "duration_sec": round(time.monotonic() - t0, 2),
                "stdout_tail": "\n".join(proc.stdout.strip().splitlines()[-15:]),
                "stderr_tail": "\n".join(proc.stderr.strip().splitlines()[-15:]),
            })
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            records.append({
                "command": cmd_str,
                "returncode": -1,
                "duration_sec": round(time.monotonic() - t0, 2),
                "stdout_tail": "",
                "stderr_tail": str(exc),
            })

    summary = {
        "agent_id": agent["id"],
        "all_passed": all(r["returncode"] == 0 for r in records),
        "checks": records,
    }
    (out_dir / "host_verification.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_lines = [
        f"# Host Pre-Critic Verification Snapshot (`{agent['id']}`)",
        "",
        f"- All verification commands passed on host: `{summary['all_passed']}`",
        "",
    ]
    for r in records:
        md_lines.extend([
            f"## `{r['command']}` (exit={r['returncode']}, {r['duration_sec']}s)",
            "```text",
            (r["stdout_tail"] + ("\n" + r["stderr_tail"] if r["stderr_tail"] else "")).strip() or "(no output)",
            "```",
            "",
        ])
    (out_dir / "host_verification.md").write_text("\n".join(md_lines), encoding="utf-8")
    return summary


def _blocking_finding_fingerprint(critic_dir: Path) -> set[tuple[str, str, str]]:
    rep = _load_json_if_exists(critic_dir / "report.json") or {}
    structured = rep.get("structured_output") if isinstance(rep.get("structured_output"), dict) else {}
    out: set[tuple[str, str, str]] = set()
    for f in structured.get("findings") or []:
        if not isinstance(f, dict):
            continue
        sev = str(f.get("severity") or "major").strip().lower()
        if sev in ("critical", "major", "high", "blocking"):
            out.add((
                str(f.get("file") or "").strip().lower(),
                str(f.get("category") or "").strip().lower(),
                str(f.get("title") or "").strip().lower(),
            ))
    return out


def _detect_retry_circuit_breaker(
    c_dir: Path,
    prev_c_dir: Path | None,
    last_builder_res: dict[str, Any] | None,
    host_verif: dict[str, Any] | None,
) -> tuple[str | None, str | None]:
    rep = _load_json_if_exists(c_dir / "report.json") or {}
    blob = json.dumps(rep.get("structured_output") or {}, ensure_ascii=False)
    if host_verif:
        blob += " " + json.dumps(host_verif, ensure_ascii=False)
    if SANDBOX_CRASH_PATTERNS.search(blob):
        return (
            "environment_sandbox_crash",
            "Sandbox/hardware crash detected (e.g. SIGSEGV/-11/GPU); run hardware-bound step on host outside sandbox.",
        )
    if prev_c_dir is not None:
        cur_fp = _blocking_finding_fingerprint(c_dir)
        prev_fp = _blocking_finding_fingerprint(prev_c_dir)
        applied = (last_builder_res or {}).get("applied_files") or []
        if cur_fp and cur_fp == prev_fp and not applied:
            return (
                "stalled_no_progress",
                "Identical blocking findings with zero applied files on retry; stopping unproductive retry loop.",
            )
    return None, None


def _spawn_one_agent(
    *,
    plan: dict[str, Any],
    stage: dict[str, Any],
    agent: dict[str, Any],
    workspace: Path,
    run_dir: Path,
    attempt: int,
    extra_feedback: str | None,
    builder_dirs: dict[str, Path],
    assemble_script: Path,
    library_root: Path,
    dry_run: bool,
    audit_log_path: Path | None = None,
    trace_id: str | None = None,
    allow_failover: bool = True,
    run_host_verification: bool = True,
    preflight: dict[str, Any] | None = None,
    _is_failover: bool = False,
) -> dict[str, Any]:
    aid = agent["id"]
    suffix = f"_retry{attempt}" if attempt > 0 else ""
    if _is_failover:
        suffix += "_failover"
    out_dir = run_dir / "runs" / f"{aid}{suffix}"
    out_dir.mkdir(parents=True, exist_ok=True)
    packets_dir = run_dir / "packets"
    packets_dir.mkdir(parents=True, exist_ok=True)
    ledger_file = run_dir / "ledger.jsonl"

    pkt_text = _render_six_field_packet(plan, stage, agent)
    if extra_feedback:
        pkt_text += "\n" + extra_feedback
    pkt_file = packets_dir / f"{stage['id']}_{aid}{suffix}.packet.md"
    pkt_file.write_text(pkt_text, encoding="utf-8")

    context_files = _collect_skill_context_files(
        agent,
        workspace,
        library_root,
        shared_contracts=plan.get("shared_contracts"),
    )
    critic_target_dir: Path | None = None
    if agent.get("critic_of"):
        critic_target_dir = builder_dirs.get(agent["critic_of"])
        # Attach builder's applied files + host verification snapshot so critic observes real ground truth
        if critic_target_dir:
            brep = _load_json_if_exists(critic_target_dir / "report.json") or {}
            for rel in brep.get("applied_files") or brep.get("touched_files") or []:
                fp = workspace / rel
                if fp.exists() and fp.is_file() and fp not in context_files:
                    context_files.append(fp)
            hv_md = critic_target_dir / "host_verification.md"
            if hv_md.is_file() and hv_md not in context_files:
                context_files.append(hv_md)

    cmd = _build_run_cmd(
        assemble_script=assemble_script,
        agent=agent,
        workspace=workspace,
        packet_file=pkt_file,
        output_dir=out_dir,
        ledger_file=ledger_file,
        context_files=context_files,
        critic_of_dir=critic_target_dir,
    )

    if dry_run:
        return {
            "agent_id": aid,
            "stage_id": stage["id"],
            "attempt": attempt,
            "mode": agent["mode"],
            "backend": agent["backend"],
            "family": agent["family"],
            "output_dir": str(out_dir),
            "packet_file": str(pkt_file),
            "command": cmd,
            "status": "dry-run",
            "returncode": 0,
            "duration_sec": 0.0,
        }

    timeout_sec = int(agent["bounds"].get("timeout_sec") or 480)
    if audit_log_path is not None and trace_id is not None:
        _record_run_event(
            audit_log_path, trace_id, "agent_spawned",
            agent_id=aid, stage_id=stage["id"], attempt=attempt,
            status="started", output_dir=str(out_dir),
        )
    try:
        res = _run_subprocess(cmd, timeout_sec)
    except BaseException as exc:
        if audit_log_path is not None and trace_id is not None:
            _record_run_event(
                audit_log_path, trace_id, "agent_finished",
                agent_id=aid, stage_id=stage["id"], attempt=attempt,
                status="interrupted", error_type=type(exc).__name__,
            )
        raise
    rep = _load_json_if_exists(out_dir / "report.json") or {}
    result = {
        "agent_id": aid,
        "stage_id": stage["id"],
        "attempt": attempt,
        "mode": agent["mode"],
        "backend": agent["backend"],
        "family": agent["family"],
        "output_dir": str(out_dir),
        "packet_file": str(pkt_file),
        "command": cmd,
        "status": rep.get("status") or ("completed" if res["returncode"] == 0 else "failed"),
        "returncode": res["returncode"],
        "duration_sec": res["duration_sec"],
        "applied_files": rep.get("applied_files") or [],
        "stderr": res["stderr"].strip()[:400],
    }
    if audit_log_path is not None and trace_id is not None:
        _record_run_event(
            audit_log_path, trace_id, "agent_finished",
            agent_id=aid, stage_id=stage["id"], attempt=attempt,
            status=result["status"], returncode=result["returncode"],
        )

    # Automatic cross-family auth/quota failover (once per spawn)
    failover_reason = _is_failover_trigger(result, rep)
    if allow_failover and not _is_failover and failover_reason:
        try:
            from foundry_doctor.preflight import select_cross_family_fallback

            fallback = select_cross_family_fallback(agent, plan, preflight=preflight)
        except Exception:
            fallback = None
        if fallback:
            if audit_log_path is not None and trace_id is not None:
                _record_run_event(
                    audit_log_path, trace_id, "agent_failover",
                    agent_id=aid,
                    from_backend=agent["backend"],
                    to_backend=fallback["backend"],
                    to_family=fallback["family"],
                    reason=failover_reason,
                )
            cloned = dict(agent)
            cloned["backend"] = fallback["backend"]
            cloned["model"] = fallback["model"]
            cloned["family"] = fallback["family"]
            fb_res = _spawn_one_agent(
                plan=plan,
                stage=stage,
                agent=cloned,
                workspace=workspace,
                run_dir=run_dir,
                attempt=attempt,
                extra_feedback=extra_feedback,
                builder_dirs=builder_dirs,
                assemble_script=assemble_script,
                library_root=library_root,
                dry_run=dry_run,
                audit_log_path=audit_log_path,
                trace_id=trace_id,
                allow_failover=False,
                run_host_verification=run_host_verification,
                preflight=preflight,
                _is_failover=True,
            )
            fb_res["failover_from"] = {
                "backend": agent["backend"],
                "family": agent["family"],
                "reason": failover_reason,
            }
            return fb_res

    # Host pre-critic verification snapshot for successful write builders
    if run_host_verification and not dry_run and agent["mode"] == "write" and result["returncode"] == 0:
        hv = _run_host_verification(agent, workspace, out_dir)
        if hv is not None:
            result["host_verification"] = hv

    return result


def _run_gate(assemble_script: Path, builder_dir: Path, critic_dir: Path, *, dry_run: bool) -> dict[str, Any]:
    cmd = [
        sys.executable,
        str(assemble_script),
        "gate",
        "--builder",
        str(builder_dir),
        "--critic",
        str(critic_dir),
    ]
    if dry_run:
        return {"passed": True, "status": "dry-run", "command": cmd, "output": {}}
    res = _run_subprocess(cmd, 60)
    parsed: dict[str, Any] = {}
    try:
        parsed = json.loads(res["stdout"]) if res["stdout"].strip() else {}
    except json.JSONDecodeError:
        parsed = {"raw_stdout": res["stdout"].strip()[:400]}
    return {
        "passed": res["returncode"] == 0 and parsed.get("gate", "pass") == "pass",
        "returncode": res["returncode"],
        "command": cmd,
        "output": parsed,
        "stderr": res["stderr"].strip()[:300],
    }


def _execute_plan(
    plan: dict[str, Any],
    workspace_root: str | Path,
    run_dir: str | Path,
    *,
    dry_run: bool = False,
    max_retries: int = 1,
    assemble_script: Path = DEFAULT_ASSEMBLE_SCRIPT,
    library_root: Path | None = None,
    allow_failover: bool = True,
    run_host_verification: bool = True,
    preflight: dict[str, Any] | None = None,
    _trace_id: str | None = None,
) -> dict[str, Any]:
    """Run pre-spawn doctor gate, execute all stages via assemble.py, and run critique-fix retry loop."""
    ws = Path(workspace_root).resolve()
    rdir = Path(run_dir).resolve()
    rdir.mkdir(parents=True, exist_ok=True)
    trace_id = _trace_id or new_trace_id()
    audit_log_path = rdir / "audit.log"
    lib = library_root or DEFAULT_LIBRARY_ROOT

    _record_run_event(
        audit_log_path,
        trace_id,
        "run_started",
        workspace=str(ws),
        run_dir=str(rdir),
        dry_run=dry_run,
    )

    audit = check_plan_ready(plan)
    _record_run_event(
        audit_log_path,
        trace_id,
        "gate_evaluated",
        gate="doctor",
        passed=bool(audit["gate_passed"]),
    )
    if not audit["gate_passed"]:
        summary = {
            "status": "blocked_by_doctor_gate",
            "started_at": dt.datetime.now(tz=dt.timezone.utc).isoformat(),
            "workspace": str(ws),
            "run_dir": str(rdir),
            "trace_id": trace_id,
            "audit_log": str(audit_log_path),
            "audit": audit,
            "executions": [],
            "gates": [],
        }
        (rdir / "run_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        _record_run_event(audit_log_path, trace_id, "run_finished", status=summary["status"])
        return summary

    agents_by_id = {a["id"]: a for a in plan["agents"]}
    stage_by_agent: dict[str, dict[str, Any]] = {}
    for st in plan["stages"]:
        for aid in st["agent_ids"]:
            stage_by_agent[aid] = st

    builder_dirs: dict[str, Path] = {}
    builder_results: dict[str, dict[str, Any]] = {}
    critic_dirs: dict[str, Path] = {}
    executions: list[dict[str, Any]] = []
    stage_failed = False

    for st in plan["stages"]:
        if stage_failed:
            break
        st_agents = [agents_by_id[aid] for aid in st["agent_ids"] if aid in agents_by_id]
        if st.get("parallel") and len(st_agents) > 1 and not dry_run:
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(st_agents)) as pool:
                futs = [
                    pool.submit(
                        _spawn_one_agent,
                        plan=plan,
                        stage=st,
                        agent=ag,
                        workspace=ws,
                        run_dir=rdir,
                        attempt=0,
                        extra_feedback=None,
                        builder_dirs=builder_dirs,
                        assemble_script=assemble_script,
                        library_root=lib,
                        dry_run=dry_run,
                        audit_log_path=audit_log_path,
                        trace_id=trace_id,
                        allow_failover=allow_failover,
                        run_host_verification=run_host_verification,
                        preflight=preflight,
                    )
                    for ag in st_agents
                ]
                stage_results = [f.result() for f in futs]
        else:
            stage_results = [
                _spawn_one_agent(
                    plan=plan,
                    stage=st,
                    agent=ag,
                    workspace=ws,
                    run_dir=rdir,
                    attempt=0,
                    extra_feedback=None,
                    builder_dirs=builder_dirs,
                    assemble_script=assemble_script,
                    library_root=lib,
                    dry_run=dry_run,
                    audit_log_path=audit_log_path,
                    trace_id=trace_id,
                    allow_failover=allow_failover,
                    run_host_verification=run_host_verification,
                    preflight=preflight,
                )
                for ag in st_agents
            ]

        for r in stage_results:
            executions.append(r)
            if dry_run:
                _record_run_event(
                    audit_log_path, trace_id, "agent_spawned",
                    agent_id=r["agent_id"], stage_id=r["stage_id"],
                    attempt=r["attempt"], status=r["status"],
                    returncode=r["returncode"],
                )
            ag = agents_by_id[r["agent_id"]]
            if ag["mode"] == "write":
                builder_dirs[ag["id"]] = Path(r["output_dir"])
                builder_results[ag["id"]] = r
            if ag.get("critic_of"):
                critic_dirs[ag["id"]] = Path(r["output_dir"])
            if r["returncode"] != 0:
                stage_failed = True

    # Deterministic cross-family gates + automatic critique-fix retry loop
    gates: list[dict[str, Any]] = []
    all_gates_passed = not stage_failed
    for ag in plan["agents"]:
        target_id = ag.get("critic_of")
        if not target_id or target_id not in builder_dirs or ag["id"] not in critic_dirs:
            continue
        b_dir = builder_dirs[target_id]
        c_dir = critic_dirs[ag["id"]]
        prev_c_dir: Path | None = None
        last_b_res: dict[str, Any] | None = builder_results.get(target_id)
        cb_code: str | None = None
        cb_reason: str | None = None
        g_res = _run_gate(assemble_script, b_dir, c_dir, dry_run=dry_run)
        _record_run_event(
            audit_log_path,
            trace_id,
            "gate_evaluated",
            gate="critic",
            builder=target_id,
            critic=ag["id"],
            passed=bool(g_res["passed"]),
            attempt=0,
        )
        attempt = 0

        while not dry_run and not g_res["passed"] and attempt < max_retries:
            host_v = _load_json_if_exists(b_dir / "host_verification.json")
            cb_code, cb_reason = _detect_retry_circuit_breaker(c_dir, prev_c_dir, last_b_res, host_v)
            if cb_code:
                _record_run_event(
                    audit_log_path,
                    trace_id,
                    "circuit_breaker_tripped",
                    builder=target_id,
                    critic=ag["id"],
                    code=cb_code,
                    reason=cb_reason,
                    attempt=attempt,
                )
                break

            attempt += 1
            _record_run_event(
                audit_log_path,
                trace_id,
                "retry_triggered",
                builder=target_id,
                critic=ag["id"],
                attempt=attempt,
            )
            feedback = _extract_critic_findings(c_dir)
            builder_ag = agents_by_id[target_id]
            b_retry = _spawn_one_agent(
                plan=plan,
                stage=stage_by_agent[target_id],
                agent=builder_ag,
                workspace=ws,
                run_dir=rdir,
                attempt=attempt,
                extra_feedback=feedback,
                builder_dirs=builder_dirs,
                assemble_script=assemble_script,
                library_root=lib,
                dry_run=False,
                audit_log_path=audit_log_path,
                trace_id=trace_id,
                allow_failover=allow_failover,
                run_host_verification=run_host_verification,
                preflight=preflight,
            )
            executions.append(b_retry)
            last_b_res = b_retry
            b_dir = Path(b_retry["output_dir"])
            builder_dirs[target_id] = b_dir
            if b_retry["returncode"] != 0:
                break

            prev_c_dir = c_dir
            c_retry = _spawn_one_agent(
                plan=plan,
                stage=stage_by_agent[ag["id"]],
                agent=ag,
                workspace=ws,
                run_dir=rdir,
                attempt=attempt,
                extra_feedback=None,
                builder_dirs=builder_dirs,
                assemble_script=assemble_script,
                library_root=lib,
                dry_run=False,
                audit_log_path=audit_log_path,
                trace_id=trace_id,
                allow_failover=allow_failover,
                run_host_verification=run_host_verification,
                preflight=preflight,
            )
            executions.append(c_retry)
            c_dir = Path(c_retry["output_dir"])
            critic_dirs[ag["id"]] = c_dir
            if c_retry["returncode"] != 0:
                break
            g_res = _run_gate(assemble_script, b_dir, c_dir, dry_run=False)
            _record_run_event(
                audit_log_path,
                trace_id,
                "gate_evaluated",
                gate="critic",
                builder=target_id,
                critic=ag["id"],
                passed=bool(g_res["passed"]),
                attempt=attempt,
            )

        gate_entry: dict[str, Any] = {
            "builder": target_id,
            "critic": ag["id"],
            "attempts": attempt + 1,
            "passed": g_res["passed"],
            "detail": g_res,
        }
        if cb_code:
            gate_entry["circuit_breaker"] = cb_code
            gate_entry["circuit_breaker_reason"] = cb_reason
        gates.append(gate_entry)
        if not g_res["passed"]:
            all_gates_passed = False

    final_status = "dry-run" if dry_run else ("passed" if all_gates_passed else "failed")
    summary = {
        "status": final_status,
        "finished_at": dt.datetime.now(tz=dt.timezone.utc).isoformat(),
        "workspace": str(ws),
        "run_dir": str(rdir),
        "trace_id": trace_id,
        "audit_log": str(audit_log_path),
        "ledger": str(rdir / "ledger.jsonl"),
        "executions": executions,
        "gates": gates,
    }
    (rdir / "run_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _record_run_event(audit_log_path, trace_id, "run_finished", status=final_status)
    return summary


def execute_plan(
    plan: dict[str, Any],
    workspace_root: str | Path,
    run_dir: str | Path,
    *,
    dry_run: bool = False,
    max_retries: int = 1,
    assemble_script: Path = DEFAULT_ASSEMBLE_SCRIPT,
    library_root: Path | None = None,
    allow_failover: bool = True,
    run_host_verification: bool = True,
    preflight: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run a plan and retain a failure audit event if execution raises."""
    trace_id = new_trace_id()
    audit_log_path = Path(run_dir).resolve() / "audit.log"
    try:
        return _execute_plan(
            plan,
            workspace_root,
            run_dir,
            dry_run=dry_run,
            max_retries=max_retries,
            assemble_script=assemble_script,
            library_root=library_root,
            allow_failover=allow_failover,
            run_host_verification=run_host_verification,
            preflight=preflight,
            _trace_id=trace_id,
        )
    except BaseException as exc:
        _record_run_event(
            audit_log_path,
            trace_id,
            "run_finished",
            status="interrupted",
            error_type=type(exc).__name__,
        )
        raise
