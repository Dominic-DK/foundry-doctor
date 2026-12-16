"""Non-destructive deterministic scaffold healer and repair blueprint generator."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from agent_doctor.prescriber import prescribe_audit

FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)
logger = logging.getLogger(__name__)


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    return cleaned or "workspace"


def _render_smoke_test(agent_name: str, rel_path: str, kind: str) -> str:
    safe_cls = "".join(p.capitalize() for p in re.split(r"[^a-zA-Z0-9]+", agent_name) if p) or "Agent"
    if kind == "active-subagent":
        return f'''"""Deterministic contract test for subagent `{agent_name}`."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT_FILE = ROOT / "{rel_path}"
SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_-]{{20,}}|gh[pos]_[A-Za-z0-9]{{20,}}|github_pat_[A-Za-z0-9_]{{20,}}|"
    r"xox[a-z]-[A-Za-z0-9-]{{20,}}|AIza[0-9A-Za-z_-]{{30,}}|AKIA[0-9A-Z]{{16}})"
)


class Test{safe_cls}Contract(unittest.TestCase):
    def test_subagent_spec_contract(self) -> None:
        self.assertTrue(AGENT_FILE.is_file(), f"Missing subagent file: {{AGENT_FILE}}")
        text = AGENT_FILE.read_text(encoding="utf-8")
        self.assertGreaterEqual(len(text.splitlines()), 45, "Subagent spec must be at least 45 lines.")
        self.assertRegex(text, r"(?i)(model:|tools:)")
        self.assertRegex(text, r"(?i)(입출력|schema|contract|출력)")
        self.assertRegex(text, r"(?i)(금지|timeout|max_steps|상한|제약)")
        self.assertRegex(text, r"(?i)(검증|verify|test|check)")
        self.assertIsNone(SECRET_RE.search(text), "Hardcoded secret pattern found.")


if __name__ == "__main__":
    unittest.main()
'''
    return f'''"""Deterministic hygiene & syntax test for code agent `{agent_name}`."""

from __future__ import annotations

import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT_FILE = ROOT / "{rel_path}"
SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_-]{{20,}}|gh[pos]_[A-Za-z0-9]{{20,}}|github_pat_[A-Za-z0-9_]{{20,}}|"
    r"xox[a-z]-[A-Za-z0-9-]{{20,}}|AIza[0-9A-Za-z_-]{{30,}}|AKIA[0-9A-Z]{{16}})"
)


class Test{safe_cls}Hygiene(unittest.TestCase):
    def test_agent_file_exists_and_clean(self) -> None:
        self.assertTrue(AGENT_FILE.is_file(), f"Missing agent file: {{AGENT_FILE}}")
        text = AGENT_FILE.read_text(encoding="utf-8")
        self.assertIsNone(SECRET_RE.search(text), "Hardcoded secret pattern found.")
        if AGENT_FILE.suffix == ".py":
            ast.parse(text, filename=str(AGENT_FILE))


if __name__ == "__main__":
    unittest.main()
'''


def _upgrade_declarative_agent_markdown(
    agent_path: Path,
    agent_name: str,
    failing_ids: set[str],
) -> tuple[bool, list[str]]:
    """Non-destructively append missing frontmatter/sections to a declarative `.md` subagent."""
    if not agent_path.is_file() or agent_path.suffix.lower() != ".md":
        return False, []

    original = agent_path.read_text(encoding="utf-8")
    text = original
    changes: list[str] = []

    m = FRONTMATTER_RE.match(text)
    if m:
        fm = m.group(1)
        body = text[m.end():]
        fm_lines = fm.splitlines()
        if not re.search(r"(?m)^name\s*:", fm):
            fm_lines.insert(0, f"name: {agent_name}")
            changes.append("frontmatter:name")
        if not re.search(r"(?m)^description\s*:", fm):
            fm_lines.append(f'description: "{agent_name} 전문 서브에이전트"')
            changes.append("frontmatter:description")
        if "model_tools" in failing_ids or not re.search(r"(?m)^model\s*:", fm):
            if not re.search(r"(?m)^model\s*:", fm):
                fm_lines.append("model: sonnet")
                changes.append("frontmatter:model")
        if "model_tools" in failing_ids or not re.search(r"(?m)^tools\s*:", fm):
            if not re.search(r"(?m)^tools\s*:", fm):
                fm_lines.append("tools: Read, Grep, Glob, Edit, Write, Bash")
                changes.append("frontmatter:tools")
        text = "---\n" + "\n".join(fm_lines) + "\n---\n" + body
    else:
        header = (
            "---\n"
            f"name: {agent_name}\n"
            f'description: "{agent_name} 전문 서브에이전트"\n'
            "model: sonnet\n"
            "tools: Read, Grep, Glob, Edit, Write, Bash\n"
            "---\n\n"
        )
        text = header + text
        changes.append("frontmatter:added")

    append_blocks: list[str] = []
    if "role_clarity" in failing_ids or not re.search(r"(?i)(역할|목표|role|purpose)", text):
        append_blocks.append(
            "## 역할 및 목표\n"
            f"- 담당 에이전트: `{agent_name}`\n"
            "- 책임: 지정된 입력 범위 내에서 결정론적으로 작업을 수행하고 검증 가능한 산출물을 남긴다.\n"
            "- 완료 기준: 명시된 출력 계약과 완료 검증 명령이 모두 통과해야 작업을 종료한다.\n"
        )
        changes.append("section:role_clarity")

    if "io_contract" in failing_ids or not re.search(r"(?i)(output|schema|json|입출력|출력|contract)", text):
        append_blocks.append(
            "## 입출력 계약\n"
            "- 입력 스키마: 작업 목표(goal), 허용 경로(owned_paths), 제약 조건(constraints)이 포함된 구조화 요청\n"
            "- 출력 스키마: JSON 또는 구조화 마크다운 보고서(status, changed_files, evidence, verification_results)\n"
            "- 산출물 경로: `_workspace/" + agent_name + ".md`\n"
            "- 필수 필드 누락 시 작업을 완료 처리하지 않고 누락 항목과 원인을 명시한다.\n"
        )
        changes.append("section:io_contract")

    if "bounds_rules" in failing_ids or not re.search(r"(?i)(금지|반드시|never|must not|limit|max|상한|제약|guardrail)", text):
        append_blocks.append(
            "## 실행 상한 및 금지 규칙\n"
            "- 최대 실행 시간(timeout): 600초\n"
            "- 최대 스텝(max_steps): 24회\n"
            "- 금지: 배정된 소유 경로 외부 파일 수정, 하드코딩된 시크릿·토큰 출력, 검증 없는 완료 선언.\n"
            "- 금지: 원인 확인 없이 파괴적 명령을 반복 실행하는 동작.\n"
        )
        changes.append("section:bounds_rules")

    if "verification" in failing_ids or not re.search(r"(?i)(검증|verify|test|check|증거|근거)", text):
        append_blocks.append(
            "## 완료 검증 및 근거 기준\n"
            "- 검증 명령: `python3 -m unittest discover -s tests -v`\n"
            "- 모든 변경은 실행 결과와 파일 근거를 함께 제시하고, 실패 시 원인·재현 조건을 기록한다.\n"
            "- 교차 비평 피드백이 도착하면 지적된 결함만 정확히 수정한 뒤 검증 명령을 재실행한다.\n"
        )
        changes.append("section:verification")

    if append_blocks:
        text = text.rstrip() + "\n\n" + "\n".join(append_blocks)

    if len(text.splitlines()) < 48:
        text = text.rstrip() + (
            "\n\n## 관측 및 복구 방침\n"
            f"- 실행 로그 경로: `_workspace/logs/{agent_name}.jsonl`\n"
            "- 일시적 환경 오류는 제한 횟수 내에서만 재시도하고, 영구 오류는 상태와 근거를 기록한 뒤 안전하게 중단한다.\n"
            "- 재실행 시 기존 산출물과 변경 이력을 먼저 확인해 중복 작업을 방지한다.\n\n"
            "## 실행 절차 체크리스트\n"
            "1. 입력 계약과 허용 파일 범위를 먼저 검증한다.\n"
            "2. 최소 변경 단위로 구현 또는 점검을 수행한다.\n"
            "3. 완료 검증 명령을 실행해 통과 여부를 확인한다.\n"
            "4. 출력 스키마에 맞춰 변경 내역과 근거를 보고한다.\n"
        )
        changes.append("section:spec_depth")

    if not text.endswith("\n"):
        text += "\n"

    if text == original:
        return False, []
    return True, changes if changes else ["normalized"]


def _build_repair_blueprint(
    workspace: Path,
    code_agents: list[dict[str, Any]],
    prescriptions_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    slug = _slugify(workspace.name)
    agents: list[dict[str, Any]] = []
    skills: list[dict[str, Any]] = [
        {
            "id": "doctor-repair-builder",
            "description": "agent-doctor 처방 프롬프트를 기반으로 코드 에이전트의 결함을 최소 변경으로 수리한다.",
            "principles": [
                {"rule": "처방된 결함 축(계약·상한·관측·복구)만 정확히 보강한다.", "why": "무관한 리팩토링으로 회귀를 만들지 않기 위함"},
                {"rule": "수정 직후 단위 테스트와 정적 검증을 반드시 실행한다.", "why": "수리 결과의 결정론적 통과를 증명하기 위함"},
            ],
            "steps": [
                "처방 항목과 대상 파일의 기존 구조를 읽는다.",
                "입출력 스키마, 실행 상한, 구조화 로깅, 예외 복구 중 누락된 항목만 보강한다.",
                "회귀 테스트를 실행하고 결과를 JSON 보고서로 반환한다.",
            ],
            "triggers": {"should_trigger": ["에이전트 수리", "닥터 처방 적용"], "near_miss_do_not_trigger": ["단순 문서 질문"]},
        },
        {
            "id": "cross-critic",
            "description": "타 모델 패밀리 읽기 전용 비평가로 수리 결과의 회귀와 계약 누락을 교차 검증한다.",
            "principles": [
                {"rule": "읽기 전용으로만 검증하며 파일을 직접 수정하지 않는다.", "why": "빌더와 비평가의 책임을 분리하기 위함"},
            ],
            "steps": [
                "변경된 파일과 테스트 실행 결과를 점검한다.",
                "결함이 있으면 파일·라인·근거를 포함한 findings를 반환한다.",
            ],
            "triggers": {"should_trigger": ["수리 결과 비평"], "near_miss_do_not_trigger": ["직접 코드 작성"]},
        },
    ]

    builder_ids: list[str] = []
    critic_ids: list[str] = []
    for idx, ag in enumerate(code_agents, start=1):
        cid = ag["candidate_id"]
        rx = prescriptions_by_id.get(cid, {})
        rel_path = ag["rel_path"]
        stem = _slugify(Path(rel_path).stem)
        bid = f"repair-{stem}-{idx}"
        krid = f"critic-{stem}-{idx}"
        builder_ids.append(bid)
        critic_ids.append(krid)
        rx_prompt = str(rx.get("repair_prompt") or f"{rel_path}의 FAIL 항목을 수리하세요.")
        agents.append({
            "id": bid,
            "role_title": f"{ag['agent_name']} 수리 빌더",
            "summary": f"{rel_path}의 agent-doctor FAIL 처방을 적용한다: {rx_prompt[:240]}",
            "archetype": "minimalist-loop",
            "kind": "active-subagent",
            "backend": "claude",
            "model": "sonnet",
            "family": "anthropic",
            "effort": "high",
            "mode": "write",
            "owned_paths": [rel_path],
            "skill_ids": ["doctor-repair-builder"],
            "critic_of": None,
            "io_contract": {
                "input_schema": "agent-doctor prescription JSON & target source file",
                "output_schema": "JSON summary(changed_files, fixed_checks, test_results)",
                "artifact_pattern": f"_workspace/{bid}.md",
            },
            "bounds": {
                "timeout_sec": 600,
                "max_steps": 24,
                "max_budget_usd": 3.0,
                "forbidden_actions": ["소유 경로 외 파일 수정 금지", "하드코딩 시크릿 추가 금지"],
            },
            "observability": {
                "log_path": f"_workspace/logs/{bid}.jsonl",
                "recovery_policy": "테스트 실패 시 1회 원인 분석 후 재수정, 불가 시 오류 로그 기록 후 중단",
            },
            "verification_commands": ["python3 -m unittest discover -s tests -v"],
            "has_unit_test": True,
        })
        agents.append({
            "id": krid,
            "role_title": f"{ag['agent_name']} 교차 비평가",
            "summary": f"{bid}가 수리한 {rel_path}를 타 모델 패밀리 읽기 전용으로 교차 검증한다.",
            "archetype": "harness-architect",
            "kind": "active-subagent",
            "backend": "codex-exec",
            "model": "gpt-5.4",
            "family": "openai",
            "effort": "high",
            "mode": "read-only",
            "owned_paths": [],
            "skill_ids": ["cross-critic"],
            "critic_of": bid,
            "io_contract": {
                "input_schema": f"diff of {rel_path} and test execution log",
                "output_schema": "JSON verdict(verdict: pass|fail, findings: [...])",
                "artifact_pattern": f"_workspace/{krid}.json",
            },
            "bounds": {
                "timeout_sec": 300,
                "max_steps": 16,
                "max_budget_usd": 2.0,
                "forbidden_actions": ["파일 생성·수정·삭제 금지"],
            },
            "observability": {
                "log_path": f"_workspace/logs/{krid}.jsonl",
                "recovery_policy": "증거 부족 시 fail 판정 및 재검증 요구",
            },
            "verification_commands": ["python3 -m unittest discover -s tests -v"],
            "has_unit_test": True,
        })

    return {
        "schema_version": "agent-foundry/v1",
        "project_name": f"{workspace.name} Doctor Repair Team",
        "project_slug": f"repair-{slug}",
        "domain": "agent-remediation",
        "goal": f"{workspace.name}의 agent-doctor 진단 결함을 처방 기반으로 수리하고 교차 검증한다.",
        "team_pattern": "generator-critic",
        "execution_mode": "subagent",
        "gear": "modular",
        "agents": agents,
        "skills": skills,
        "stages": [
            {"name": "repair-build", "parallel": len(builder_ids) > 1, "agent_ids": builder_ids},
            {"name": "repair-critic", "parallel": len(critic_ids) > 1, "agent_ids": critic_ids},
        ],
        "evolution_history": [],
    }


def cure_workspace_scaffold(
    workspace: Path,
    audit: dict[str, Any],
    *,
    dry_run: bool = False,
    agent_filter: str | None = None,
    trace_id: str | None = None,
) -> dict[str, Any]:
    """Deterministically repair missing hygiene, contract tests, and declarative specs without harming business code."""
    trace_fields = {"trace_id": trace_id} if trace_id else {}
    logger.info("scaffold_heal_started", extra={"agent_event": "scaffold_heal_started", "dry_run": dry_run, **trace_fields})
    try:
        ws = workspace.resolve()
    except OSError:
        logger.exception("scaffold_workspace_resolution_failed", extra={"agent_event": "scaffold_workspace_resolution_failed", **trace_fields})
        ws = workspace.absolute()

    def write_text_safely(path: Path, content: str, *, step: str) -> bool:
        try:
            path.write_text(content, encoding="utf-8")
            logger.info("scaffold_file_written", extra={"agent_event": "scaffold_file_written", "step": step, "path": str(path), **trace_fields})
            return True
        except OSError:
            logger.exception("scaffold_file_write_failed", extra={"agent_event": "scaffold_file_write_failed", "step": step, "path": str(path), **trace_fields})
            return False

    rx_report = prescribe_audit(audit, include_warn=True, agent_filter=agent_filter)
    rx_by_id = {item["candidate_id"]: item for item in rx_report.get("agents", [])}

    actions: list[dict[str, Any]] = []
    repair_blueprint_path: str | None = None
    code_agents_needing_code_fix: list[dict[str, Any]] = []

    # 1) Workspace-level hygiene files (non-destructive)
    env_example = ws / ".env.example"
    if not env_example.exists():
        actions.append({"kind": "create_env_example", "path": str(env_example), "applied": not dry_run})
        if not dry_run:
            actions[-1]["applied"] = write_text_safely(env_example,
                "# Example environment variables for local agents (never commit real secrets)\n"
                "FOUNDRY_DOCTOR_HOOK=1\n",
                step="create_env_example",
            )

    readme = ws / "README.md"
    if not readme.exists():
        actions.append({"kind": "create_readme", "path": str(readme), "applied": not dry_run})
        if not dry_run:
            actions[-1]["applied"] = write_text_safely(readme,
                f"# {ws.name}\n\n"
                "Agent workspace managed and verified with foundry-doctor.\n\n"
                "## Verification\n\n"
                "```bash\n"
                "python3 -m unittest discover -s tests -v\n"
                "```\n",
                step="create_readme",
            )

    # 2) Per-agent targeted non-destructive repairs
    tests_dir = ws / "tests"
    for ag in audit.get("live_agents", []):
        cid = ag.get("candidate_id", "")
        if agent_filter and cid not in rx_by_id:
            continue
        rel_path = ag.get("rel_path", "")
        if not rel_path or rel_path.startswith("~"):
            continue
        target_file = ws / rel_path
        if not target_file.is_file():
            continue

        checks = ag.get("score", {}).get("checks", [])
        failing_ids = {
            c["id"]
            for c in checks
            if c.get("status") in ("FAIL", "WARN")
            and c["id"] not in ("spawn_proof", "file_commits", "activity", "live_running", "log_freshness")
        }
        kind = ag.get("kind", "")

        # Declarative subagent markdown upgrade
        if kind == "active-subagent" and target_file.suffix.lower() == ".md" and failing_ids:
            try:
                changed, change_tags = _upgrade_declarative_agent_markdown(target_file, ag["agent_name"], failing_ids)
            except (OSError, UnicodeError) as exc:
                logger.exception("scaffold_agent_upgrade_failed", extra={"agent_event": "scaffold_agent_upgrade_failed", "agent_id": cid, "path": str(target_file), **trace_fields})
                actions.append({"kind": "repair_error", "agent_id": cid, "path": str(target_file), "error": str(exc), "applied": False})
                changed, change_tags = False, []
            if changed:
                applied = False
                if not dry_run:
                    try:
                        upgraded = _render_upgraded_text(target_file, ag["agent_name"], failing_ids)
                        applied = write_text_safely(target_file, upgraded, step="upgrade_declarative_agent")
                    except (OSError, UnicodeError) as exc:
                        logger.exception("scaffold_agent_upgrade_write_failed", extra={"agent_event": "scaffold_agent_upgrade_write_failed", "agent_id": cid, "path": str(target_file), **trace_fields})
                        actions.append({"kind": "repair_error", "agent_id": cid, "path": str(target_file), "error": str(exc), "applied": False})
                actions.append({
                    "kind": "upgrade_declarative_agent",
                    "agent_id": cid,
                    "path": str(target_file),
                    "changes": change_tags,
                    "applied": not dry_run and applied,
                })

        # Missing corresponding unit/contract test
        if "unit_test" in failing_ids:
            stem = Path(rel_path).stem.replace("-", "_")
            test_path = tests_dir / f"test_{stem}.py"
            if not test_path.exists():
                action = {
                    "kind": "create_contract_test",
                    "agent_id": cid,
                    "path": str(test_path),
                    "applied": False,
                }
                actions.append(action)
                if not dry_run:
                    try:
                        tests_dir.mkdir(parents=True, exist_ok=True)
                        action["applied"] = write_text_safely(test_path, _render_smoke_test(ag["agent_name"], rel_path, kind), step="create_contract_test")
                    except OSError as exc:
                        logger.exception("scaffold_test_creation_failed", extra={"agent_event": "scaffold_test_creation_failed", "agent_id": cid, "path": str(test_path), **trace_fields})
                        actions.append({"kind": "repair_error", "agent_id": cid, "path": str(test_path), "error": str(exc), "applied": False})

        # Code loop agent with code-level defects -> queue for Foundry repair blueprint
        code_defects = failing_ids.intersection(
            {"schema_contract", "execution_bounds", "safety_guardrails", "observability", "error_handling", "implementation_depth"}
        )
        if kind == "loop-agent" and code_defects:
            code_agents_needing_code_fix.append(ag)

    if code_agents_needing_code_fix:
        action = {
            "kind": "generate_repair_blueprint",
            "path": None,
            "target_agents": [a["rel_path"] for a in code_agents_needing_code_fix],
            "applied": False,
        }
        try:
            logger.info("repair_blueprint_generation_started", extra={"agent_event": "repair_blueprint_generation_started", "target_count": len(code_agents_needing_code_fix), **trace_fields})
            bp = _build_repair_blueprint(ws, code_agents_needing_code_fix, rx_by_id)
            bp_dir = ws / "blueprints"
            bp_file = bp_dir / f"repair_{_slugify(ws.name)}.json"
            action["path"] = str(bp_file)
            actions.append(action)
            if dry_run:
                repair_blueprint_path = str(bp_file)
            else:
                bp_dir.mkdir(parents=True, exist_ok=True)
                serialized = json.dumps(bp, indent=2, ensure_ascii=False) + "\n"
                if write_text_safely(bp_file, serialized, step="write_repair_blueprint"):
                    action["applied"] = True
                    repair_blueprint_path = str(bp_file)
            logger.info("repair_blueprint_generation_finished", extra={"agent_event": "repair_blueprint_generation_finished", "path": repair_blueprint_path, "applied": action["applied"], **trace_fields})
        except (OSError, TypeError, ValueError) as exc:
            logger.exception("repair_blueprint_generation_failed", extra={"agent_event": "repair_blueprint_generation_failed", "target_count": len(code_agents_needing_code_fix), **trace_fields})
            actions.append({"kind": "repair_error", "step": "generate_repair_blueprint", "error": str(exc), "applied": False})

    logger.info("scaffold_heal_finished", extra={"agent_event": "scaffold_heal_finished", "action_count": len(actions), "dry_run": dry_run, **trace_fields})

    return {
        "workspace": str(ws),
        "dry_run": dry_run,
        "actions_count": len(actions),
        "actions": actions,
        "repair_blueprint_path": repair_blueprint_path,
        "code_agents_queued_for_spawn": [a["rel_path"] for a in code_agents_needing_code_fix],
    }


def _render_upgraded_text(agent_path: Path, agent_name: str, failing_ids: set[str]) -> str:
    """Return the upgraded markdown text for `agent_path`."""
    text = agent_path.read_text(encoding="utf-8")
    m = FRONTMATTER_RE.match(text)
    if m:
        fm = m.group(1)
        body = text[m.end():]
        fm_lines = fm.splitlines()
        if not re.search(r"(?m)^name\s*:", fm):
            fm_lines.insert(0, f"name: {agent_name}")
        if not re.search(r"(?m)^description\s*:", fm):
            fm_lines.append(f'description: "{agent_name} 전문 서브에이전트"')
        if not re.search(r"(?m)^model\s*:", fm):
            fm_lines.append("model: sonnet")
        if not re.search(r"(?m)^tools\s*:", fm):
            fm_lines.append("tools: Read, Grep, Glob, Edit, Write, Bash")
        text = "---\n" + "\n".join(fm_lines) + "\n---\n" + body
    else:
        text = (
            "---\n"
            f"name: {agent_name}\n"
            f'description: "{agent_name} 전문 서브에이전트"\n'
            "model: sonnet\n"
            "tools: Read, Grep, Glob, Edit, Write, Bash\n"
            "---\n\n"
            + text
        )

    append_blocks: list[str] = []
    if "role_clarity" in failing_ids or "## 역할" not in text:
        append_blocks.append(
            "## 역할 및 목표\n"
            f"- 담당 에이전트: `{agent_name}`\n"
            "- 책임: 지정된 입력 범위 내에서 결정론적으로 작업을 수행하고 검증 가능한 산출물을 남긴다.\n"
            "- 완료 기준: 명시된 출력 계약과 완료 검증 명령이 모두 통과해야 작업을 종료한다.\n"
        )
    if "io_contract" in failing_ids or "## 입출력 계약" not in text:
        append_blocks.append(
            "## 입출력 계약\n"
            "- 입력 스키마: 작업 목표(goal), 허용 경로(owned_paths), 제약 조건(constraints)이 포함된 구조화 요청\n"
            "- 출력 스키마: JSON 또는 구조화 마크다운 보고서(status, changed_files, evidence, verification_results)\n"
            "- 산출물 경로: `_workspace/" + agent_name + ".md`\n"
            "- 필수 필드 누락 시 작업을 완료 처리하지 않고 누락 항목과 원인을 명시한다.\n"
        )
    if "bounds_rules" in failing_ids or "## 실행 상한" not in text:
        append_blocks.append(
            "## 실행 상한 및 금지 규칙\n"
            "- 최대 실행 시간(timeout): 600초\n"
            "- 최대 스텝(max_steps): 24회\n"
            "- 금지: 배정된 소유 경로 외부 파일 수정, 하드코딩된 시크릿·토큰 출력, 검증 없는 완료 선언.\n"
            "- 금지: 원인 확인 없이 파괴적 명령을 반복 실행하는 동작.\n"
        )
    if "verification" in failing_ids or "## 완료 검증" not in text:
        append_blocks.append(
            "## 완료 검증 및 근거 기준\n"
            "- 검증 명령: `python3 -m unittest discover -s tests -v`\n"
            "- 모든 변경은 실행 결과와 파일 근거를 함께 제시하고, 실패 시 원인·재현 조건을 기록한다.\n"
            "- 교차 비평 피드백이 도착하면 지적된 결함만 정확히 수정한 뒤 검증 명령을 재실행한다.\n"
        )

    if append_blocks:
        text = text.rstrip() + "\n\n" + "\n".join(append_blocks)

    if len(text.splitlines()) < 48:
        text = text.rstrip() + (
            "\n\n## 관측 및 복구 방침\n"
            f"- 실행 로그 경로: `_workspace/logs/{agent_name}.jsonl`\n"
            "- 일시적 환경 오류는 제한 횟수 내에서만 재시도하고, 영구 오류는 상태와 근거를 기록한 뒤 안전하게 중단한다.\n"
            "- 재실행 시 기존 산출물과 변경 이력을 먼저 확인해 중복 작업을 방지한다.\n\n"
            "## 실행 절차 체크리스트\n"
            "1. 입력 계약과 허용 파일 범위를 먼저 검증한다.\n"
            "2. 최소 변경 단위로 구현 또는 점검을 수행한다.\n"
            "3. 완료 검증 명령을 실행해 통과 여부를 확인한다.\n"
            "4. 출력 스키마에 맞춰 변경 내역과 근거를 보고한다.\n"
            "5. 실패·경고 항목이 남지 않았는지 재확인한다.\n"
        )

    return text if text.endswith("\n") else text + "\n"
