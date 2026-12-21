"""End-to-end tests for foundry-doctor unified plugin (forge, audit, cure, hooks, MCP, manifests)."""

from __future__ import annotations

import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from agent_foundry.assembler_bridge import _render_six_field_packet
from agent_foundry.blueprint import load_and_validate_blueprint
from agent_foundry.runner import execute_plan
from foundry_doctor.installer import install_runtimes, install_status
from foundry_doctor.mcp_server import handle_rpc_message
from foundry_doctor.pipeline import ForgeConfig, audit_pipeline, cure_pipeline, forge_pipeline, merge_pipeline

REPO_ROOT = Path(__file__).resolve().parent.parent
GUARD_HOOK = REPO_ROOT / "hooks" / "guard_hook.py"

SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_-]{20,}|gh[pos]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"xox[a-z]-[A-Za-z0-9-]{20,}|AIza[0-9A-Za-z_-]{30,}|AKIA[0-9A-Z]{16})"
)


def _strip_code_spans(md: str) -> str:
    md = re.sub(r"```[\s\S]*?```", "", md)
    md = re.sub(r"`[^`\n]*`", "", md)
    return md


class TestFoundryDoctorPlugin(unittest.TestCase):
    def test_forge_end_to_end_hits_80_design_and_passes_generated_tests(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "demo-project"
            ws.mkdir()
            subprocess.run(["git", "init", "-b", "main"], cwd=str(ws), check=True, capture_output=True)
            (ws / "app.py").write_text("print('hello')\n", encoding="utf-8")

            cfg = ForgeConfig(
                target="PR 코드 리뷰와 보안 감사를 분리해서 교차 검증하는 팀 구성",
                workspace=str(ws),
                offline=True,
                design_threshold=76.0,
            )
            res = forge_pipeline(cfg)
            self.assertEqual(res.status, "passed", f"Forge failed: {res}")
            self.assertTrue(res.blueprint_gate_passed)
            self.assertTrue(res.design_gate_passed)
            self.assertTrue(res.tests_passed, res.test_summary)
            self.assertGreaterEqual(len(res.materialized_agents), 2)
            for row in res.agent_scores:
                if row["kind"] == "active-subagent":
                    self.assertEqual(row["design_total"], 80.0, f"Expected 80/80 design for {row}")
                    self.assertEqual(row["warnings"], [])
                    self.assertEqual(row["design_fails"], [])

            # NDA output & dashboard must exist
            self.assertTrue(Path(res.artifacts["dashboard"]).is_file())
            self.assertTrue(Path(res.artifacts["dashboard_nda"]).is_file())
            self.assertTrue(Path(res.artifacts["prescriptions_md"]).is_file())

    def test_cure_scaffold_upgrades_weak_subagent_to_80_design(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ws = Path(td) / "weak-repo"
            (ws / ".claude" / "agents").mkdir(parents=True)
            subprocess.run(["git", "init", "-b", "main"], cwd=str(ws), check=True, capture_output=True)

            # Intentionally weak 6-line declarative subagent (missing I/O, bounds, verify, model/tools, test, README)
            weak = ws / ".claude" / "agents" / "weak-worker.md"
            weak.write_text(
                "# Weak Worker\n"
                "Just do some stuff whenever asked.\n"
                "No schema, no limits, no tests.\n"
                "Line 4 padding for miner minimum chars.\n",
                encoding="utf-8",
            )

            res = cure_pipeline(ws, mode="scaffold", dry_run=False)
            self.assertEqual(res.status, "improved")
            self.assertLess(res.before_avg_design, 45.0)
            self.assertEqual(res.after_avg_design, 80.0)
            self.assertGreater(res.delta_design, 35.0)
            self.assertTrue((ws / "tests" / "test_weak_worker.py").is_file())
            self.assertTrue((ws / "README.md").is_file())
            self.assertTrue((ws / ".env.example").is_file())

            # Generated contract test must pass
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                cwd=str(ws),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_guard_hook_claude_and_antigravity_protocols_and_kill_switch(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            weak = td_path / ".claude" / "agents" / "tiny-bot.md"
            weak.parent.mkdir(parents=True)
            weak.write_text("# Tiny\nDo things without bounds.\n", encoding="utf-8")

            env = dict(os.environ)
            env["FOUNDRY_DOCTOR_STATE_DIR"] = str(td_path / "state")
            env["FOUNDRY_DOCTOR_HOOK"] = "1"

            # 1) Claude Code PostToolUse payload
            claude_in = json.dumps({
                "hook_event_name": "PostToolUse",
                "tool_name": "Write",
                "tool_input": {"file_path": str(weak)},
            })
            p1 = subprocess.run([sys.executable, str(GUARD_HOOK)], input=claude_in, text=True, capture_output=True, env=env, check=True)
            out1 = json.loads(p1.stdout)
            self.assertIn("hookSpecificOutput", out1)
            self.assertIn("[foundry-doctor]", out1["hookSpecificOutput"]["additionalContext"])

            # Same file hash second time -> deduplicated to {}
            p1_dup = subprocess.run([sys.executable, str(GUARD_HOOK)], input=claude_in, text=True, capture_output=True, env=env, check=True)
            self.assertEqual(json.loads(p1_dup.stdout), {})

            # 2) Antigravity PostToolUse -> {} + PreInvocation -> strict injectSteps
            weak.write_text("# Tiny v2\nStill missing bounds and schema.\n", encoding="utf-8")
            agy_post = json.dumps({
                "hookEventName": "PostToolUse",
                "conversationId": "conv-test-1",
                "toolCall": {"id": "t1", "name": "write_file", "args": {"Path": str(weak)}},
            })
            p2 = subprocess.run([sys.executable, str(GUARD_HOOK)], input=agy_post, text=True, capture_output=True, env=env, check=True)
            self.assertEqual(json.loads(p2.stdout), {})

            agy_pre = json.dumps({
                "hookEventName": "PreInvocation",
                "conversationId": "conv-test-1",
                "invocationNum": 1,
            })
            p3 = subprocess.run([sys.executable, str(GUARD_HOOK)], input=agy_pre, text=True, capture_output=True, env=env, check=True)
            out3 = json.loads(p3.stdout)
            self.assertIn("injectSteps", out3)
            self.assertEqual(out3.get("terminationBehavior"), "")
            self.assertIn("[foundry-doctor]", out3["injectSteps"][0]["systemMessage"]["systemMessage"])

            # 3) Non-agent file -> fast no-op {}
            normal = td_path / "notes.txt"
            normal.write_text("plain text\n", encoding="utf-8")
            p4 = subprocess.run(
                [sys.executable, str(GUARD_HOOK)],
                input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(normal)}}),
                text=True,
                capture_output=True,
                env=env,
                check=True,
            )
            self.assertEqual(json.loads(p4.stdout), {})

            # 4) Kill switch FOUNDRY_DOCTOR_HOOK=0
            env_off = dict(env, FOUNDRY_DOCTOR_HOOK="0")
            weak.write_text("# Tiny v3\nKill switch test.\n", encoding="utf-8")
            p5 = subprocess.run([sys.executable, str(GUARD_HOOK)], input=claude_in, text=True, capture_output=True, env=env_off, check=True)
            self.assertEqual(json.loads(p5.stdout), {})

    def test_mcp_server_jsonrpc_round_trip(self) -> None:
        init = handle_rpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertIsNotNone(init)
        assert init is not None
        self.assertEqual(init["result"]["serverInfo"]["name"], "foundry-doctor")

        listed = handle_rpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert listed is not None
        tool_names = [t["name"] for t in listed["result"]["tools"]]
        self.assertIn("foundry_doctor_forge", tool_names)
        self.assertIn("foundry_doctor_audit", tool_names)
        self.assertIn("foundry_doctor_cure", tool_names)
        self.assertIn("foundry_doctor_check_blueprint", tool_names)

        # Call check_blueprint on existing parallel example
        bp_call = handle_rpc_message({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "foundry_doctor_check_blueprint",
                "arguments": {"plan_path": str(REPO_ROOT / "examples" / "parallel_refactor_plan.json")},
            },
        })
        assert bp_call is not None
        self.assertFalse(bp_call["result"]["isError"])
        payload = json.loads(bp_call["result"]["content"][0]["text"])
        self.assertTrue(payload["gate_passed"])

    def test_manifests_icons_and_hygiene(self) -> None:
        json_files = [
            REPO_ROOT / "plugin.json",
            REPO_ROOT / "hooks.json",
            REPO_ROOT / "hooks" / "hooks.json",
            REPO_ROOT / "gemini-extension.json",
            REPO_ROOT / ".claude-plugin" / "plugin.json",
            REPO_ROOT / ".claude-plugin" / "marketplace.json",
            REPO_ROOT / ".codex-plugin" / "plugin.json",
            REPO_ROOT / ".agents" / "plugins" / "marketplace.json",
            REPO_ROOT / "mcp_optional.example.json",
        ]
        for jf in json_files:
            self.assertTrue(jf.is_file(), f"Missing manifest: {jf}")
            json.loads(jf.read_text(encoding="utf-8"))

        # Verify 512x512 PNG headers
        for icon in (
            REPO_ROOT / ".claude-plugin" / "icon.png",
            REPO_ROOT / "assets" / "icon.png",
            REPO_ROOT / "assets" / "logo.png",
        ):
            data = icon.read_bytes()
            self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
            w, h = struct.unpack(">II", data[16:24])
            self.assertEqual((w, h), (512, 512))

        # Verify hero SVG banner exists
        banner = REPO_ROOT / "assets" / "banner.svg"
        self.assertTrue(banner.is_file())
        self.assertIn("<svg", banner.read_text(encoding="utf-8"))

        # Hygiene: zero hardcoded user paths, zero secrets, zero prose tildes in plugin docs
        md_docs = [
            REPO_ROOT / "README.md",
            REPO_ROOT / "README.ko.md",
            REPO_ROOT / "README.ja.md",
            REPO_ROOT / "README.zh-CN.md",
            REPO_ROOT / "GEMINI.md",
            REPO_ROOT / "rules" / "AGENTS.md",
            *sorted((REPO_ROOT / "skills").rglob("SKILL.md")),
            *sorted((REPO_ROOT / "commands").glob("*.md")),
            *sorted((REPO_ROOT / "agents").glob("*.md")),
        ]
        local_user_re = re.compile(r"/Users/(?:dk|dominic)\b")
        for doc in md_docs:
            txt = doc.read_text(encoding="utf-8")
            self.assertIsNone(local_user_re.search(txt), f"Hardcoded local path in {doc}")
            self.assertIsNone(SECRET_RE.search(txt), f"Secret leak in {doc}")
            self.assertNotIn("~", _strip_code_spans(txt), f"Prose tilde found in {doc}")

    def test_installer_dry_run_and_isolated_home(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td)
            rep = install_runtimes("agy", dry_run=False, home=fake_home)
            self.assertTrue(rep["status"]["antigravity_plugin"])
            self.assertTrue(rep["status"]["cli_shim"])

            rep_codex = install_runtimes("codex", dry_run=False, home=fake_home)
            self.assertTrue(rep_codex["status"]["codex_plugin_link"])
            self.assertTrue(rep_codex["status"]["codex_marketplace_entry"])

            # Uninstall cleanly
            install_runtimes("agy", uninstall=True, home=fake_home)
            install_runtimes("codex", uninstall=True, home=fake_home)
            st = install_status(fake_home)
            self.assertFalse(st["antigravity_plugin"])
            self.assertFalse(st["codex_marketplace_entry"])

    def test_packet_bounds_disambiguation(self) -> None:
        plan, _ = load_and_validate_blueprint(REPO_ROOT / "examples" / "parallel_refactor_plan.json", strict=True)
        pkt = _render_six_field_packet(plan, plan["stages"][0], plan["agents"][0])
        self.assertIn("Worker Spawn Session Bounds", pkt)
        self.assertIn("NOT target application code constants", pkt)

    def test_runner_auth_failover_and_host_verification_snapshot(self) -> None:
        mock_assemble = r'''#!/usr/bin/env python3
import argparse, json, sys
from pathlib import Path

cmd = sys.argv[1]
if cmd == "run":
    p = argparse.ArgumentParser()
    p.add_argument("--backend")
    p.add_argument("--model", default="")
    p.add_argument("--effort", default="high")
    p.add_argument("--mode")
    p.add_argument("--workspace")
    p.add_argument("--prompt-file")
    p.add_argument("--output-dir")
    p.add_argument("--ledger")
    p.add_argument("--timeout", default="300")
    p.add_argument("--max-budget-usd", default=None)
    p.add_argument("--owned-path", action="append", default=[])
    p.add_argument("--context-file", action="append", default=[])
    p.add_argument("--critic-of", default=None)
    p.add_argument("--result-format", default="text")
    args = p.parse_args(sys.argv[2:])
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    if args.mode == "write":
        ws = Path(args.workspace)
        (ws / "mod.py").write_text("VALUE = 42\n", encoding="utf-8")
        rep = {"status": "completed", "mode": "write", "backend": args.backend, "applied_files": ["mod.py"]}
        (out / "report.json").write_text(json.dumps(rep), encoding="utf-8")
        sys.exit(0)
    # Critic: simulate 401 OAuth expiry on claude, pass on agy failover!
    if args.backend == "claude":
        rep = {"status": "failed", "mode": "read-only", "backend": "claude", "error_excerpt": "401 OAuth access token has expired"}
        (out / "report.json").write_text(json.dumps(rep), encoding="utf-8")
        sys.stderr.write("401 OAuth access token has expired\n")
        sys.exit(1)
    # Verify host_verification.md was passed as a context file to critic!
    has_hv = any(Path(cf).name == "host_verification.md" for cf in args.context_file)
    rep = {
        "status": "completed",
        "mode": "read-only",
        "backend": args.backend,
        "has_host_verification_context": has_hv,
        "structured_output": {"verdict": "pass" if has_hv else "fail", "findings": []},
    }
    (out / "report.json").write_text(json.dumps(rep), encoding="utf-8")
    sys.exit(0)
elif cmd == "gate":
    p = argparse.ArgumentParser()
    p.add_argument("--builder")
    p.add_argument("--critic")
    args = p.parse_args(sys.argv[2:])
    crep = json.loads((Path(args.critic) / "report.json").read_text(encoding="utf-8"))
    verdict = crep.get("structured_output", {}).get("verdict", "fail")
    print(json.dumps({"gate": "pass" if verdict == "pass" else "fail"}))
    sys.exit(0 if verdict == "pass" else 1)
'''
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ws = root / "ws"
            ws.mkdir()
            assemble_py = root / "mock_assemble.py"
            assemble_py.write_text(mock_assemble, encoding="utf-8")
            plan = {
                "schema_version": "agent-foundry/v1",
                "project_name": "failover-test",
                "project_slug": "failover-test",
                "domain": "test",
                "goal": "Test auth failover and host verification snapshot",
                "team_pattern": "generator-critic",
                "execution_mode": "subagent-delegation",
                "gear": "ephemeral",
                "workspace_root": str(ws),
                "shared_contracts": [],
                "agents": [
                    {
                        "id": "b1",
                        "role_title": "Builder",
                        "summary": "Write mod.py",
                        "archetype": "minimalist-loop",
                        "kind": "active-subagent",
                        "backend": "codex-exec",
                        "model": "gpt-5.4",
                        "family": "openai",
                        "effort": "high",
                        "mode": "write",
                        "owned_paths": ["mod.py"],
                        "skill_ids": ["scoped-builder"],
                        "critic_of": None,
                        "io_contract": {"input_schema": "task", "output_schema": "json", "artifact_pattern": "_workspace/b1.md"},
                        "bounds": {"timeout_sec": 120, "max_steps": 10, "max_budget_usd": 1.0, "forbidden_actions": ["no leak"]},
                        "observability": {"log_path": "_workspace/b1.jsonl", "recovery_policy": "retry once"},
                        "verification_commands": ["python3 -c \"import mod; assert mod.VALUE == 42\""],
                        "has_unit_test": True,
                    },
                    {
                        "id": "c1",
                        "role_title": "Critic",
                        "summary": "Review mod.py",
                        "archetype": "harness-architect",
                        "kind": "active-subagent",
                        "backend": "claude",
                        "model": "sonnet",
                        "family": "anthropic",
                        "effort": "high",
                        "mode": "read-only",
                        "owned_paths": [],
                        "skill_ids": ["cross-critic"],
                        "critic_of": "b1",
                        "io_contract": {"input_schema": "diff", "output_schema": "review-json", "artifact_pattern": "_workspace/c1.json"},
                        "bounds": {"timeout_sec": 120, "max_steps": 10, "max_budget_usd": 1.0, "forbidden_actions": ["read only"]},
                        "observability": {"log_path": "_workspace/c1.jsonl", "recovery_policy": "fail closed"},
                        "verification_commands": ["python3 -c \"print('ok')\""],
                        "has_unit_test": True,
                    },
                ],
                "skills": [
                    {"id": "scoped-builder", "description": "build", "principles": [], "steps": ["build"], "triggers": {"should_trigger": ["b"], "near_miss_do_not_trigger": ["x"]}},
                    {"id": "cross-critic", "description": "critic", "principles": [], "steps": ["critic"], "triggers": {"should_trigger": ["c"], "near_miss_do_not_trigger": ["x"]}},
                ],
                "stages": [
                    {"id": "s1", "name": "build", "execution_mode": "subagent-delegation", "parallel": False, "agent_ids": ["b1"]},
                    {"id": "s2", "name": "critic", "execution_mode": "subagent-delegation", "parallel": False, "agent_ids": ["c1"]},
                ],
                "evolution_history": [],
            }
            fake_preflight = {
                "backends": [
                    {"backend": "claude", "family": "anthropic", "default_model": "sonnet", "healthy": True},
                    {"backend": "codex-exec", "family": "openai", "default_model": "gpt-5.4", "healthy": True},
                    {"backend": "agy", "family": "google", "default_model": "gemini-4-carbon-high", "healthy": True},
                ]
            }
            summary = execute_plan(
                plan,
                ws,
                root / "run",
                dry_run=False,
                max_retries=1,
                assemble_script=assemble_py,
                allow_failover=True,
                run_host_verification=True,
                preflight=fake_preflight,
            )
            self.assertEqual(summary["status"], "passed")
            critic_exec = [e for e in summary["executions"] if e["agent_id"] == "c1"][0]
            self.assertEqual(critic_exec["backend"], "agy")
            self.assertEqual(critic_exec["family"], "google")
            self.assertIn("failover_from", critic_exec)
            self.assertTrue((root / "run" / "runs" / "b1" / "host_verification.md").is_file())

    def test_runner_sandbox_crash_circuit_breaker_stops_retries(self) -> None:
        mock_assemble = r'''#!/usr/bin/env python3
import argparse, json, sys
from pathlib import Path

cmd = sys.argv[1]
if cmd == "run":
    p = argparse.ArgumentParser()
    p.add_argument("--backend")
    p.add_argument("--model", default="")
    p.add_argument("--effort", default="high")
    p.add_argument("--mode")
    p.add_argument("--workspace")
    p.add_argument("--prompt-file")
    p.add_argument("--output-dir")
    p.add_argument("--ledger")
    p.add_argument("--timeout", default="300")
    p.add_argument("--max-budget-usd", default=None)
    p.add_argument("--owned-path", action="append", default=[])
    p.add_argument("--context-file", action="append", default=[])
    p.add_argument("--critic-of", default=None)
    p.add_argument("--result-format", default="text")
    args = p.parse_args(sys.argv[2:])
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    if args.mode == "write":
        rep = {"status": "completed", "mode": "write", "backend": args.backend, "applied_files": ["render.py"]}
    else:
        rep = {
            "status": "completed",
            "mode": "read-only",
            "backend": args.backend,
            "structured_output": {
                "verdict": "needs_changes",
                "findings": [
                    {
                        "severity": "critical",
                        "category": "environment",
                        "file": "render.py",
                        "title": "Blender crashed with SIGSEGV",
                        "evidence": "returncode: -11 inside sandbox",
                    }
                ],
            },
        }
    (out / "report.json").write_text(json.dumps(rep), encoding="utf-8")
    sys.exit(0)
elif cmd == "gate":
    print(json.dumps({"gate": "fail"}))
    sys.exit(1)
'''
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ws = root / "ws"
            ws.mkdir()
            assemble_py = root / "mock_assemble.py"
            assemble_py.write_text(mock_assemble, encoding="utf-8")
            plan = {
                "schema_version": "agent-foundry/v1",
                "project_name": "cb-test",
                "project_slug": "cb-test",
                "domain": "test",
                "goal": "Test circuit breaker on SIGSEGV",
                "team_pattern": "generator-critic",
                "execution_mode": "subagent-delegation",
                "gear": "ephemeral",
                "workspace_root": str(ws),
                "shared_contracts": [],
                "agents": [
                    {
                        "id": "b1",
                        "role_title": "Builder",
                        "summary": "Render 3D",
                        "archetype": "minimalist-loop",
                        "kind": "active-subagent",
                        "backend": "codex-exec",
                        "model": "gpt-5.4",
                        "family": "openai",
                        "effort": "high",
                        "mode": "write",
                        "owned_paths": ["render.py"],
                        "skill_ids": ["scoped-builder"],
                        "critic_of": None,
                        "io_contract": {"input_schema": "task", "output_schema": "json", "artifact_pattern": "_workspace/b1.md"},
                        "bounds": {"timeout_sec": 120, "max_steps": 10, "max_budget_usd": 1.0, "forbidden_actions": ["no leak"]},
                        "observability": {"log_path": "_workspace/b1.jsonl", "recovery_policy": "escalate"},
                        "verification_commands": ["true"],
                        "has_unit_test": True,
                    },
                    {
                        "id": "c1",
                        "role_title": "Critic",
                        "summary": "Review render",
                        "archetype": "harness-architect",
                        "kind": "active-subagent",
                        "backend": "claude",
                        "model": "sonnet",
                        "family": "anthropic",
                        "effort": "high",
                        "mode": "read-only",
                        "owned_paths": [],
                        "skill_ids": ["cross-critic"],
                        "critic_of": "b1",
                        "io_contract": {"input_schema": "diff", "output_schema": "review-json", "artifact_pattern": "_workspace/c1.json"},
                        "bounds": {"timeout_sec": 120, "max_steps": 10, "max_budget_usd": 1.0, "forbidden_actions": ["read only"]},
                        "observability": {"log_path": "_workspace/c1.jsonl", "recovery_policy": "fail closed"},
                        "verification_commands": ["true"],
                        "has_unit_test": True,
                    },
                ],
                "skills": [
                    {"id": "scoped-builder", "description": "build", "principles": [], "steps": ["build"], "triggers": {"should_trigger": ["b"], "near_miss_do_not_trigger": ["x"]}},
                    {"id": "cross-critic", "description": "critic", "principles": [], "steps": ["critic"], "triggers": {"should_trigger": ["c"], "near_miss_do_not_trigger": ["x"]}},
                ],
                "stages": [
                    {"id": "s1", "name": "build", "execution_mode": "subagent-delegation", "parallel": False, "agent_ids": ["b1"]},
                    {"id": "s2", "name": "critic", "execution_mode": "subagent-delegation", "parallel": False, "agent_ids": ["c1"]},
                ],
                "evolution_history": [],
            }
            summary = execute_plan(plan, ws, root / "run", dry_run=False, max_retries=2, assemble_script=assemble_py, run_host_verification=False)
            self.assertEqual(summary["status"], "failed")
            self.assertEqual(summary["gates"][0]["attempts"], 1)
            self.assertEqual(summary["gates"][0]["circuit_breaker"], "environment_sandbox_crash")

    def test_merge_pipeline_deduplicates_shared_repo_and_keeps_per_machine_daemons(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            shared_cand = {
                "candidate_id": "shared-repo::agent.py",
                "repo_name": "shared-repo",
                "repo_root_commit": "abc1234",
                "repo_is_fork_hint": False,
                "repo_has_readme": True,
                "repo_has_env_example": True,
                "rel_path": "agent.py",
                "agent_name": "shared-agent",
                "kind": "code-agent",
                "bucket_hint": "agent",
                "lines": 120,
                "content_hash": "h1",
                "spawn_count": 3,
                "signals": {
                    "schema_contract": True,
                    "execution_bounds": True,
                    "safety_guardrails": True,
                    "observability": True,
                    "error_handling": True,
                    "secret_suspect": False,
                },
                "has_unit_test": True,
                "file_git": {"commits": 5, "commits_30d": 3, "last_commit": "2026-12-15T00:00:00+00:00"},
                "snippet": "class SharedAgent: pass",
            }
            home_snap = {
                "machine": {"label": "home-mac", "os": "Darwin", "arch": "arm64"},
                "repos_scanned_count": 1,
                "home_ecosystem": {"present_ecosystems": ["claude", "codex"], "skills_count": 5, "hooks_count": 2, "mcp_configs": 1, "session_logs_count": 10},
                "candidates": [
                    dict(shared_cand, source_machine="home-mac"),
                    {
                        "candidate_id": "LaunchAgents (home-mac)::Library/LaunchAgents/com.home.bot.plist",
                        "repo_name": "LaunchAgents (home-mac)",
                        "repo_root_commit": None,
                        "repo_is_fork_hint": False,
                        "repo_has_readme": True,
                        "repo_has_env_example": True,
                        "rel_path": "Library/LaunchAgents/com.home.bot.plist",
                        "agent_name": "com.home.bot",
                        "kind": "daemon-agent",
                        "bucket_hint": "agent",
                        "lines": 30,
                        "content_hash": "d1",
                        "spawn_count": 0,
                        "signals": {},
                        "daemon_spec": {"is_loaded": True, "is_disabled": False, "has_bounds": True, "has_log": True},
                        "has_unit_test": False,
                        "file_git": {},
                        "snippet": "plist",
                        "source_machine": "home-mac",
                    },
                ],
            }
            work_snap = {
                "machine": {"label": "work-mac", "os": "Darwin", "arch": "arm64"},
                "repos_scanned_count": 1,
                "home_ecosystem": {"present_ecosystems": ["claude", "gemini"], "skills_count": 7, "hooks_count": 3, "mcp_configs": 2, "session_logs_count": 15},
                "candidates": [
                    dict(shared_cand, source_machine="work-mac"),
                    {
                        "candidate_id": "LaunchAgents (work-mac)::Library/LaunchAgents/com.work.bot.plist",
                        "repo_name": "LaunchAgents (work-mac)",
                        "repo_root_commit": None,
                        "repo_is_fork_hint": False,
                        "repo_has_readme": True,
                        "repo_has_env_example": True,
                        "rel_path": "Library/LaunchAgents/com.work.bot.plist",
                        "agent_name": "com.work.bot",
                        "kind": "daemon-agent",
                        "bucket_hint": "agent",
                        "lines": 30,
                        "content_hash": "d2",
                        "spawn_count": 0,
                        "signals": {},
                        "daemon_spec": {"is_loaded": True, "is_disabled": False, "has_bounds": True, "has_log": True},
                        "has_unit_test": False,
                        "file_git": {},
                        "snippet": "plist",
                        "source_machine": "work-mac",
                    },
                ],
            }
            f1 = root / "home.json"
            f2 = root / "work.json"
            f1.write_text(json.dumps(home_snap), encoding="utf-8")
            f2.write_text(json.dumps(work_snap), encoding="utf-8")

            res = merge_pipeline([f1, f2], out_dir=root / "merged", include_drafts=False)
            self.assertEqual(sorted(res["machines"]), ["home-mac", "work-mac"])
            names = sorted(a["agent_name"] for a in res["agent_scores"])
            # Shared repo deduplicated to 1, both per-machine daemons preserved -> 3 total!
            self.assertEqual(names, ["com.home.bot", "com.work.bot", "shared-agent"])
            self.assertTrue(Path(res["artifacts"]["dashboard_nda"]).is_file())

    def test_multiruntime_spawn_mining_and_hso_bridge(self) -> None:
        import sqlite3
        from agent_doctor.miner import count_subagent_spawns

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fake_home = root / "home"
            # 1. Antigravity transcript with TypeName & SKILL.md activation
            agy_log = fake_home / ".gemini" / "antigravity-cli" / "brain" / "b1" / ".system_generated" / "logs" / "transcript.jsonl"
            agy_log.parent.mkdir(parents=True)
            agy_log.write_text(
                '{"TypeName":"security-auditor","content":"read /Users/x/.agents/skills/hyper-goal/SKILL.md"}\n',
                encoding="utf-8",
            )
            # 2. Codex state_5.sqlite with subagent thread_spawn
            cx_db = fake_home / ".codex" / "state_5.sqlite"
            cx_db.parent.mkdir(parents=True)
            con = sqlite3.connect(str(cx_db))
            con.execute("CREATE TABLE threads (source TEXT)")
            con.execute(
                "INSERT INTO threads VALUES (?)",
                (json.dumps({"subagent": {"thread_spawn": {"agent_role": "code-reviewer", "agent_nickname": "Hilbert"}}}),),
            )
            con.commit()
            con.close()
            # 3. HSO v3.0 scan JSON telemetry bridge
            hso_p = root / "hso-scan.json"
            hso_p.write_text(
                json.dumps({
                    "schema_version": "hso-v3.0",
                    "summary": {"app_binary_drift_count": 2, "s4_used_artifacts_count": 58, "cross_runtime_protected_count": 21, "safe_global_slim_count": 0},
                    "control_plane": {"telemetry_bridge": {"skill_calls": {"hso-only-agent": 9}}},
                }),
                encoding="utf-8",
            )

            counts = count_subagent_spawns(home_dir=fake_home, hso_scan_path=hso_p)
            self.assertGreaterEqual(counts.get("security-auditor", 0), 1)
            self.assertGreaterEqual(counts.get("hyper-goal", 0), 1)
            self.assertGreaterEqual(counts.get("code-reviewer", 0), 1)
            self.assertEqual(counts.get("hso-only-agent", 0), 9)

            ws = root / "ws"
            ws.mkdir()
            res = audit_pipeline([ws], out_dir=root / "out", include_home=False, hso_scan_path=hso_p)
            self.assertEqual(res["hso_bridge"]["hso_schema_version"], "hso-v3.0")
            self.assertEqual(res["hso_bridge"]["cross_runtime_protected_count"], 21)


if __name__ == "__main__":
    unittest.main()
