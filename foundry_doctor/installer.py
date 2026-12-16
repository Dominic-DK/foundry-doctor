"""Idempotent local multi-runtime plugin installer (Antigravity, Claude Code, Codex, Gemini CLI)."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
from pathlib import Path
from typing import Any

PLUGIN_NAME = "foundry-doctor"
CLAUDE_MARKETPLACE = "foundry-doctor-marketplace"


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _safe_symlink(src: Path, dst: Path, *, dry_run: bool = False) -> str:
    if dry_run:
        return f"dry-run: symlink {dst} -> {src}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_symlink():
        if dst.resolve() == src.resolve():
            return f"already linked: {dst}"
        dst.unlink()
    elif dst.exists():
        return f"skipped (non-symlink exists): {dst}"
    dst.symlink_to(src)
    return f"linked: {dst} -> {src}"


def _safe_unlink(dst: Path, *, dry_run: bool = False) -> str:
    if not dst.exists() and not dst.is_symlink():
        return f"not present: {dst}"
    if not dst.is_symlink():
        return f"skipped (not a symlink): {dst}"
    if dry_run:
        return f"dry-run: unlink {dst}"
    dst.unlink()
    return f"removed: {dst}"


def _install_cli_shim(root: Path, home: Path, *, dry_run: bool = False) -> str:
    shim_src = root / "scripts" / "foundry-doctor"
    if not dry_run:
        shim_src.parent.mkdir(parents=True, exist_ok=True)
        shim_src.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "SCRIPT_DIR=\"$(cd \"$(dirname \"$(readlink -f \"$0\" 2>/dev/null || echo \"$0\")\")\" && pwd)\"\n"
            "REPO_ROOT=\"$(cd \"$SCRIPT_DIR/..\" && pwd)\"\n"
            "PYTHONPATH=\"$REPO_ROOT${PYTHONPATH:+:$PYTHONPATH}\" exec python3 -m foundry_doctor \"$@\"\n",
            encoding="utf-8",
        )
        shim_src.chmod(shim_src.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return _safe_symlink(shim_src, home / ".local" / "bin" / "foundry-doctor", dry_run=dry_run)


def _install_codex_marketplace(root: Path, home: Path, *, dry_run: bool = False) -> dict[str, Any]:
    link_msg = _safe_symlink(root, home / "plugins" / PLUGIN_NAME, dry_run=dry_run)
    mp_path = home / ".agents" / "plugins" / "marketplace.json"
    entry = {
        "name": PLUGIN_NAME,
        "source": {"source": "local", "path": f"./plugins/{PLUGIN_NAME}"},
        "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
        "category": "Productivity",
    }
    if mp_path.is_file():
        data = json.loads(mp_path.read_text(encoding="utf-8"))
    else:
        data = {"name": "personal", "interface": {"displayName": "Personal"}, "plugins": []}

    plugins = [p for p in data.get("plugins", []) if isinstance(p, dict) and p.get("name") != PLUGIN_NAME]
    plugins.append(entry)
    data["plugins"] = plugins
    if not dry_run:
        mp_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = mp_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, mp_path)
    return {"link": link_msg, "marketplace": str(mp_path), "updated": not dry_run}


def _uninstall_codex_marketplace(home: Path, *, dry_run: bool = False) -> dict[str, Any]:
    link_msg = _safe_unlink(home / "plugins" / PLUGIN_NAME, dry_run=dry_run)
    mp_path = home / ".agents" / "plugins" / "marketplace.json"
    if mp_path.is_file():
        data = json.loads(mp_path.read_text(encoding="utf-8"))
        before = len(data.get("plugins", []))
        data["plugins"] = [p for p in data.get("plugins", []) if not (isinstance(p, dict) and p.get("name") == PLUGIN_NAME)]
        if len(data["plugins"]) != before and not dry_run:
            tmp = mp_path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            os.replace(tmp, mp_path)
    return {"link": link_msg, "marketplace": str(mp_path)}


def _run_cli(cmd: list[str], *, dry_run: bool = False) -> dict[str, Any]:
    if dry_run:
        return {"cmd": " ".join(cmd), "status": "dry-run"}
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
        return {
            "cmd": " ".join(cmd),
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip()[:400],
            "stderr": proc.stderr.strip()[:400],
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"cmd": " ".join(cmd), "returncode": -1, "stderr": str(exc)}


def _install_claude(root: Path, *, dry_run: bool = False) -> dict[str, Any]:
    if not shutil.which("claude"):
        return {"status": "skipped", "reason": "claude CLI not found on PATH"}
    add_res = _run_cli(["claude", "plugin", "marketplace", "add", str(root)], dry_run=dry_run)
    inst_res = _run_cli(["claude", "plugin", "install", f"{PLUGIN_NAME}@{CLAUDE_MARKETPLACE}"], dry_run=dry_run)
    return {"marketplace_add": add_res, "plugin_install": inst_res}


def _uninstall_claude(*, dry_run: bool = False) -> dict[str, Any]:
    if not shutil.which("claude"):
        return {"status": "skipped", "reason": "claude CLI not found on PATH"}
    rm_p = _run_cli(["claude", "plugin", "uninstall", f"{PLUGIN_NAME}@{CLAUDE_MARKETPLACE}"], dry_run=dry_run)
    rm_m = _run_cli(["claude", "plugin", "marketplace", "remove", CLAUDE_MARKETPLACE], dry_run=dry_run)
    return {"plugin_uninstall": rm_p, "marketplace_remove": rm_m}


def _install_gemini(root: Path, home: Path, *, dry_run: bool = False) -> dict[str, Any]:
    ext_manifest = root / "gemini-extension.json"
    valid = ext_manifest.is_file() and (root / "GEMINI.md").is_file()
    skill_link = _safe_symlink(root / "skills" / PLUGIN_NAME, home / ".gemini" / "skills" / PLUGIN_NAME, dry_run=dry_run)
    return {
        "manifest_valid": valid,
        "skill_link": skill_link,
        "cli_note": "Run `gemini extensions link <repo>` if using standalone Gemini CLI.",
    }


def _uninstall_gemini(home: Path, *, dry_run: bool = False) -> dict[str, Any]:
    return {"skill_link": _safe_unlink(home / ".gemini" / "skills" / PLUGIN_NAME, dry_run=dry_run)}


def install_status(home: Path | None = None) -> dict[str, Any]:
    h = home or Path.home()
    root = repo_root()
    agy_path = h / ".gemini" / "config" / "plugins" / PLUGIN_NAME
    codex_link = h / "plugins" / PLUGIN_NAME
    codex_mp = h / ".agents" / "plugins" / "marketplace.json"
    codex_in_mp = False
    if codex_mp.is_file():
        try:
            data = json.loads(codex_mp.read_text(encoding="utf-8"))
            codex_in_mp = any(isinstance(p, dict) and p.get("name") == PLUGIN_NAME for p in data.get("plugins", []))
        except (OSError, json.JSONDecodeError):
            codex_in_mp = False

    claude_installed = False
    claude_file = h / ".claude" / "plugins" / "installed_plugins.json"
    if claude_file.is_file():
        try:
            cdata = json.loads(claude_file.read_text(encoding="utf-8"))
            claude_installed = any(k.startswith(f"{PLUGIN_NAME}@") for k in cdata.get("plugins", {}).keys())
        except (OSError, json.JSONDecodeError):
            claude_installed = False

    return {
        "repo_root": str(root),
        "cli_shim": (h / ".local" / "bin" / "foundry-doctor").exists(),
        "antigravity_plugin": agy_path.exists() or agy_path.is_symlink(),
        "claude_code_plugin": claude_installed,
        "codex_plugin_link": codex_link.exists() or codex_link.is_symlink(),
        "codex_marketplace_entry": codex_in_mp,
        "gemini_extension_manifest": (root / "gemini-extension.json").is_file(),
        "gemini_skill_link": (h / ".gemini" / "skills" / PLUGIN_NAME).exists() or (h / ".gemini" / "skills" / PLUGIN_NAME).is_symlink(),
    }


def install_runtimes(
    runtime: str = "all",
    *,
    uninstall: bool = False,
    dry_run: bool = False,
    home: Path | None = None,
) -> dict[str, Any]:
    h = home or Path.home()
    root = repo_root()
    targets = ["agy", "claude", "codex", "gemini"] if runtime == "all" else [runtime]
    report: dict[str, Any] = {"action": "uninstall" if uninstall else "install", "dry_run": dry_run, "results": {}}

    if uninstall:
        report["results"]["cli_shim"] = _safe_unlink(h / ".local" / "bin" / "foundry-doctor", dry_run=dry_run)
        if "agy" in targets:
            report["results"]["agy"] = _safe_unlink(h / ".gemini" / "config" / "plugins" / PLUGIN_NAME, dry_run=dry_run)
        if "claude" in targets:
            report["results"]["claude"] = _uninstall_claude(dry_run=dry_run)
        if "codex" in targets:
            report["results"]["codex"] = _uninstall_codex_marketplace(h, dry_run=dry_run)
        if "gemini" in targets:
            report["results"]["gemini"] = _uninstall_gemini(h, dry_run=dry_run)
    else:
        report["results"]["cli_shim"] = _install_cli_shim(root, h, dry_run=dry_run)
        if "agy" in targets:
            report["results"]["agy"] = _safe_symlink(root, h / ".gemini" / "config" / "plugins" / PLUGIN_NAME, dry_run=dry_run)
        if "claude" in targets:
            report["results"]["claude"] = _install_claude(root, dry_run=dry_run)
        if "codex" in targets:
            report["results"]["codex"] = _install_codex_marketplace(root, h, dry_run=dry_run)
        if "gemini" in targets:
            report["results"]["gemini"] = _install_gemini(root, h, dry_run=dry_run)

    report["status"] = install_status(h)
    return report
