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

from foundry_doctor.installer import install_runtimes, install_status
from foundry_doctor.mcp_server import handle_rpc_message
from foundry_doctor.pipeline import ForgeConfig, audit_pipeline, cure_pipeline, forge_pipeline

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

        # Hygiene: zero /Users/dk leaks, zero secrets, zero prose tildes in plugin docs
        md_docs = [
            REPO_ROOT / "README.md",
            REPO_ROOT / "GEMINI.md",
            REPO_ROOT / "rules" / "AGENTS.md",
            *sorted((REPO_ROOT / "skills").rglob("SKILL.md")),
            *sorted((REPO_ROOT / "commands").glob("*.md")),
            *sorted((REPO_ROOT / "agents").glob("*.md")),
        ]
        for doc in md_docs:
            txt = doc.read_text(encoding="utf-8")
            self.assertNotIn("/Users/dk", txt, f"Hardcoded local path in {doc}")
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


if __name__ == "__main__":
    unittest.main()
