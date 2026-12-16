"""Streamlined 5-command CLI for agent-foundry: plan, check, materialize, run, status."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

from .blueprint import BlueprintValidationError, load_and_validate_blueprint
from .compiler import materialize_modules
from .doctor_gate import check_plan_ready, inspect_workspace_agents
from .evolve import analyze_run_for_evolution, apply_evolution_to_plan, render_evolution_md
from .planner import plan_from_intent
from .registry import discover_modules, promote_module
from .runner import execute_plan
from .visualizer import (
    render_plan_mermaid,
    render_plan_tree,
    render_run_summary,
    render_workspace_status,
)


def _resolve_plan_input(
    target: str,
    workspace: Path,
    *,
    offline: bool,
    gear: str,
    owned_hints: list[str] | None,
    include_scout: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    p = Path(target)
    if p.exists() and p.is_file() and p.suffix.lower() == ".json":
        plan, _ = load_and_validate_blueprint(p, strict=True)
        return plan, {"planner_mode": "file", "source": str(p)}
    return plan_from_intent(
        target,
        workspace,
        use_llm=not offline,
        gear=gear,
        owned_hints=owned_hints,
        include_scout=include_scout,
    )


def cmd_plan(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve()
    gear = "modular" if args.modular else ("ephemeral" if args.ephemeral else "auto")
    plan, meta = plan_from_intent(
        args.intent,
        ws,
        use_llm=not args.offline,
        gear=gear,
        owned_hints=args.owned,
        include_scout=args.with_scout,
    )
    audit = check_plan_ready(plan)
    print(render_plan_tree(plan, audit))
    if meta.get("llm_fallback_reason"):
        print(f"  (참고: LLM 자동 분해 대신 오프라인 분해로 전환됨 — {meta['llm_fallback_reason']})")
    if args.mermaid:
        print()
        print(render_plan_mermaid(plan))
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\n플랜 저장 완료: {out_p}")
    return 0 if audit["gate_passed"] else 1


def cmd_check(args: argparse.Namespace) -> int:
    plan, errs = load_and_validate_blueprint(args.plan, strict=False)
    audit = check_plan_ready(plan, ledger_path=args.ledger)
    if errs:
        audit["gate_passed"] = False
        print(f"[형식 오류] {errs}")
    print(render_plan_tree(plan, audit))
    if args.json:
        print(json.dumps(audit, indent=2, ensure_ascii=False))
    return 0 if audit["gate_passed"] else 1


def cmd_materialize(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve()
    if args.promote:
        kind, mod_id = args.promote.split(":", 1) if ":" in args.promote else ("skill", args.promote)
        dst = promote_module(ws, kind, mod_id)
        print(f"공용 모듈 보관소로 승격 완료: {dst}")
        return 0

    if not args.plan:
        print("materialize에는 plan JSON 경로 또는 --promote가 필요합니다.", file=sys.stderr)
        return 2

    plan, _ = load_and_validate_blueprint(args.plan, strict=True)
    audit = check_plan_ready(plan)
    if not audit["gate_passed"]:
        print(render_plan_tree(plan, audit))
        return 1
    res = materialize_modules(plan, ws, force_modular=True)
    print(f"모듈 설치 완료: 에이전트 {len(res['agent_files'])}개, 재사용 스킬 {len(res['mounted_skills'])}개, 신규 스킬 {len(res['created_skills'])}개")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve()
    gear = "modular" if args.save_module else "auto"
    plan, meta = _resolve_plan_input(
        args.target,
        ws,
        offline=args.offline_plan,
        gear=gear,
        owned_hints=args.owned,
        include_scout=args.with_scout,
    )
    audit = check_plan_ready(plan)
    print(render_plan_tree(plan, audit))
    if not audit["gate_passed"]:
        return 1

    if args.save_module:
        materialize_modules(plan, ws, force_modular=True)

    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = Path(args.run_dir).resolve() if args.run_dir else (ws / "_workspace" / f"foundry-{ts}")
    summary = execute_plan(
        plan,
        ws,
        run_dir,
        dry_run=args.dry_run,
        max_retries=args.max_retries,
    )
    print()
    print(render_run_summary(summary))
    return 0 if summary["status"] in ("passed", "dry-run") else 1


def cmd_status(args: argparse.Namespace) -> int:
    ws = Path(args.workspace).resolve()
    discovered = discover_modules(ws)
    inspected = inspect_workspace_agents(ws, ledger_path=args.ledger)
    print(render_workspace_status(str(ws), discovered, inspected))
    return 0


def cmd_evolve(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    summary_path = run_dir / "run_summary.json"
    if not run_dir.is_dir():
        print(f"[진화 오류] 실행 폴더가 없습니다: {run_dir}", file=sys.stderr)
        return 2
    if not summary_path.is_file():
        print(f"[진화 오류] run_summary.json이 없습니다: {summary_path}", file=sys.stderr)
        return 2
    report = analyze_run_for_evolution(run_dir)
    if args.apply_to:
        try:
            added = apply_evolution_to_plan(args.apply_to, report["proposals"])
        except (OSError, ValueError) as exc:
            print(f"[진화 오류] 플랜 적용 실패: {exc}", file=sys.stderr)
            return 2
        report["applied_proposals"] = added
    output = json.dumps(report, indent=2, ensure_ascii=False) + "\n" if args.json else render_evolution_md(report)
    if args.out:
        out_path = Path(args.out)
        try:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(output, encoding="utf-8")
        except OSError as exc:
            print(f"[진화 오류] 결과 저장 실패: {exc}", file=sys.stderr)
            return 2
    else:
        print(output, end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="agent-foundry",
        description="의도 기반 에이전트 분리, 모듈 재사용, 사전 검문, llm-assemble 멀티모델 실스폰 도구",
    )
    sub = p.add_subparsers(dest="command", required=True)

    p_plan = sub.add_parser("plan", help="자연어 의도를 에이전트 팀과 소유 경로로 분리 설계")
    p_plan.add_argument("intent", help="수행하려는 작업 의도")
    p_plan.add_argument("--workspace", default=".", help="대상 작업 폴더")
    p_plan.add_argument("--out", default=None, help="플랜 JSON 저장 경로")
    p_plan.add_argument("--owned", action="append", default=[], help="배타적 쓰기 경로 힌트 (반복 가능)")
    p_plan.add_argument("--offline", action="store_true", help="LLM 호출 없이 오프라인 결정론 분해 사용")
    p_plan.add_argument("--modular", action="store_true", help="반복 재사용 모듈 모드로 지정")
    p_plan.add_argument("--ephemeral", action="store_true", help="단발 실행 모드로 지정")
    p_plan.add_argument("--with-scout", action="store_true", help="사전 탐색 에이전트 단계 포함")
    p_plan.add_argument("--mermaid", action="store_true", help="Mermaid 다이어그램 함께 출력")
    p_plan.set_defaults(func=cmd_plan)

    p_chk = sub.add_parser("check", help="스폰 전 agent-doctor 기준으로 경로 충돌·자가 비평·계약 검문")
    p_chk.add_argument("plan", help="검사할 플랜 JSON")
    p_chk.add_argument("--ledger", default=None, help="실사용 검증용 ledger.jsonl")
    p_chk.add_argument("--json", action="store_true", help="JSON으로 상세 결과 출력")
    p_chk.set_defaults(func=cmd_check)

    p_mat = sub.add_parser("materialize", help="플랜의 에이전트·스킬 모듈을 .claude/에 설치하거나 공용 승격")
    p_mat.add_argument("plan", nargs="?", default=None, help="설치할 플랜 JSON")
    p_mat.add_argument("--workspace", default=".", help="대상 작업 폴더")
    p_mat.add_argument("--promote", default=None, help="워크스페이스 모듈을 공용 승격 (예: skill:my-skill 또는 agent:my-agent)")
    p_mat.set_defaults(func=cmd_materialize)

    p_run = sub.add_parser("run", help="의도 또는 플랜을 검문 후 실제 llm-assemble로 멀티모델 스폰·교차비평 실행")
    p_run.add_argument("target", help="자연어 의도 또는 plan.json 파일 경로")
    p_run.add_argument("--workspace", default=".", help="대상 작업 폴더")
    p_run.add_argument("--run-dir", default=None, help="실행 패킷·결과 저장 폴더")
    p_run.add_argument("--owned", action="append", default=[], help="배타적 쓰기 경로 힌트 (반복 가능)")
    p_run.add_argument("--offline-plan", action="store_true", help="의도 분해 단계는 오프라인으로 빠르게 생성")
    p_run.add_argument("--with-scout", action="store_true", help="사전 탐색 단계 포함")
    p_run.add_argument("--save-module", action="store_true", help="실행 전 .claude/ 모듈로도 저장")
    p_run.add_argument("--dry-run", action="store_true", help="실제 스폰 없이 실행 명령과 패킷만 생성")
    p_run.add_argument("--max-retries", type=int, default=1, help="교차 비평 실패 시 자동 재수정 최대 횟수")
    p_run.set_defaults(func=cmd_run)

    p_st = sub.add_parser("status", help="현재 작업 폴더의 에이전트·스킬 모듈과 건강 상태 확인")
    p_st.add_argument("--workspace", default=".", help="대상 작업 폴더")
    p_st.add_argument("--ledger", default=None, help="실사용 검증용 ledger.jsonl")
    p_st.set_defaults(func=cmd_status)

    p_evolve = sub.add_parser("evolve", help="실행 기록을 분석해 반복 결함과 진화 원칙을 정리")
    p_evolve.add_argument("run_dir", help="run_summary.json과 runs/ 결과가 있는 실행 폴더")
    p_evolve.add_argument("--apply-to", default=None, help="진화 제안을 추가할 플랜 JSON")
    p_evolve.add_argument("--out", default=None, help="결과 저장 경로")
    p_evolve.add_argument("--json", action="store_true", help="JSON 형식으로 출력")
    p_evolve.set_defaults(func=cmd_evolve)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except BlueprintValidationError as exc:
        print(f"[플랜 오류] {exc}", file=sys.stderr)
        return 2
