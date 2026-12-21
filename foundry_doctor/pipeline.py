"""Unified one-shot build -> inspect -> prescribe -> cure -> spawn pipeline."""

from __future__ import annotations

import datetime as dt
import json
import logging
import subprocess
import sys
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from agent_doctor.cli import _write_outputs
from agent_doctor.merger import merge_mined
from agent_doctor.miner import mine_all
from agent_doctor.prescriber import prescribe_audit, render_prescriptions_md
from agent_doctor.scorer import load_benchmarks, score_and_aggregate
from agent_foundry.blueprint import load_and_validate_blueprint
from agent_foundry.compiler import materialize_modules
from agent_foundry.doctor_gate import check_plan_ready
from agent_foundry.planner import plan_from_intent
from agent_foundry.runner import execute_plan
from agent_foundry.visualizer import render_plan_tree

from .autofix import cure_workspace_scaffold

logger = logging.getLogger("foundry_doctor.pipeline")


@dataclass
class ForgeConfig:
    target: str
    workspace: str
    out_dir: str | None = None
    offline: bool = False
    owned_hints: list[str] = field(default_factory=list)
    with_scout: bool = False
    design_threshold: float = 76.0
    auto_cure: bool = True
    execute: bool = False
    dry_run_spawn: bool = False
    timeout_sec: int = 120
    max_steps: int = 8
    max_retries: int = 1


@dataclass
class ForgeResult:
    trace_id: str
    status: str
    workspace: str
    out_dir: str
    blueprint_path: str
    blueprint_gate_passed: bool
    materialized_agents: list[str]
    doctor_summary: dict[str, Any]
    agent_scores: list[dict[str, Any]]
    design_gate_passed: bool
    auto_cure_applied: bool
    tests_passed: bool
    test_summary: str
    spawn_summary: dict[str, Any] | None
    artifacts: dict[str, str]


@dataclass
class CureResult:
    trace_id: str
    status: str
    workspace: str
    out_dir: str
    mode: str
    dry_run: bool
    before_avg_design: float
    after_avg_design: float
    delta_design: float
    actions: list[dict[str, Any]]
    agent_deltas: list[dict[str, Any]]
    repair_blueprint_path: str | None
    spawn_summary: dict[str, Any] | None
    artifacts: dict[str, str]


def _append_audit_log(out_dir: Path, trace_id: str, event: str, payload: dict[str, Any]) -> None:
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        rec = {
            "ts": dt.datetime.now(tz=dt.timezone.utc).isoformat(),
            "trace_id": trace_id,
            "event": event,
            **payload,
        }
        with (out_dir / "audit.log").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError as exc:
        logger.warning("Failed to append audit.log (%s): %s", trace_id, exc)


def _resolve_plan(cfg: ForgeConfig, ws: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    p = Path(cfg.target)
    if p.exists() and p.is_file() and p.suffix.lower() == ".json":
        plan, _ = load_and_validate_blueprint(p, strict=True)
        return plan, {"planner_mode": "file", "source": str(p)}
    return plan_from_intent(
        cfg.target,
        ws,
        use_llm=not cfg.offline,
        gear="modular",
        owned_hints=cfg.owned_hints,
        include_scout=cfg.with_scout,
    )


def _run_workspace_tests(ws: Path, timeout_sec: int = 120) -> tuple[bool, str]:
    tests_dir = ws / "tests"
    if not tests_dir.is_dir():
        return True, "no tests/ directory"
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=str(ws),
            capture_output=True,
            text=True,
            timeout=max(10, timeout_sec),
            check=False,
        )
        tail = "\n".join((proc.stdout + "\n" + proc.stderr).strip().splitlines()[-12:])
        return proc.returncode == 0, tail
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"test runner error: {exc}"


def _extract_agent_scores(audit: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for ag in audit.get("live_agents", []):
        sc = ag.get("score", {})
        axes = sc.get("axes", {})
        design_total = float(
            sc.get(
                "design_total",
                round(
                    axes.get("contract_determinism", 0.0)
                    + axes.get("control_safety", 0.0)
                    + axes.get("observability_recovery", 0.0)
                    + axes.get("harness_modularity", 0.0),
                    1,
                ),
            )
        )
        design_fails = [
            c["id"]
            for c in sc.get("checks", [])
            if c.get("status") == "FAIL"
            and c["id"] not in ("spawn_proof", "file_commits", "activity", "live_running", "log_freshness")
        ]
        rows.append({
            "candidate_id": ag.get("candidate_id"),
            "agent_name": ag.get("agent_name"),
            "kind": ag.get("kind"),
            "rel_path": ag.get("rel_path"),
            "design_total": design_total,
            "maturity_usage": float(axes.get("maturity_usage", 0.0)),
            "total": float(sc.get("total", 0.0)),
            "tier": sc.get("tier", "D"),
            "axes": axes,
            "design_fails": design_fails,
            "warnings": ag.get("warnings", []),
        })
    return rows


def audit_pipeline(
    roots: list[str | Path],
    *,
    out_dir: str | Path,
    include_home: bool = False,
    include_drafts: bool = True,
    include_warn: bool = True,
    top_n: int | None = None,
    machine_label: str | None = None,
    export_candidates: str | Path | None = None,
    hso_scan_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run deterministic 5-axis agent-doctor audit + prescriptions + Foundry blueprint invariant checks."""
    trace_id = f"fd-audit-{uuid.uuid4().hex[:8]}"
    root_paths = [Path(r).resolve() for r in roots]
    out_path = Path(out_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)
    hso_path = Path(hso_scan_path).expanduser().resolve() if hso_scan_path else None
    _append_audit_log(out_path, trace_id, "audit_start", {"roots": [str(p) for p in root_paths], "include_drafts": include_drafts, "hso": str(hso_path) if hso_path else None})

    mined = mine_all(roots=root_paths, include_home=include_home, machine_label=machine_label, hso_scan_path=hso_path)
    cand_text = json.dumps(mined, ensure_ascii=False, indent=2)
    (out_path / "candidates.json").write_text(cand_text, encoding="utf-8")
    if export_candidates:
        exp = Path(export_candidates).resolve()
        exp.parent.mkdir(parents=True, exist_ok=True)
        exp.write_text(cand_text, encoding="utf-8")

    bench = load_benchmarks(None)
    audit = score_and_aggregate(mined, verdicts=None, benchmarks=bench, include_drafts=include_drafts)
    written = _write_outputs(audit, out_path)

    prescriptions = prescribe_audit(audit, include_warn=include_warn, top_n=top_n)
    rx_md = render_prescriptions_md(prescriptions)
    rx_md_path = out_path / "prescriptions.md"
    rx_json_path = out_path / "prescriptions.json"
    rx_md_path.write_text(rx_md, encoding="utf-8")
    rx_json_path.write_text(json.dumps(prescriptions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Also check any Foundry blueprints under each root
    blueprint_checks: list[dict[str, Any]] = []
    for rp in root_paths:
        bp_dir = rp / "blueprints"
        if bp_dir.is_dir():
            for bp_file in sorted(bp_dir.glob("*.json")):
                try:
                    bp, errs = load_and_validate_blueprint(bp_file, strict=False)
                    chk = check_plan_ready(bp)
                    blueprint_checks.append({
                        "file": str(bp_file),
                        "gate_passed": bool(chk["gate_passed"] and not errs),
                        "errors": errs,
                        "avg_design_readiness": chk["summary"]["avg_design_readiness"],
                    })
                except Exception as exc:
                    blueprint_checks.append({"file": str(bp_file), "gate_passed": False, "errors": [str(exc)]})

    hso_bridge: dict[str, Any] | None = None
    if hso_path and hso_path.is_file():
        try:
            hso_raw = json.loads(hso_path.read_text(encoding="utf-8"))
            hs = hso_raw.get("summary") or {}
            hso_bridge = {
                "hso_schema_version": hso_raw.get("schema_version"),
                "app_binary_drift_count": int(hs.get("app_binary_drift_count") or 0),
                "s4_used_artifacts_count": int(hs.get("s4_used_artifacts_count") or 0),
                "cross_runtime_protected_count": int(hs.get("cross_runtime_protected_count") or 0),
                "safe_global_slim_count": int(hs.get("safe_global_slim_count") or 0),
            }
        except Exception:
            hso_bridge = None

    agent_scores = _extract_agent_scores(audit)
    avg_design = round(sum(a["design_total"] for a in agent_scores) / max(1, len(agent_scores)), 1) if agent_scores else 0.0
    result = {
        "trace_id": trace_id,
        "roots": [str(p) for p in root_paths],
        "out_dir": str(out_path),
        "summary": audit["summary"],
        "avg_design_total": avg_design,
        "agent_scores": agent_scores,
        "prescriptions_summary": prescriptions["summary"],
        "blueprint_checks": blueprint_checks,
        "hso_bridge": hso_bridge,
        "artifacts": {
            **{k: str(v) for k, v in written.items()},
            "prescriptions_md": str(rx_md_path),
            "prescriptions_json": str(rx_json_path),
        },
        "audit": audit,
        "prescriptions": prescriptions,
    }
    _append_audit_log(
        out_path,
        trace_id,
        "audit_done",
        {"agents": len(agent_scores), "avg_design_total": avg_design, "prescriptions": prescriptions["summary"]["total_prescriptions"]},
    )
    return result


def forge_pipeline(cfg: ForgeConfig) -> ForgeResult:
    """One-shot Foundry plan -> check -> materialize+tests -> Doctor 5-axis verify -> optional cure & spawn."""
    trace_id = f"fd-forge-{uuid.uuid4().hex[:8]}"
    ws = Path(cfg.workspace).resolve()
    ws.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(cfg.out_dir).resolve() if cfg.out_dir else (ws / "_workspace" / f"foundry-doctor-{ts}")
    out_dir.mkdir(parents=True, exist_ok=True)
    _append_audit_log(out_dir, trace_id, "forge_start", {"target": cfg.target, "workspace": str(ws)})

    plan, _meta = _resolve_plan(cfg, ws)
    bp_audit = check_plan_ready(plan)
    (out_dir / "plan_tree.txt").write_text(render_plan_tree(plan, bp_audit) + "\n", encoding="utf-8")

    bp_dir = ws / "blueprints"
    bp_dir.mkdir(parents=True, exist_ok=True)
    bp_path = bp_dir / f"{plan['project_slug']}.json"
    bp_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not bp_audit["gate_passed"]:
        _append_audit_log(out_dir, trace_id, "forge_blocked_blueprint", {"invariants": bp_audit["invariants"]})
        return ForgeResult(
            trace_id=trace_id,
            status="blueprint_failed",
            workspace=str(ws),
            out_dir=str(out_dir),
            blueprint_path=str(bp_path),
            blueprint_gate_passed=False,
            materialized_agents=[],
            doctor_summary={},
            agent_scores=[],
            design_gate_passed=False,
            auto_cure_applied=False,
            tests_passed=False,
            test_summary="blocked before materialization",
            spawn_summary=None,
            artifacts={"plan_tree": str(out_dir / "plan_tree.txt"), "blueprint": str(bp_path)},
        )

    mat = materialize_modules(plan, ws, force_modular=True, scaffold_hygiene=True)
    mat_ids = sorted(mat["agent_files"].keys())
    _append_audit_log(out_dir, trace_id, "forge_materialized", {"agents": mat_ids, "tests": mat.get("created_tests", [])})

    audit_res = audit_pipeline([ws], out_dir=out_dir / "doctor", include_home=False, include_drafts=True, include_warn=True)
    scores = audit_res["agent_scores"]

    def _design_ok(rows: list[dict[str, Any]]) -> bool:
        if not rows:
            return False
        for r in rows:
            if r["agent_name"] in mat_ids or r["kind"] == "active-subagent":
                if r["design_total"] < cfg.design_threshold or r["design_fails"]:
                    return False
        return True

    auto_cure_applied = False
    if cfg.auto_cure and not _design_ok(scores):
        cure_workspace_scaffold(ws, audit_res["audit"], dry_run=False)
        auto_cure_applied = True
        audit_res = audit_pipeline([ws], out_dir=out_dir / "doctor", include_home=False, include_drafts=True, include_warn=True)
        scores = audit_res["agent_scores"]

    design_gate_passed = _design_ok(scores)
    tests_passed, test_summary = _run_workspace_tests(ws, timeout_sec=cfg.timeout_sec)

    spawn_summary: dict[str, Any] | None = None
    if cfg.execute or cfg.dry_run_spawn:
        spawn_summary = execute_plan(
            plan,
            ws,
            out_dir / "spawn",
            dry_run=cfg.dry_run_spawn and not cfg.execute,
            max_retries=cfg.max_retries,
        )

    status = "passed" if (design_gate_passed and tests_passed) else "needs_attention"
    if spawn_summary and spawn_summary.get("status") not in ("passed", "dry-run"):
        status = "spawn_failed"

    artifacts = {
        "blueprint": str(bp_path),
        "plan_tree": str(out_dir / "plan_tree.txt"),
        "manifest": str(mat.get("module_manifest", "")),
        **audit_res["artifacts"],
    }
    res = ForgeResult(
        trace_id=trace_id,
        status=status,
        workspace=str(ws),
        out_dir=str(out_dir),
        blueprint_path=str(bp_path),
        blueprint_gate_passed=True,
        materialized_agents=mat_ids,
        doctor_summary=audit_res["summary"],
        agent_scores=scores,
        design_gate_passed=design_gate_passed,
        auto_cure_applied=auto_cure_applied,
        tests_passed=tests_passed,
        test_summary=test_summary,
        spawn_summary=spawn_summary,
        artifacts=artifacts,
    )
    (out_dir / "forge_summary.json").write_text(json.dumps(asdict(res), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _append_audit_log(out_dir, trace_id, "forge_done", {"status": status, "design_gate_passed": design_gate_passed, "tests_passed": tests_passed})
    return res


def _render_cure_md(res: CureResult) -> str:
    lines = [
        "# foundry-doctor 수리 리포트",
        "",
        f"- Trace ID: `{res.trace_id}`",
        f"- 모드: `{res.mode}` (dry_run={res.dry_run})",
        f"- 평균 설계 점수(80점 만점): `{res.before_avg_design}` -> `{res.after_avg_design}` (변화: `{res.delta_design:+.1f}`)",
        f"- 적용 액션 수: `{len(res.actions)}`",
        "",
        "## 에이전트별 점수 변화",
    ]
    for d in res.agent_deltas:
        lines.append(
            f"- `{d['agent_name']}` ({d['rel_path']}): "
            f"설계 {d['before_design']}/80 -> {d['after_design']}/80 ({d['delta_design']:+.1f}) | "
            f"총점 {d['before_total']}/100 -> {d['after_total']}/100"
        )
    if not res.agent_deltas:
        lines.append("- 진단된 에이전트가 없습니다.")
    if res.repair_blueprint_path:
        lines.extend([
            "",
            "## 코드 에이전트 수리 블루프린트",
            f"- 생성 경로: `{res.repair_blueprint_path}`",
        ])
    return "\n".join(lines) + "\n"


def cure_pipeline(
    workspace: str | Path,
    *,
    out_dir: str | Path | None = None,
    mode: str = "scaffold",
    agent_filter: str | None = None,
    dry_run: bool = False,
    max_retries: int = 1,
) -> CureResult:
    """Before audit -> scaffold/spawn remediation -> After audit -> deterministic delta report."""
    trace_id = f"fd-cure-{uuid.uuid4().hex[:8]}"
    ws = Path(workspace).resolve()
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_path = Path(out_dir).resolve() if out_dir else (ws / "_workspace" / f"foundry-doctor-cure-{ts}")
    out_path.mkdir(parents=True, exist_ok=True)
    _append_audit_log(out_path, trace_id, "cure_start", {"workspace": str(ws), "mode": mode, "dry_run": dry_run})

    before = audit_pipeline([ws], out_dir=out_path / "before", include_home=False, include_drafts=True, include_warn=True)
    before_by_id = {r["candidate_id"]: r for r in before["agent_scores"]}

    fix_report = cure_workspace_scaffold(ws, before["audit"], dry_run=dry_run, agent_filter=agent_filter)
    spawn_summary: dict[str, Any] | None = None
    if mode == "spawn" and fix_report.get("repair_blueprint_path"):
        bp_path = Path(fix_report["repair_blueprint_path"])
        if bp_path.is_file():
            plan, _ = load_and_validate_blueprint(bp_path, strict=True)
            chk = check_plan_ready(plan)
            if chk["gate_passed"]:
                spawn_summary = execute_plan(plan, ws, out_path / "spawn", dry_run=dry_run, max_retries=max_retries)

    after = audit_pipeline([ws], out_dir=out_path / "after", include_home=False, include_drafts=True, include_warn=True)
    after_by_id = {r["candidate_id"]: r for r in after["agent_scores"]}

    deltas: list[dict[str, Any]] = []
    for cid in sorted(set(before_by_id.keys()) | set(after_by_id.keys())):
        b = before_by_id.get(cid, {})
        a = after_by_id.get(cid, {})
        bd = float(b.get("design_total", 0.0))
        ad = float(a.get("design_total", 0.0))
        deltas.append({
            "candidate_id": cid,
            "agent_name": a.get("agent_name") or b.get("agent_name") or cid,
            "rel_path": a.get("rel_path") or b.get("rel_path") or "",
            "before_design": bd,
            "after_design": ad,
            "delta_design": round(ad - bd, 1),
            "before_total": float(b.get("total", 0.0)),
            "after_total": float(a.get("total", 0.0)),
        })

    before_avg = before["avg_design_total"]
    after_avg = after["avg_design_total"]
    delta_avg = round(after_avg - before_avg, 1)

    report_json_path = out_path / "cure_report.json"
    report_md_path = out_path / "cure_report.md"
    res = CureResult(
        trace_id=trace_id,
        status="dry-run" if dry_run else ("improved" if delta_avg > 0 else "checked"),
        workspace=str(ws),
        out_dir=str(out_path),
        mode=mode,
        dry_run=dry_run,
        before_avg_design=before_avg,
        after_avg_design=after_avg,
        delta_design=delta_avg,
        actions=fix_report["actions"],
        agent_deltas=deltas,
        repair_blueprint_path=fix_report.get("repair_blueprint_path"),
        spawn_summary=spawn_summary,
        artifacts={
            "cure_report_json": str(report_json_path),
            "cure_report_md": str(report_md_path),
            "before_dashboard": before["artifacts"]["dashboard"],
            "after_dashboard": after["artifacts"]["dashboard"],
            "after_prescriptions": after["artifacts"]["prescriptions_md"],
        },
    )
    report_json_path.write_text(json.dumps(asdict(res), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report_md_path.write_text(_render_cure_md(res), encoding="utf-8")
    _append_audit_log(out_path, trace_id, "cure_done", {"before_avg": before_avg, "after_avg": after_avg, "delta": delta_avg})
    return res


def merge_pipeline(
    candidate_files: list[str | Path],
    *,
    out_dir: str | Path,
    include_drafts: bool = False,
    include_warn: bool = True,
    top_n: int | None = None,
) -> dict[str, Any]:
    """Merge multi-machine candidates.json snapshots (e.g. home + work MacBooks) into one unified audit."""
    trace_id = f"fd-merge-{uuid.uuid4().hex[:8]}"
    out_path = Path(out_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)
    mined_list = [json.loads(Path(f).read_text(encoding="utf-8")) for f in candidate_files]
    combined = merge_mined(mined_list) if len(mined_list) > 1 else mined_list[0]
    (out_path / "candidates-merged.json").write_text(json.dumps(combined, ensure_ascii=False, indent=2), encoding="utf-8")

    bench = load_benchmarks(None)
    audit = score_and_aggregate(combined, verdicts=None, benchmarks=bench, include_drafts=include_drafts)
    written = _write_outputs(audit, out_path)
    prescriptions = prescribe_audit(audit, include_warn=include_warn, top_n=top_n)
    rx_md_path = out_path / "prescriptions.md"
    rx_json_path = out_path / "prescriptions.json"
    rx_md_path.write_text(render_prescriptions_md(prescriptions), encoding="utf-8")
    rx_json_path.write_text(json.dumps(prescriptions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    agent_scores = _extract_agent_scores(audit)
    avg_design = round(sum(a["design_total"] for a in agent_scores) / max(1, len(agent_scores)), 1) if agent_scores else 0.0
    raw_machines = combined.get("machines") or ([combined["machine"]] if combined.get("machine") else [])
    machine_labels = [m["label"] if isinstance(m, dict) else str(m) for m in raw_machines]
    _append_audit_log(
        out_path,
        trace_id,
        "merge_done",
        {"inputs": len(candidate_files), "machines": machine_labels, "agents": len(agent_scores)},
    )
    return {
        "trace_id": trace_id,
        "inputs": [str(Path(f).resolve()) for f in candidate_files],
        "machines": machine_labels,
        "out_dir": str(out_path),
        "summary": audit["summary"],
        "avg_design_total": avg_design,
        "agent_scores": agent_scores,
        "prescriptions_summary": prescriptions["summary"],
        "artifacts": {
            **{k: str(v) for k, v in written.items()},
            "prescriptions_md": str(rx_md_path),
            "prescriptions_json": str(rx_json_path),
        },
    }
