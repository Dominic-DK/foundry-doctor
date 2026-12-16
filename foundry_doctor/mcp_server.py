"""Optional zero-dependency JSON-RPC 2.0 stdio MCP server for foundry-doctor."""

from __future__ import annotations

import json
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from agent_foundry.blueprint import load_and_validate_blueprint
from agent_foundry.doctor_gate import check_plan_ready

from . import __version__
from .pipeline import ForgeConfig, audit_pipeline, cure_pipeline, forge_pipeline

SERVER_INFO = {"name": "foundry-doctor", "version": __version__}
PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "foundry_doctor_forge",
        "description": "One-shot agent-foundry plan + materialize + contract tests + agent-doctor 5-axis verification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Natural-language intent or path to blueprint JSON."},
                "workspace": {"type": "string", "description": "Target workspace directory path."},
                "offline": {"type": "boolean", "default": True},
                "design_threshold": {"type": "number", "default": 76.0},
            },
            "required": ["target", "workspace"],
        },
    },
    {
        "name": "foundry_doctor_audit",
        "description": "Run deterministic 5-axis agent-doctor audit, prescriptions, and Foundry blueprint invariant checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "root": {"type": "string", "description": "Workspace or repository root to audit."},
                "out_dir": {"type": "string", "description": "Optional output directory."},
                "include_drafts": {"type": "boolean", "default": True},
            },
            "required": ["root"],
        },
    },
    {
        "name": "foundry_doctor_cure",
        "description": "Run Before audit -> non-destructive scaffold cure -> After audit and return score deltas.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "workspace": {"type": "string", "description": "Target workspace directory."},
                "mode": {"type": "string", "enum": ["scaffold", "spawn"], "default": "scaffold"},
                "dry_run": {"type": "boolean", "default": False},
            },
            "required": ["workspace"],
        },
    },
    {
        "name": "foundry_doctor_check_blueprint",
        "description": "Check an agent-foundry blueprint JSON for path collisions, self-critique, and contract completeness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "plan_path": {"type": "string", "description": "Path to blueprint JSON file."},
            },
            "required": ["plan_path"],
        },
    },
]


def _handle_tool_call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "foundry_doctor_forge":
        cfg = ForgeConfig(
            target=str(arguments["target"]),
            workspace=str(arguments["workspace"]),
            offline=bool(arguments.get("offline", True)),
            design_threshold=float(arguments.get("design_threshold", 76.0)),
        )
        res = forge_pipeline(cfg)
        return asdict(res)

    if name == "foundry_doctor_audit":
        out_dir = arguments.get("out_dir") or str(Path(tempfile.mkdtemp(prefix="fd-mcp-audit-")))
        res = audit_pipeline(
            [str(arguments["root"])],
            out_dir=out_dir,
            include_home=False,
            include_drafts=bool(arguments.get("include_drafts", True)),
        )
        return {
            "trace_id": res["trace_id"],
            "avg_design_total": res["avg_design_total"],
            "agent_scores": res["agent_scores"],
            "prescriptions_summary": res["prescriptions_summary"],
            "blueprint_checks": res["blueprint_checks"],
            "artifacts": res["artifacts"],
        }

    if name == "foundry_doctor_cure":
        res = cure_pipeline(
            str(arguments["workspace"]),
            mode=str(arguments.get("mode", "scaffold")),
            dry_run=bool(arguments.get("dry_run", False)),
        )
        return asdict(res)

    if name == "foundry_doctor_check_blueprint":
        plan, errs = load_and_validate_blueprint(str(arguments["plan_path"]), strict=False)
        chk = check_plan_ready(plan)
        if errs:
            chk["gate_passed"] = False
            chk["validation_errors"] = errs
        return chk

    raise ValueError(f"Unknown tool: {name}")


def handle_rpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 request and return a response dict (or None for notifications)."""
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        try:
            payload = _handle_tool_call(str(params.get("name", "")), dict(params.get("arguments") or {}))
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio() -> int:
    """Run line-delimited JSON-RPC 2.0 MCP loop on stdin/stdout."""
    for raw in sys.stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_rpc_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0
