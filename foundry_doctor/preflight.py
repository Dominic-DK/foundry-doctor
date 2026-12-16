"""Non-network CLI & credential preflight + cross-family fallback selector."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

BACKEND_CATALOG: list[dict[str, str]] = [
    {
        "backend": "claude",
        "binary": "claude",
        "family": "anthropic",
        "default_model": "sonnet",
    },
    {
        "backend": "codex-exec",
        "binary": "codex",
        "family": "openai",
        "default_model": "gpt-5.4",
    },
    {
        "backend": "agy",
        "binary": "agy",
        "family": "google",
        "default_model": "gemini-4-carbon-high",
    },
]


def _probe_binary(binary: str) -> tuple[bool, str | None]:
    path = shutil.which(binary)
    if not path:
        return False, None
    try:
        proc = subprocess.run(
            [path, "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        ver = (proc.stdout.strip() or proc.stderr.strip()).splitlines()
        return proc.returncode == 0, (ver[0][:120] if ver else "ok")
    except (OSError, subprocess.TimeoutExpired):
        return False, None


def _credential_hint(backend: str, home: Path) -> bool:
    if backend == "claude":
        return (home / ".claude").is_dir()
    if backend == "codex-exec":
        return (home / ".codex" / "auth.json").is_file() or (home / ".codex").is_dir()
    if backend == "agy":
        return (home / ".gemini" / "antigravity-cli").is_dir() or (home / ".gemini").is_dir()
    return False


def check_runtime_preflight(home: Path | None = None) -> dict[str, Any]:
    """Inspect local binary presence, version health, and credential hints without calling LLM APIs."""
    h = home or Path.home()
    backends: list[dict[str, Any]] = []
    available_families: list[str] = []
    for item in BACKEND_CATALOG:
        ok, version = _probe_binary(item["binary"])
        cred = _credential_hint(item["backend"], h)
        healthy = bool(ok and cred)
        if healthy and item["family"] not in available_families:
            available_families.append(item["family"])
        backends.append({
            "backend": item["backend"],
            "binary": item["binary"],
            "family": item["family"],
            "default_model": item["default_model"],
            "binary_ok": ok,
            "version": version,
            "credential_hint": cred,
            "healthy": healthy,
        })
    return {
        "backends": backends,
        "available_families": available_families,
        "cross_family_ready": len(available_families) >= 2,
    }


def select_cross_family_fallback(
    failed_agent: dict[str, Any],
    plan: dict[str, Any],
    preflight: dict[str, Any] | None = None,
) -> dict[str, str] | None:
    """Pick a healthy fallback backend that preserves strict cross-family critic invariants."""
    pf = preflight if preflight is not None else check_runtime_preflight()
    agents_by_id = {a["id"]: a for a in plan.get("agents", [])}
    forbidden_families: set[str] = {str(failed_agent.get("family") or "")}

    # If this agent is a critic, its fallback family must differ from its target builder's family.
    target_id = failed_agent.get("critic_of")
    if target_id and target_id in agents_by_id:
        forbidden_families.add(str(agents_by_id[target_id].get("family") or ""))

    # If this agent is a writer, its fallback family must differ from every critic reviewing it.
    if failed_agent.get("mode") == "write":
        aid = failed_agent.get("id")
        for other in plan.get("agents", []):
            if other.get("critic_of") == aid:
                forbidden_families.add(str(other.get("family") or ""))

    for entry in pf.get("backends", []):
        if not entry.get("healthy"):
            continue
        if entry["family"] in forbidden_families:
            continue
        return {
            "backend": entry["backend"],
            "model": entry["default_model"],
            "family": entry["family"],
        }
    return None
