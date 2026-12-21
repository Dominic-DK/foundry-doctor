"""Unified CLI for foundry-doctor (forge, audit, cure, install, mcp, foundry, doctor)."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from agent_doctor import cli as doctor_cli
from agent_foundry import cli as foundry_cli

from . import __version__
from .installer import install_runtimes, install_status
from .mcp_server import serve_stdio
from .pipeline import ForgeConfig, audit_pipeline, cure_pipeline, forge_pipeline, merge_pipeline
from .preflight import check_runtime_preflight


def _cmd_forge(args: argparse.Namespace) -> int:
    cfg = ForgeConfig(
        target=args.target,
        workspace=args.workspace,
        out_dir=args.out,
        offline=args.offline,
        owned_hints=args.owned,
        with_scout=args.with_scout,
        design_threshold=args.design_threshold,
        auto_cure=not args.no_auto_cure,
        execute=args.execute,
        dry_run_spawn=args.dry_run_spawn,
        max_retries=args.max_retries,
    )
    res = forge_pipeline(cfg)
    if args.json:
        print(json.dumps(asdict(res), indent=2, ensure_ascii=False))
    else:
        print(f"[foundry-doctor] forge 완료 ({res.status}) | trace={res.trace_id}")
        print(f"  - 블루프린트 검문: {'PASS' if res.blueprint_gate_passed else 'FAIL'} ({res.blueprint_path})")
        print(f"  - 생성 에이전트: {', '.join(res.materialized_agents) or '없음'}")
        for a in res.agent_scores:
            print(
                f"  - {a['agent_name']} ({a['kind']}): 설계 {a['design_total']}/80.0 | "
                f"성숙도 {a['maturity_usage']}/20.0 | 총점 {a['total']}/100 (Tier {a['tier']})"
            )
        print(f"  - 단위 계약 테스트: {'PASS' if res.tests_passed else 'FAIL'}")
        if res.artifacts.get("dashboard"):
            print(f"  - 대시보드: {res.artifacts['dashboard']}")
    return 0 if res.status == "passed" else 1


def _cmd_audit(args: argparse.Namespace) -> int:
    roots = args.root or ["."]
    res = audit_pipeline(
        roots,
        out_dir=args.out,
        include_home=args.include_home,
        include_drafts=not args.fleet,
        include_warn=args.include_warn,
        top_n=args.top,
        machine_label=args.machine,
        export_candidates=args.export_candidates,
        hso_scan_path=args.hso,
    )
    if args.json:
        out_obj = {k: v for k, v in res.items() if k not in ("audit", "prescriptions")}
        print(json.dumps(out_obj, indent=2, ensure_ascii=False))
    else:
        print(
            f"[foundry-doctor] audit 완료 | 에이전트 {len(res['agent_scores'])}개 | "
            f"평균 설계점수 {res['avg_design_total']}/80.0 | 처방 {res['prescriptions_summary']['total_prescriptions']}건"
        )
        for a in res["agent_scores"]:
            print(
                f"  - {a['agent_name']} ({a['rel_path']}): 설계 {a['design_total']}/80.0 | "
                f"성숙도 {a['maturity_usage']}/20.0 | 총점 {a['total']}/100 (Tier {a['tier']})"
            )
        print(f"  - 대시보드: {res['artifacts']['dashboard']}")
        print(f"  - 처방서: {res['artifacts']['prescriptions_md']}")
    return 0


def _cmd_cure(args: argparse.Namespace) -> int:
    res = cure_pipeline(
        args.workspace,
        out_dir=args.out,
        mode=args.mode,
        agent_filter=args.agent,
        dry_run=args.dry_run,
        max_retries=args.max_retries,
    )
    if args.json:
        print(json.dumps(asdict(res), indent=2, ensure_ascii=False))
    else:
        print(
            f"[foundry-doctor] cure 완료 ({res.status}) | "
            f"평균 설계점수 {res.before_avg_design}/80.0 -> {res.after_avg_design}/80.0 ({res.delta_design:+.1f})"
        )
        for d in res.agent_deltas:
            print(
                f"  - {d['agent_name']}: 설계 {d['before_design']}/80.0 -> {d['after_design']}/80.0 ({d['delta_design']:+.1f})"
            )
        print(f"  - 리포트: {res.artifacts['cure_report_md']}")
    return 0


def _cmd_install(args: argparse.Namespace) -> int:
    if args.status:
        st = install_status()
        print(json.dumps(st, indent=2, ensure_ascii=False))
        return 0
    rep = install_runtimes(args.runtime, uninstall=args.uninstall, dry_run=args.dry_run)
    print(json.dumps(rep, indent=2, ensure_ascii=False))
    return 0


def _cmd_mcp(_args: argparse.Namespace) -> int:
    return serve_stdio()


def _cmd_preflight(args: argparse.Namespace) -> int:
    res = check_runtime_preflight()
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(f"[foundry-doctor] preflight | cross_family_ready={res['cross_family_ready']} | families={', '.join(res['available_families']) or 'none'}")
        for b in res["backends"]:
            st = "OK" if b["healthy"] else "UNAVAILABLE"
            print(f"  - {b['backend']} ({b['family']}): {st} | bin={b['binary_ok']} | cred={b['credential_hint']} | ver={b['version'] or '-'}")
    return 0 if res["cross_family_ready"] else 1


def _cmd_merge(args: argparse.Namespace) -> int:
    res = merge_pipeline(
        args.candidates,
        out_dir=args.out,
        include_drafts=args.include_drafts,
        include_warn=args.include_warn,
        top_n=args.top,
    )
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(
            f"[foundry-doctor] merge 완료 | 머신 {len(res['machines'])}대 ({', '.join(res['machines'])}) | "
            f"에이전트 {len(res['agent_scores'])}개 | 평균 설계점수 {res['avg_design_total']}/80.0"
        )
        print(f"  - 통합 대시보드: {res['artifacts']['dashboard']}")
        print(f"  - NDA 대시보드: {res['artifacts']['dashboard_nda']}")
        print(f"  - 통합 처방서: {res['artifacts']['prescriptions_md']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="foundry-doctor",
        description="Unified multi-runtime agent-foundry + agent-doctor one-shot build, inspect, and cure pipeline.",
    )
    p.add_argument("--version", action="version", version=f"foundry-doctor {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    pf = sub.add_parser("forge", help="One-shot plan -> gate -> materialize+tests -> doctor 5-axis verify -> optional spawn.")
    pf.add_argument("target", help="Natural-language intent or blueprint JSON path.")
    pf.add_argument("--workspace", default=".", help="Target workspace directory.")
    pf.add_argument("--out", default=None, help="Output directory for audit & forge artifacts.")
    pf.add_argument("--offline", action="store_true", help="Use deterministic offline intent planner.")
    pf.add_argument("--owned", action="append", default=[], help="Exclusive owned path hints (repeatable).")
    pf.add_argument("--with-scout", action="store_true", help="Include read-only scout stage.")
    pf.add_argument("--design-threshold", type=float, default=76.0, help="Minimum design score out of 80.0.")
    pf.add_argument("--no-auto-cure", action="store_true", help="Disable automatic scaffold remediation pass.")
    pf.add_argument("--execute", action="store_true", help="Execute multi-model spawn via llm-assemble.")
    pf.add_argument("--dry-run-spawn", action="store_true", help="Generate spawn packets without running models.")
    pf.add_argument("--max-retries", type=int, default=1, help="Max critic-feedback retry loops.")
    pf.add_argument("--json", action="store_true", help="Print JSON summary.")
    pf.set_defaults(func=_cmd_forge)

    pa = sub.add_parser("audit", help="Run 5-axis agent-doctor audit, prescriptions, and blueprint invariant checks.")
    pa.add_argument("--root", action="append", default=[], help="Repository or workspace root to audit (repeatable).")
    pa.add_argument("--out", default="./_workspace/foundry-doctor-audit", help="Output directory.")
    pa.add_argument("--fleet", action="store_true", help="Fleet mode: filter untouched subagent drafts like agent-doctor scan.")
    pa.add_argument("--include-home", action="store_true", help="Include home agent ecosystems (~/.claude, ~/.codex, etc.).")
    pa.add_argument("--include-warn", action="store_true", default=True, help="Include WARN checks in prescriptions.")
    pa.add_argument("--top", type=int, default=None, help="Limit prescriptions to top N agents.")
    pa.add_argument("--machine", default=None, help="Machine label.")
    pa.add_argument("--export-candidates", default=None, help="Optional extra path to export candidates.json for cross-machine merge.")
    pa.add_argument("--hso", default=None, help="Optional HSO v2.1/v3.0 scan JSON to merge cross-runtime S4 telemetry into maturity scoring.")
    pa.add_argument("--json", action="store_true", help="Print JSON summary.")
    pa.set_defaults(func=_cmd_audit)

    pc = sub.add_parser("cure", help="Before audit -> scaffold/spawn cure -> After audit score delta report.")
    pc.add_argument("--workspace", default=".", help="Workspace directory to cure.")
    pc.add_argument("--out", default=None, help="Output directory.")
    pc.add_argument("--mode", choices=["scaffold", "spawn"], default="scaffold", help="Remediation mode.")
    pc.add_argument("--agent", default=None, help="Optional filter for a specific agent.")
    pc.add_argument("--dry-run", action="store_true", help="Preview remediation actions without modifying files.")
    pc.add_argument("--max-retries", type=int, default=1, help="Max critic-feedback retries in spawn mode.")
    pc.add_argument("--json", action="store_true", help="Print JSON summary.")
    pc.set_defaults(func=_cmd_cure)

    pi = sub.add_parser("install", help="Install, inspect, or uninstall local runtime registrations.")
    pi.add_argument("--runtime", choices=["all", "agy", "claude", "codex", "gemini"], default="all")
    pi.add_argument("--all", action="store_true", help="Alias for --runtime all.")
    pi.add_argument("--status", action="store_true", help="Show local installation status.")
    pi.add_argument("--uninstall", action="store_true", help="Remove local registrations.")
    pi.add_argument("--dry-run", action="store_true", help="Preview installation steps.")
    pi.set_defaults(func=_cmd_install)

    pm = sub.add_parser("mcp", help="Start optional zero-dependency JSON-RPC 2.0 stdio MCP server.")
    pm.set_defaults(func=_cmd_mcp)

    pp = sub.add_parser("preflight", help="Check local Claude, Codex, and Antigravity CLI/credential readiness.")
    pp.add_argument("--json", action="store_true", help="Print JSON summary.")
    pp.set_defaults(func=_cmd_preflight)

    pmg = sub.add_parser("merge", help="Merge multi-machine candidates.json snapshots into one unified audit & NDA dashboard.")
    pmg.add_argument("candidates", nargs="+", help="One or more candidates.json files (e.g. home-mac.json work-mac.json).")
    pmg.add_argument("--out", default="./_workspace/foundry-doctor-merged", help="Output directory.")
    pmg.add_argument("--include-drafts", action="store_true", help="Include untouched declarative subagent drafts.")
    pmg.add_argument("--include-warn", action="store_true", default=True, help="Include WARN checks in prescriptions.")
    pmg.add_argument("--top", type=int, default=None, help="Limit prescriptions to top N agents.")
    pmg.add_argument("--json", action="store_true", help="Print JSON summary.")
    pmg.set_defaults(func=_cmd_merge)

    return p


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] == "foundry":
        return int(foundry_cli.main(raw[1:]))
    if raw and raw[0] == "doctor":
        return int(doctor_cli.main(raw[1:]))
    parser = build_parser()
    args = parser.parse_args(raw)
    return int(args.func(args))
