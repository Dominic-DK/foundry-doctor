#!/usr/bin/env python3
"""Polyglot PostToolUse + PreInvocation static guard for Claude Code, Codex, Antigravity, and Gemini CLI."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))

SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_-]{20,}|gh[pos]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"xox[a-z]-[A-Za-z0-9-]{20,}|xapp-[A-Za-z0-9-]{20,}|AIza[0-9A-Za-z_-]{30,}|AKIA[0-9A-Z]{16})"
)

DECL_PATTERNS: dict[str, tuple[str, re.Pattern[str]]] = {
    "role": ("역할·목표 누락", re.compile(r"(?i)(description\s*:|역할|목표|role|purpose)")),
    "io": ("입출력 계약 누락", re.compile(r"(?i)(output|schema|json|입출력|출력|contract)")),
    "bounds": ("금지·실행 상한 누락", re.compile(r"(?i)(금지|반드시|never|must not|limit|max|상한|제약|timeout)")),
    "model_tools": ("model/tools 권한 미고정", re.compile(r"(?i)(model\s*:|tools\s*:|allowed_tools)")),
    "verify": ("완료 검증 절차 누락", re.compile(r"(?i)(검증|verify|test|check|증거|근거)")),
}

CODE_PATTERNS: dict[str, tuple[str, re.Pattern[str]]] = {
    "schema": ("입출력 스키마/타입 계약 누락", re.compile(r"(?i)(dataclass|BaseModel|TypedDict|schema|json\.loads)")),
    "bounds": ("실행 상한(timeout/max_steps) 누락", re.compile(r"(?i)(timeout|max_steps|max_retries|budget)")),
    "obs": ("구조화 로깅/트레이스 누락", re.compile(r"(?i)(logging|getLogger|trace_id|audit\.log|jsonl)")),
    "err": ("예외 처리/복구 경로 누락", re.compile(r"\btry\s*:")),
}


def _state_dir() -> Path:
    custom = os.environ.get("FOUNDRY_DOCTOR_STATE_DIR")
    if custom:
        return Path(custom)
    return Path.home() / ".foundry-doctor" / "hook_state"


def _is_disabled() -> bool:
    if os.environ.get("FOUNDRY_DOCTOR_HOOK", "1").strip() in ("0", "false", "False", "off", "OFF"):
        return True
    if (Path.home() / ".foundry-doctor" / "OFF").exists():
        return True
    return False


def _is_target_agent_path(path_str: str) -> str | None:
    norm = path_str.replace("\\", "/")
    p = Path(norm)
    name = p.name.lower()
    if "/.claude/agents/" in norm and name.endswith(".md"):
        return "declarative-agent"
    if "/.codex/agents/" in norm and name.endswith(".toml"):
        return "declarative-agent"
    if "/agents/" in norm and name.endswith(".md") and name not in ("readme.md", "index.md"):
        return "declarative-agent"
    if "/blueprints/" in norm and name.endswith(".json"):
        return "blueprint"
    if name == "harness.module.json":
        return "manifest"
    if name == "skill.md":
        return "skill"
    if name.endswith(".py") and ("agent" in p.stem.lower() or "orchestrator" in p.stem.lower()) and not name.startswith("test_"):
        return "code-agent"
    return None


def _inspect_file(path: Path, kind: str) -> list[str]:
    if not path.is_file():
        return []
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []

    issues: list[str] = []
    if SECRET_RE.search(text):
        issues.append("하드코딩된 시크릿/토큰 패턴 탐지")

    if kind == "declarative-agent":
        lines = text.count("\n") + 1
        if lines < 45:
            issues.append(f"지침 길이 부족({lines}줄 < 45줄)")
        for _k, (msg, pat) in DECL_PATTERNS.items():
            if not pat.search(text):
                issues.append(msg)
    elif kind == "blueprint":
        try:
            from agent_foundry.blueprint import load_and_validate_blueprint
            from agent_foundry.doctor_gate import check_plan_ready

            bp, errs = load_and_validate_blueprint(path, strict=False)
            if errs:
                issues.append(f"블루프린트 형식 오류({len(errs)}건)")
            chk = check_plan_ready(bp)
            inv = chk.get("invariants", {})
            if inv.get("ownership_collisions"):
                issues.append(f"병렬 워커 경로 충돌({len(inv['ownership_collisions'])}건)")
            if inv.get("same_family_critics"):
                issues.append("동일 모델 패밀리 자가 비평 감지")
            if inv.get("uncritiqued_writers"):
                issues.append("타 패밀리 비평가 미연결 쓰기 워커 존재")
        except Exception as exc:
            issues.append(f"블루프린트 파싱 오류: {exc}")
    elif kind == "code-agent":
        for _k, (msg, pat) in CODE_PATTERNS.items():
            if not pat.search(text):
                issues.append(msg)
    elif kind == "skill":
        if not text.lstrip().startswith("---"):
            issues.append("SKILL.md YAML frontmatter 누락")
    elif kind == "manifest":
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            issues.append(f"harness.module.json JSON 구문 오류: {exc}")

    return issues


def _hash_key(path: Path) -> str:
    try:
        data = path.read_bytes()
    except OSError:
        data = b""
    return hashlib.sha256(str(path).encode("utf-8") + b":" + data).hexdigest()[:16]


def _already_reported(sig: str) -> bool:
    st_dir = _state_dir()
    seen_file = st_dir / "seen_hashes.json"
    try:
        seen = json.loads(seen_file.read_text(encoding="utf-8")) if seen_file.is_file() else {}
    except (OSError, json.JSONDecodeError):
        seen = {}
    if seen.get(sig):
        return True
    seen[sig] = True
    if len(seen) > 200:
        keys = list(seen.keys())[-100:]
        seen = {k: True for k in keys}
    try:
        st_dir.mkdir(parents=True, exist_ok=True)
        seen_file.write_text(json.dumps(seen), encoding="utf-8")
    except OSError:
        pass
    return False


def _save_pending_agy(conv_id: str, message: str) -> None:
    st_dir = _state_dir()
    try:
        st_dir.mkdir(parents=True, exist_ok=True)
        safe_id = re.sub(r"[^a-zA-Z0-9_.-]+", "_", conv_id or "default")
        (st_dir / f"agy_pending_{safe_id}.json").write_text(
            json.dumps({"message": message}, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError:
        pass


def _pop_pending_agy(conv_id: str) -> str | None:
    st_dir = _state_dir()
    safe_id = re.sub(r"[^a-zA-Z0-9_.-]+", "_", conv_id or "default")
    p = st_dir / f"agy_pending_{safe_id}.json"
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        p.unlink(missing_ok=True)
        msg = str(data.get("message") or "").strip()
        return msg or None
    except (OSError, json.JSONDecodeError):
        return None


def _extract_file_path(payload: dict[str, Any], is_agy: bool) -> str | None:
    if is_agy:
        tc = payload.get("toolCall")
        if isinstance(tc, dict):
            args = tc.get("args")
            if isinstance(args, dict):
                for key in ("Path", "path", "TargetFile", "file_path"):
                    if args.get(key):
                        return str(args[key])
        return None
    ti = payload.get("tool_input")
    if isinstance(ti, dict):
        for key in ("file_path", "path", "target_file"):
            if ti.get(key):
                return str(ti[key])
    return None


def main() -> int:
    if _is_disabled():
        sys.stdout.write("{}\n")
        return 0

    raw = sys.stdin.read().strip()
    if not raw:
        sys.stdout.write("{}\n")
        return 0

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        sys.stdout.write("{}\n")
        return 0

    if not isinstance(payload, dict):
        sys.stdout.write("{}\n")
        return 0

    is_agy = ("toolCall" in payload) or ("invocationNum" in payload) or ("conversationId" in payload)
    event_name = str(payload.get("hookEventName") or payload.get("hook_event_name") or "")

    # Antigravity PreInvocation: pop pending notice and inject with strict protojson schema
    if is_agy and (event_name == "PreInvocation" or "invocationNum" in payload):
        conv_id = str(payload.get("conversationId") or "default")
        pending = _pop_pending_agy(conv_id)
        if pending:
            out = {
                "injectSteps": [
                    {
                        "systemMessage": {
                            "systemMessage": pending,
                        }
                    }
                ],
                "terminationBehavior": "",
            }
            sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
            return 0
        sys.stdout.write("{}\n")
        return 0

    # PostToolUse inspection (both Antigravity and Claude Code / Codex)
    fpath_str = _extract_file_path(payload, is_agy=is_agy)
    if not fpath_str:
        sys.stdout.write("{}\n")
        return 0

    kind = _is_target_agent_path(fpath_str)
    if not kind:
        sys.stdout.write("{}\n")
        return 0

    fpath = Path(fpath_str)
    if not fpath.is_absolute():
        cwd = payload.get("cwd")
        if cwd:
            fpath = Path(str(cwd)) / fpath

    issues = _inspect_file(fpath, kind)
    if not issues:
        sys.stdout.write("{}\n")
        return 0

    sig = _hash_key(fpath)
    if _already_reported(sig):
        sys.stdout.write("{}\n")
        return 0

    notice = (
        f"[foundry-doctor] {fpath.name} ({kind}) 점검 경고: "
        + ", ".join(issues)
        + ". `foundry-doctor cure --workspace <dir>` 또는 `foundry-doctor audit`로 보강을 권장합니다."
    )

    if is_agy:
        conv_id = str(payload.get("conversationId") or "default")
        _save_pending_agy(conv_id, notice)
        # Strict Antigravity PostToolUse schema: return {} so tool output is never clobbered.
        sys.stdout.write("{}\n")
        return 0

    out = {
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": notice,
        }
    }
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
