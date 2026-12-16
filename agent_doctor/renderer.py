"""Render v5.0 3-bucket architecture-visualized HTML dashboards (Full + NDA), Markdown report, and SVG share card."""

from __future__ import annotations

import html
import json
import math
from typing import Any

AXIS_LABELS: list[tuple[str, str]] = [
    ("contract_determinism", "입출력 계약"),
    ("control_safety", "상한·권한·안전"),
    ("observability_recovery", "관측·복구"),
    ("harness_modularity", "아키텍처 완성도"),
    ("maturity_usage", "실전 가동·사용"),
]

KIND_PALETTE: dict[str, tuple[str, str]] = {
    "daemon-agent": ("#e11d48", "#fda4af"),
    "loop-agent": ("#2563eb", "#93c5fd"),
    "active-subagent": ("#059669", "#6ee7b7"),
    "mcp-server": ("#7c3aed", "#c4b5fd"),
    "hook-mod": ("#d97706", "#fcd34d"),
}


def _bot_avatar_svg(name: str, kind: str, tier: str, status: str, size: int = 34) -> str:
    h = 2166136261
    for ch in f"{name}:{kind}":
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    body, accent = KIND_PALETTE.get(kind, ("#334155", "#94a3b8"))
    rects: list[str] = []
    if kind == "daemon-agent":
        rects.append(f'<rect x="2" y="0" width="1" height="1" fill="{accent}"/><rect x="5" y="0" width="1" height="1" fill="{accent}"/>')
        rects.append(f'<rect x="3" y="1" width="2" height="1" fill="{body}"/>')
    elif kind == "loop-agent":
        rects.append(f'<rect x="3" y="0" width="2" height="1" fill="{accent}"/><rect x="3.5" y="1" width="1" height="1" fill="{body}"/>')
    elif kind == "active-subagent":
        rects.append(f'<rect x="2" y="0" width="1" height="1" fill="{accent}"/><rect x="3.5" y="0" width="1" height="1" fill="{accent}"/><rect x="5" y="0" width="1" height="1" fill="{accent}"/><rect x="2" y="1" width="4" height="1" fill="{accent}"/>')
    else:
        rects.append(f'<rect x="1" y="1" width="1" height="2" fill="{accent}"/><rect x="6" y="1" width="1" height="2" fill="{accent}"/>')

    for r in range(2, 7):
        for c in range(1, 4):
            bit = (h >> ((r - 2) * 3 + (c - 1))) & 1
            if bit or (r in (3, 4, 5) and c in (2, 3)):
                rects.append(f'<rect x="{c}" y="{r}" width="1" height="1" fill="{body}"/><rect x="{7 - c}" y="{r}" width="1" height="1" fill="{body}"/>')

    rects.append(f'<rect x="2" y="7" width="1" height="1" fill="{accent}"/><rect x="5" y="7" width="1" height="1" fill="{accent}"/>')
    if status in ("Dormant", "Disabled"):
        rects.append('<rect x="2" y="4" width="1.2" height="0.45" fill="#ffffff"/><rect x="4.8" y="4" width="1.2" height="0.45" fill="#ffffff"/><text x="6.4" y="2.2" font-size="2.1" font-weight="800" fill="#94a3b8">z</text>')
    elif tier in ("S", "A") or status == "Running":
        rects.append('<rect x="2.1" y="3.5" width="1.1" height="1.1" rx="0.2" fill="#ffffff"/><rect x="4.8" y="3.5" width="1.1" height="1.1" rx="0.2" fill="#ffffff"/><rect x="3" y="5.3" width="2" height="0.5" rx="0.2" fill="#ffffff"/>')
    else:
        rects.append('<rect x="2.2" y="3.6" width="1" height="1" fill="#ffffff"/><rect x="4.8" y="3.6" width="1" height="1" fill="#ffffff"/><rect x="3.2" y="5.4" width="1.6" height="0.45" fill="#ffffff"/>')
    return f'<svg viewBox="0 0 8 8" width="{size}" height="{size}" shape-rendering="crispEdges" aria-hidden="true">{"".join(rects)}</svg>'


def _radar_svg(axes: dict[str, float]) -> str:
    cx, cy, r = 148, 132, 84
    n = len(AXIS_LABELS)
    grid_lines = [
        f'<polygon points="{" ".join(f"{cx + r * ring * math.cos(-math.pi / 2 + 2 * math.pi * i / n):.1f},{cy + r * ring * math.sin(-math.pi / 2 + 2 * math.pi * i / n):.1f}" for i in range(n))}" fill="none" class="radar-grid" stroke-width="1"/>'
        for ring in (0.25, 0.5, 0.75, 1.0)
    ]
    spokes, labels, data_pts = [], [], []
    for i, (key, label) in enumerate(AXIS_LABELS):
        ang = -math.pi / 2 + 2 * math.pi * i / n
        spokes.append(f'<line x1="{cx}" y1="{cy}" x2="{cx + r * math.cos(ang):.1f}" y2="{cy + r * math.sin(ang):.1f}" class="radar-grid" stroke-width="1"/>')
        val = axes.get(key, 0.0)
        labels.append(f'<text data-ax="{key}" data-val="{val:.1f}" x="{cx + (r + 30) * math.cos(ang):.1f}" y="{cy + (r + 18) * math.sin(ang):.1f}" text-anchor="middle" class="radar-label" font-size="11.5" font-weight="600">{html.escape(label)} {val:.1f}</text>')
        ratio = max(0.0, min(1.0, val / 20.0))
        data_pts.append(f"{cx + r * ratio * math.cos(ang):.1f},{cy + r * ratio * math.sin(ang):.1f}")
    return (
        '<svg viewBox="-32 0 360 268" width="340" height="260" style="max-width:100%;height:auto;" role="img" aria-label="5-axis score radar">'
        + "".join(grid_lines) + "".join(spokes)
        + f'<polygon points="{" ".join(data_pts)}" class="radar-area" stroke-width="2.2"/>'
        + "".join(labels) + "</svg>"
    )


def _safe_json_for_script(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def render_dashboard_html(audit: dict[str, Any], is_nda: bool = False) -> str:
    s = audit["summary"]
    rel = s["relative"]
    axes = s["overall_axes"]
    best_ax = max(axes, key=axes.get) if axes else "contract_determinism"
    worst_ax = min(axes, key=axes.get) if axes else "maturity_usage"
    ax_map = dict(AXIS_LABELS)

    mode_badge = "NDA 익명 모드" if is_nda else "로컬 전체 모드"
    mode_class = "badge-nda" if is_nda else "badge-local"

    ui_live = [
        {
            "name": ag["agent_name"],
            "repo": ag["repo_name"],
            "path": "" if is_nda else ag.get("rel_path", ""),
            "kind": ag["kind"],
            "kind_label": ag["kind_label"],
            "arch": ag["archetype"],
            "arch_label": ag["archetype_label"],
            "role": ag.get("role_summary", ""),
            "status": ag.get("usage_status", "Active"),
            "spawns": int(ag.get("spawn_count", 0)),
            "lines": ag.get("lines", 0),
            "commits": ag.get("file_git", {}).get("commits", 0),
            "machine": ag.get("source_machine", ""),
            "anatomy": ag.get("anatomy", {}),
            "warnings": ag.get("doctor_warnings", []),
            "score": ag["score"]["total"],
            "tier": ag["score"]["tier"],
            "checks": ag["score"].get("checks", []),
        }
        for ag in audit.get("live_agents", audit.get("agents", []))
    ]
    ui_drafts = [
        {
            "name": d["agent_name"],
            "repo": d["repo_name"],
            "path": "" if is_nda else d.get("rel_path", ""),
            "kind": d["kind"],
            "reason": d.get("reason", ""),
            "spawns": int(d.get("spawn_count", 0)),
            "machine": d.get("source_machine", ""),
        }
        for d in audit.get("archived_drafts", [])
    ]
    ui_infra = [
        {
            "name": x["name"],
            "repo": x["repo_name"],
            "path": "" if is_nda else x.get("rel_path", ""),
            "kind": x["kind"],
            "kind_label": x.get("kind_label", x["kind"]),
            "role": x.get("role_summary", ""),
            "machine": x.get("source_machine", ""),
        }
        for x in audit.get("supporting_infra", [])
    ]

    embedded = _safe_json_for_script(
        {
            "live": ui_live,
            "drafts": ui_drafts,
            "infra": ui_infra,
            "archetypes": s.get("archetypes", []),
            "machines": s.get("machines", []),
            "is_nda": is_nda,
            "summary_meta": {
                "scanned_date": audit["scanned_at"][:10],
                "overall_top": rel["overall_top_percent"],
                "arch_top": rel["archetype_top_percent"],
                "primary_arch": s["primary_archetype_label"],
                "live_cnt": s["live_agents_count"],
                "daemon_cnt": s["daemon_agents_count"],
                "loop_cnt": s["loop_agents_count"],
                "sub_cnt": s["active_subagents_count"],
                "draft_cnt": s["archived_drafts_count"],
                "infra_cnt": s["supporting_infra_count"],
                "warnings_total": s["warnings_total"],
                "best_ax": best_ax,
                "best_val": axes.get(best_ax, 0.0),
                "worst_ax": worst_ax,
                "worst_val": axes.get(worst_ax, 0.0),
            },
        }
    )

    opt_in_payload = html.escape(
        json.dumps(
            {
                "overall_score": s["overall_score"],
                "overall_tier": s["overall_tier"],
                "primary_archetype": s["primary_archetype"],
                "live_agents_count": s["live_agents_count"],
                "daemon_agents_count": s["daemon_agents_count"],
                "loop_agents_count": s["loop_agents_count"],
                "active_subagents_count": s["active_subagents_count"],
                "overall_axes": s["overall_axes"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    return f"""<!doctype html>
<html lang="ko" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>agent-doctor v5.0 — 실전 에이전트 심층 진단 콘솔</title>
<style>
  :root {{
    --bg: #f6f8fa; --surface: #ffffff; --sub: #f1f5f9; --border: #e2e8f0; --border-strong: #cbd5e1;
    --text: #0f172a; --muted: #475569; --subtle: #64748b; --accent: #1d4ed8; --accent-soft: #eff6ff;
    --pass: #059669; --pass-bg: #ecfdf5; --warn: #b45309; --warn-bg: #fffbeb; --fail: #dc2626; --fail-bg: #fef2f2;
    --rose: #e11d48; --rose-bg: #fff1f2;
    --radar-grid: #cbd5e1; --radar-area: rgba(29,78,216,0.18); --radar-stroke: #1d4ed8;
    --shadow: 0 1px 2px rgba(15,23,42,0.05);
  }}
  [data-theme="dark"] {{
    --bg: #0b1120; --surface: #111827; --sub: #1e293b; --border: #1f2937; --border-strong: #334155;
    --text: #f1f5f9; --muted: #94a3b8; --subtle: #64748b; --accent: #38bdf8; --accent-soft: rgba(56,189,248,0.12);
    --pass: #34d399; --pass-bg: rgba(16,185,129,0.14); --warn: #fbbf24; --warn-bg: rgba(245,158,11,0.14); --fail: #f87171; --fail-bg: rgba(239,68,68,0.14);
    --rose: #fb7185; --rose-bg: rgba(225,29,72,0.15);
    --radar-grid: #334155; --radar-area: rgba(56,189,248,0.24); --radar-stroke: #38bdf8; --shadow: none;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Pretendard", "Segoe UI", sans-serif;
    background: var(--bg); color: var(--text); font-size: 14.5px; line-height: 1.55; font-variant-numeric: tabular-nums;
  }}
  .wrap {{ max-width: 1160px; margin: 0 auto; padding: 24px 20px 72px; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; padding-bottom: 16px; border-bottom: 1px solid var(--border); margin-bottom: 20px; }}
  .brand {{ display: flex; align-items: baseline; gap: 10px; }}
  .brand h1 {{ margin: 0; font-size: 1.45rem; font-weight: 800; letter-spacing: -0.025em; }}
  .brand-meta {{ color: var(--muted); font-size: 0.85rem; }}
  .top-actions {{ display: flex; align-items: center; gap: 8px; }}
  .badge-local {{ background: var(--accent-soft); color: var(--accent); border: 1px solid var(--border-strong); padding: 5px 11px; border-radius: 999px; font-size: 0.8rem; font-weight: 600; }}
  .badge-nda {{ background: var(--pass-bg); color: var(--pass); border: 1px solid var(--pass); padding: 5px 11px; border-radius: 999px; font-size: 0.8rem; font-weight: 600; }}
  .btn-ghost {{ background: var(--surface); color: var(--text); border: 1px solid var(--border-strong); padding: 6px 12px; border-radius: 8px; font-size: 0.82rem; font-weight: 600; cursor: pointer; text-decoration: none; }}
  .btn-ghost:hover {{ background: var(--sub); }}
  .lang-group {{ display: inline-flex; border: 1px solid var(--border-strong); border-radius: 8px; overflow: hidden; background: var(--surface); }}
  .lang-btn {{ border: 0; background: transparent; color: var(--muted); padding: 5px 9px; font-size: 0.78rem; font-weight: 700; cursor: pointer; }}
  .lang-btn.active {{ background: var(--accent); color: #fff; }}

  .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 20px 22px; box-shadow: var(--shadow); margin-bottom: 18px; }}
  .exec-grid {{ display: grid; grid-template-columns: 1.35fr 1fr; gap: 18px; margin-bottom: 18px; }}
  @media (max-width: 840px) {{ .exec-grid {{ grid-template-columns: 1fr; }} }}

  .score-row {{ display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }}
  .score-num {{ font-size: 3.1rem; font-weight: 800; letter-spacing: -0.03em; color: var(--accent); line-height: 1; }}
  .score-denom {{ font-size: 1.05rem; color: var(--muted); font-weight: 600; }}
  .tier-pill {{
    display: inline-flex; align-items: center; justify-content: center;
    width: auto; height: auto; padding: 5px 12px; border-radius: 999px;
    font-weight: 800; font-size: 0.86rem; white-space: nowrap; line-height: 1.2;
  }}
  .tier {{ display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 26px; border-radius: 7px; font-weight: 800; font-size: 0.82rem; flex-shrink: 0; }}
  .tier-S {{ background: #1d4ed8; color: #fff; }}
  .tier-A {{ background: #059669; color: #fff; }}
  .tier-B {{ background: #d97706; color: #fff; }}
  .tier-C {{ background: #dc2626; color: #fff; }}
  .tier-D {{ background: #64748b; color: #fff; }}

  .insight-line {{ margin: 14px 0 16px; padding: 11px 14px; background: var(--sub); border-left: 3px solid var(--accent); border-radius: 0 8px 8px 0; font-size: 0.9rem; }}
  .kpi-strip {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(125px, 1fr)); gap: 10px; }}
  .kpi {{ background: var(--sub); border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; }}
  .kpi small {{ display: block; color: var(--muted); font-size: 0.78rem; }}
  .kpi strong {{ font-size: 1.15rem; }}
  .kpi-muted strong {{ color: var(--muted); }}

  .radar-box {{ display: flex; align-items: center; justify-content: center; }}
  .radar-grid {{ stroke: var(--radar-grid); }}
  .radar-area {{ fill: var(--radar-area); stroke: var(--radar-stroke); }}
  .radar-label {{ fill: var(--text); }}

  h2 {{ margin: 0 0 12px; font-size: 1.05rem; font-weight: 700; }}
  h3.sec-title {{ margin: 18px 0 10px; font-size: 0.96rem; font-weight: 800; display: flex; align-items: center; gap: 8px; }}
  h3.sec-title:first-child {{ margin-top: 0; }}

  /* Roster Gallery */
  .roster-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 10px; }}
  .bot-tile {{
    background: var(--sub); border: 1px solid var(--border); border-radius: 12px;
    padding: 10px 8px; text-align: center; cursor: pointer; transition: transform .12s, border-color .12s;
  }}
  .bot-tile:hover {{ transform: translateY(-2px); border-color: var(--accent); background: var(--surface); }}
  .bot-tile-name {{ font-size: 0.78rem; font-weight: 700; margin-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .bot-tile-sub {{ font-size: 0.72rem; color: var(--muted); }}

  /* 4-Tab Workbench */
  .tabs {{ display: flex; flex-wrap: wrap; gap: 6px; border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-bottom: 16px; }}
  .tab {{
    border: 1px solid var(--border); background: var(--sub); color: var(--muted);
    padding: 8px 14px; border-radius: 9px; font-weight: 700; font-size: 0.86rem; cursor: pointer;
  }}
  .tab.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .search-row {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 14px; }}
  .search-input {{ flex: 1; min-width: 220px; padding: 9px 13px; border-radius: 9px; border: 1px solid var(--border-strong); background: var(--surface); color: var(--text); font-size: 0.9rem; }}

  /* Agent Anatomy Card */
  .ag-card {{
    border: 1px solid var(--border); border-radius: 12px; background: var(--surface);
    padding: 14px 16px; margin-bottom: 10px;
  }}
  .ag-card.daemon-card {{ border-left: 4px solid var(--rose); }}
  .ag-card > summary {{ cursor: pointer; list-style: none; }}
  .ag-head {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }}
  .ag-id {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .ag-name {{ font-weight: 800; font-size: 0.98rem; }}
  .pill {{ background: var(--sub); border: 1px solid var(--border); color: var(--muted); padding: 2px 8px; border-radius: 6px; font-size: 0.78rem; font-weight: 600; }}
  .pill-run {{ background: var(--pass-bg); color: var(--pass); border-color: transparent; }}
  .pill-daemon {{ background: var(--rose-bg); color: var(--rose); border-color: transparent; }}
  .pill-spawn {{ background: var(--accent-soft); color: var(--accent); border-color: transparent; }}
  .ag-role {{ margin: 6px 0 8px; font-size: 0.9rem; color: var(--text); }}

  /* Pipeline Anatomy Flow Bar */
  .flow-bar {{
    display: flex; flex-wrap: wrap; align-items: center; gap: 6px;
    padding: 9px 12px; background: var(--sub); border-radius: 9px; font-size: 0.8rem; margin-bottom: 8px;
  }}
  .flow-node {{ background: var(--surface); border: 1px solid var(--border); padding: 3px 8px; border-radius: 6px; }}
  .flow-node b {{ color: var(--muted); font-weight: 700; margin-right: 4px; }}
  .flow-arrow {{ color: var(--subtle); font-weight: 700; }}

  /* Doctor Warnings Box */
  .warn-box {{
    background: var(--warn-bg); border: 1px solid rgba(180,83,9,0.25); color: var(--warn);
    border-radius: 8px; padding: 8px 12px; font-size: 0.82rem; margin-bottom: 6px;
  }}
  .warn-box ul {{ margin: 0; padding-left: 18px; }}

  .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.77rem; color: var(--subtle); }}
  .chk-list {{ margin: 10px 0 0; padding: 10px 0 0 18px; border-top: 1px solid var(--border); font-size: 0.84rem; }}
  .st-pass {{ color: var(--pass); font-weight: 700; margin-right: 6px; }}
  .st-warn {{ color: var(--warn); font-weight: 700; margin-right: 6px; }}
  .st-fail {{ color: var(--fail); font-weight: 700; margin-right: 6px; }}

  .acc {{ border: 1px solid var(--border); border-radius: 10px; margin-bottom: 8px; background: var(--surface); }}
  .acc > summary {{ cursor: pointer; list-style: none; padding: 11px 14px; font-weight: 700; display: flex; justify-content: space-between; }}
  .acc-body {{ padding: 0 14px 12px; }}

  table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; }}
  th, td {{ text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--border); }}
  th {{ color: var(--muted); background: var(--sub); font-weight: 700; }}
  .bar-bg {{ height: 10px; background: var(--sub); border-radius: 999px; overflow: hidden; margin-top: 4px; }}
  .bar-fill {{ height: 100%; background: var(--accent); }}
  pre {{ background: var(--sub); padding: 14px; border-radius: 10px; overflow-x: auto; font-size: 0.82rem; border: 1px solid var(--border); }}
  .btn-primary {{ background: var(--accent); color: #fff; border: 0; padding: 8px 14px; border-radius: 8px; font-weight: 600; cursor: pointer; }}
  .muted {{ color: var(--muted); }}
</style>
</head>
<body>
<div class="wrap">
  <header class="topbar">
    <div class="brand">
      <h1>agent-doctor</h1>
      <span class="brand-meta" id="brand-meta">v5.0 심층 진단 · {html.escape(audit['scanned_at'][:10])}</span>
    </div>
    <div class="top-actions">
      {"<a id='back-home' class='btn-ghost' href='./index.html'>← Overview</a>" if is_nda else ""}
      <div class="lang-group" role="group" aria-label="Language">
        <button class="lang-btn" data-lang="en" type="button">EN</button>
        <button class="lang-btn active" data-lang="ko" type="button">한국어</button>
        <button class="lang-btn" data-lang="ja" type="button">日本語</button>
        <button class="lang-btn" data-lang="zh" type="button">简体中文</button>
      </div>
      <span id="mode-badge" class="{mode_class}">{mode_badge}</span>
      <button id="theme-toggle" class="btn-ghost" type="button">다크 모드</button>
    </div>
  </header>

  <!-- 1층: 3초 Executive Summary -->
  <section class="exec-grid">
    <div class="card" style="margin-bottom:0;">
      <div class="score-row">
        <span class="score-num">{s['overall_score']}</span>
        <span class="score-denom">/ 100</span>
        <span class="tier-{html.escape(s['overall_tier'])} tier-pill">Tier {html.escape(s['overall_tier'])}</span>
        <span id="rel-summary" class="muted" style="font-size:0.9rem;">전체 상위 <strong>{rel['overall_top_percent']}%</strong> · {html.escape(s['primary_archetype_label'])} 내 상위 <strong>{rel['archetype_top_percent']}%</strong></span>
      </div>
      <div id="insight-line" class="insight-line">
        <strong>의사 소견:</strong> 실제 가동 중인 에이전트 <strong>{s['live_agents_count']}개</strong>만 정밀 채점했습니다
        (상시 데몬 {s['daemon_agents_count']} · 코드 루프 {s['loop_agents_count']} · 실전 서브에이전트 {s['active_subagents_count']}).
        가장 강한 축은 <strong>{html.escape(ax_map.get(best_ax, best_ax))} ({axes.get(best_ax, 0.0)}/20)</strong>,
        우선 보강할 축은 <strong>{html.escape(ax_map.get(worst_ax, worst_ax))} ({axes.get(worst_ax, 0.0)}/20)</strong>이며,
        처방 경고 <strong>{s['warnings_total']}건</strong>이 탐지되었습니다.
      </div>
      <div class="kpi-strip">
        <div class="kpi"><small id="kpi-daemon-l">상시 · 스케줄 데몬</small><strong id="kpi-daemon-v" style="color:var(--rose);">{s['daemon_agents_count']}개</strong></div>
        <div class="kpi"><small id="kpi-loop-l">코드 루프 에이전트</small><strong id="kpi-loop-v" style="color:var(--accent);">{s['loop_agents_count']}개</strong></div>
        <div class="kpi"><small id="kpi-sub-l">실전 서브에이전트</small><strong id="kpi-sub-v" style="color:var(--pass);">{s['active_subagents_count']}개</strong></div>
        <div class="kpi kpi-muted"><small id="kpi-draft-l">정리 후보 (일회용)</small><strong id="kpi-draft-v">{s['archived_drafts_count']}개</strong></div>
        <div class="kpi kpi-muted"><small id="kpi-infra-l">MCP · 훅 인프라</small><strong id="kpi-infra-v">{s['supporting_infra_count']}개</strong></div>
      </div>
    </div>
    <div class="card radar-box" style="margin-bottom:0;">
      {_radar_svg(axes)}
    </div>
  </section>

  <!-- 2층: 실전 에이전트 군단 갤러리 -->
  <section class="card">
    <div style="display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:8px;margin-bottom:12px;">
      <h2 id="roster-title" style="margin:0;">실전 에이전트 군단 ({s['live_agents_count']}개 · 클릭 시 바로 이동)</h2>
      <span id="roster-legend" class="muted" style="font-size:0.8rem;">로즈: 상시 데몬 · 파랑: 코드 루프 · 초록: 실전 서브에이전트</span>
    </div>
    <div id="roster-grid" class="roster-grid"></div>
  </section>

  <!-- 3층: 4-탭 워크벤치 -->
  <section class="card">
    <div class="tabs" role="tablist">
      <button id="tab-live" class="tab active" data-tab="live" type="button">실전 에이전트 ({s['live_agents_count']})</button>
      <button id="tab-drafts" class="tab" data-tab="drafts" type="button">정리 후보 · 일회용 초안 ({s['archived_drafts_count']})</button>
      <button id="tab-infra" class="tab" data-tab="infra" type="button">하네스 · 도구 인프라 ({s['supporting_infra_count']})</button>
      <button id="tab-compare" class="tab" data-tab="compare" type="button">유형 · 장비별 비교</button>
    </div>

    <div class="search-row">
      <input id="search-input" class="search-input" type="search" placeholder="에이전트 이름, 엔진, MCP, 경고, 프로젝트로 검색...">
      <button id="clear-search" class="btn-ghost" type="button">초기화</button>
    </div>

    <div id="stage"></div>
  </section>

  <section class="card">
    <details>
      <summary id="optin-title" style="cursor:pointer;font-weight:700;">익명 점수 공개하기 (Opt-in, 선택 사항)</summary>
      <p id="optin-desc" class="muted" style="font-size:0.86rem;margin:10px 0;">경로·레포명·코드가 전혀 없는 익명 숫자 요약만 복사해 리더보드에 제출할 수 있습니다.</p>
      <pre id="optin-json">{opt_in_payload}</pre>
      <button id="optin-btn" class="btn-primary" type="button">익명 JSON 복사</button>
    </details>
  </section>
</div>

<script type="application/json" id="audit-data">{embedded}</script>
<script>
(() => {{
  const DATA = JSON.parse(document.getElementById('audit-data').textContent);
  const M = DATA.summary_meta || {{}};
  const state = {{ tab: 'live', q: '', lang: 'ko' }};
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, m => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[m]));

  const AXES_I18N = {{
    ko: {{ contract_determinism: '입출력 계약', control_safety: '상한·권한·안전', observability_recovery: '관측·복구', harness_modularity: '아키텍처 완성도', maturity_usage: '실전 가동·사용' }},
    en: {{ contract_determinism: 'I/O Contract', control_safety: 'Bounds & Safety', observability_recovery: 'Observability', harness_modularity: 'Architecture', maturity_usage: 'Maturity & Usage' }},
    ja: {{ contract_determinism: '入出力契約', control_safety: '上限・安全', observability_recovery: '観測・復旧', harness_modularity: '設計完成度', maturity_usage: '稼働・成熟度' }},
    zh: {{ contract_determinism: '输入输出契约', control_safety: '上限与安全', observability_recovery: '可观测与恢复', harness_modularity: '架构完整度', maturity_usage: '运行与成熟度' }},
  }};

  const UI = {{
    ko: {{
      title: 'agent-doctor v5.0 — 실전 에이전트 심층 진단 콘솔',
      meta: d => `v5.0 심층 진단 · ${{d}}`,
      back: '← 개요로', nda: 'NDA 익명 모드', local: '로컬 전체 모드', dark: '다크 모드', light: '라이트 모드',
      rel: (o, a, p) => `전체 상위 <strong>${{o}}%</strong> · ${{esc(p)}} 내 상위 <strong>${{a}}%</strong>`,
      insight: (m, b, w) => `<strong>의사 소견:</strong> 실제 가동 중인 에이전트 <strong>${{m.live_cnt}}개</strong>만 정밀 채점했습니다 (상시 데몬 ${{m.daemon_cnt}} · 코드 루프 ${{m.loop_cnt}} · 실전 서브에이전트 ${{m.sub_cnt}}). 가장 강한 축은 <strong>${{esc(b)}} (${{m.best_val}}/20)</strong>, 우선 보강할 축은 <strong>${{esc(w)}} (${{m.worst_val}}/20)</strong>이며, 처방 경고 <strong>${{m.warnings_total}}건</strong>이 탐지되었습니다.`,
      k_daemon: '상시 · 스케줄 데몬', k_loop: '코드 루프 에이전트', k_sub: '실전 서브에이전트', k_draft: '정리 후보 (일회용)', k_infra: 'MCP · 훅 인프라',
      cnt: n => `${{n}}개`, pts: n => `${{n}}점`, spawns: n => `세션 스폰 ${{n}}회`, times: n => `${{n}}회`,
      roster_h: n => `실전 에이전트 군단 (${{n}}개 · 클릭 시 바로 이동)`,
      roster_leg: '로즈: 상시 데몬 · 파랑: 코드 루프 · 초록: 실전 서브에이전트',
      t_live: n => `실전 에이전트 (${{n}})`, t_drafts: n => `정리 후보 · 일회용 초안 (${{n}})`, t_infra: n => `하네스 · 도구 인프라 (${{n}})`, t_compare: '유형 · 장비별 비교',
      search_ph: '에이전트 이름, 엔진, MCP, 경고, 프로젝트로 검색...', clear: '초기화',
      opt_t: '익명 점수 공개하기 (Opt-in, 선택 사항)', opt_d: '경로·레포명·코드가 전혀 없는 익명 숫자 요약만 복사해 리더보드에 제출할 수 있습니다.', opt_b: '익명 JSON 복사', opt_ok: '복사 완료!',
      f_trig: '트리거', f_eng: '엔진', f_tool: '도구·MCP', f_con: '계약', def_tool: '기본 도구',
      s_daemon: n => `상시 · 스케줄 데몬 에이전트 (${{n}})`, s_loop: n => `코드 루프 에이전트 (${{n}})`, s_sub: n => `실전 검증 서브에이전트 (${{n}})`,
      no_live: '일치하는 실전 에이전트가 없습니다.', no_draft: '정리 후보가 없습니다.',
      draft_rev: '정리 · 아카이브 검토', th_name: '이름', th_reason: '사유', th_spawn: '스폰', th_mach: '장비',
      th_infra: '인프라 이름', th_kind: '구분', th_proj: '프로젝트', th_desc: '설명',
      s_arch: '바텀업 아키타입 분포 (실전 에이전트 기준)', s_mach: '장비별 실전 에이전트 비교',
      arch_stat: a => `${{a.count}}개 · 평균 ${{a.avg_score}}점 (최고 ${{a.max_score}} / 최저 ${{a.min_score}})`,
      th_tot: '실전 합계', th_dm: '상시 데몬', th_lp: '코드 루프', th_sb: '실전 서브', th_avg: '평균 점수',
    }},
    en: {{
      title: 'agent-doctor v5.0 — Live Agent Deep Audit Console',
      meta: d => `v5.0 Deep Audit · ${{d}}`,
      back: '← Overview', nda: 'NDA Anonymized', local: 'Local Full Mode', dark: 'Dark Mode', light: 'Light Mode',
      rel: (o, a, p) => `Overall Top <strong>${{o}}%</strong> · Top <strong>${{a}}%</strong> in ${{esc(p)}}`,
      insight: (m, b, w) => `<strong>Doctor Note:</strong> Scored <strong>${{m.live_cnt}}</strong> active live agents (Daemons ${{m.daemon_cnt}} · Code Loops ${{m.loop_cnt}} · Subagents ${{m.sub_cnt}}). Strongest axis is <strong>${{esc(b)}} (${{m.best_val}}/20)</strong>, top priority to improve is <strong>${{esc(w)}} (${{m.worst_val}}/20)</strong>, with <strong>${{m.warnings_total}}</strong> diagnostic warning(s).`,
      k_daemon: 'Scheduled Daemons', k_loop: 'Code Loop Agents', k_sub: 'Active Subagents', k_draft: 'Archived Drafts', k_infra: 'MCP & Hook Infra',
      cnt: n => `${{n}}`, pts: n => `${{n}} pts`, spawns: n => `${{n}} spawns`, times: n => `${{n}}x`,
      roster_h: n => `Live Agent Roster (${{n}} · click to jump)`,
      roster_leg: 'Rose: Daemons · Blue: Code Loops · Emerald: Active Subagents',
      t_live: n => `Live Agents (${{n}})`, t_drafts: n => `Archived Drafts (${{n}})`, t_infra: n => `Harness & Tool Infra (${{n}})`, t_compare: 'Archetypes & Machines',
      search_ph: 'Search by agent name, engine, MCP, warning, or project...', clear: 'Clear',
      opt_t: 'Share Anonymized Score (Opt-in)', opt_d: 'Copy a strictly numeric anonymous summary with zero paths, repo names, or code.', opt_b: 'Copy Anonymous JSON', opt_ok: 'Copied!',
      f_trig: 'Trigger', f_eng: 'Engine', f_tool: 'Tools & MCP', f_con: 'Contract', def_tool: 'Built-in Tools',
      s_daemon: n => `Scheduled Daemon Agents (${{n}})`, s_loop: n => `Code Loop Agents (${{n}})`, s_sub: n => `Verified Active Subagents (${{n}})`,
      no_live: 'No matching live agents found.', no_draft: 'No archived drafts found.',
      draft_rev: 'Review / Archive', th_name: 'Name', th_reason: 'Reason', th_spawn: 'Spawns', th_mach: 'Machine',
      th_infra: 'Infra Name', th_kind: 'Kind', th_proj: 'Project', th_desc: 'Description',
      s_arch: 'Bottom-Up Archetype Distribution (Live Agents)', s_mach: 'Per-Machine Live Agent Comparison',
      arch_stat: a => `${{a.count}} agents · avg ${{a.avg_score}} (max ${{a.max_score}} / min ${{a.min_score}})`,
      th_tot: 'Live Total', th_dm: 'Daemons', th_lp: 'Code Loops', th_sb: 'Subagents', th_avg: 'Avg Score',
    }},
    ja: {{
      title: 'agent-doctor v5.0 — 実稼働エージェント深層診断コンソール',
      meta: d => `v5.0 深層診断 · ${{d}}`,
      back: '← 概要へ', nda: 'NDA 匿名モード', local: 'ローカル全表示', dark: 'ダークモード', light: 'ライトモード',
      rel: (o, a, p) => `全体上位 <strong>${{o}}%</strong> · ${{esc(p)}} 内上位 <strong>${{a}}%</strong>`,
      insight: (m, b, w) => `<strong>診断所見:</strong> 実稼働中のエージェント <strong>${{m.live_cnt}}体</strong> を精密採点しました（常駐デーモン ${{m.daemon_cnt}} · コードループ ${{m.loop_cnt}} · 実戦サブ ${{m.sub_cnt}}）。最強軸は <strong>${{esc(b)}} (${{m.best_val}}/20)</strong>、最優先補強軸は <strong>${{esc(w)}} (${{m.worst_val}}/20)</strong>、処方警告は <strong>${{m.warnings_total}}件</strong> です。`,
      k_daemon: '常駐・定期デーモン', k_loop: 'コードループ', k_sub: '実戦サブエージェント', k_draft: '整理候補（ドラフト）', k_infra: 'MCP・フック基盤',
      cnt: n => `${{n}}体`, pts: n => `${{n}}点`, spawns: n => `起動 ${{n}}回`, times: n => `${{n}}回`,
      roster_h: n => `実稼働エージェント一覧（${{n}}体 · クリックで移動）`,
      roster_leg: 'ローズ: 常駐デーモン · ブルー: コードループ · グリーン: 実戦サブ',
      t_live: n => `実稼働エージェント (${{n}})`, t_drafts: n => `整理候補・ドラフト (${{n}})`, t_infra: n => `ハーネス・ツール基盤 (${{n}})`, t_compare: 'タイプ・端末別比較',
      search_ph: 'エージェント名、エンジン、MCP、警告、プロジェクトで検索...', clear: 'クリア',
      opt_t: '匿名スコアを共有 (Opt-in・任意)', opt_d: 'パス・リポジトリ名・コードを一切含まない匿名数値サマリーのみをコピーできます。', opt_b: '匿名JSONをコピー', opt_ok: 'コピー完了!',
      f_trig: 'トリガー', f_eng: 'エンジン', f_tool: 'ツール・MCP', f_con: '契約', def_tool: '標準ツール',
      s_daemon: n => `常駐・定期デーモン (${{n}})`, s_loop: n => `コードループエージェント (${{n}})`, s_sub: n => `実戦検証サブエージェント (${{n}})`,
      no_live: '一致する実稼働エージェントがありません。', no_draft: '整理候補はありません。',
      draft_rev: '整理・アーカイブ検討', th_name: '名前', th_reason: '理由', th_spawn: '起動', th_mach: '端末',
      th_infra: '基盤名', th_kind: '種別', th_proj: 'プロジェクト', th_desc: '説明',
      s_arch: 'ボトムアップ・アーキタイプ分布（実稼働基準）', s_mach: '端末別 実稼働エージェント比較',
      arch_stat: a => `${{a.count}}体 · 平均 ${{a.avg_score}}点（最高 ${{a.max_score}} / 最低 ${{a.min_score}}）`,
      th_tot: '実稼働計', th_dm: 'デーモン', th_lp: 'コードループ', th_sb: 'サブ', th_avg: '平均点',
    }},
    zh: {{
      title: 'agent-doctor v5.0 — 实战智能体深度诊断控制台',
      meta: d => `v5.0 深度诊断 · ${{d}}`,
      back: '← 返回概览', nda: 'NDA 匿名模式', local: '本地完整模式', dark: '深色模式', light: '浅色模式',
      rel: (o, a, p) => `总排名 Top <strong>${{o}}%</strong> · ${{esc(p)}} 分类 Top <strong>${{a}}%</strong>`,
      insight: (m, b, w) => `<strong>诊断意见:</strong> 共精准评分 <strong>${{m.live_cnt}}</strong> 个实战智能体（常驻守护 ${{m.daemon_cnt}} · 代码循环 ${{m.loop_cnt}} · 实战子智能体 ${{m.sub_cnt}}）。最强维度为 <strong>${{esc(b)}} (${{m.best_val}}/20)</strong>，优先补强维度为 <strong>${{esc(w)}} (${{m.worst_val}}/20)</strong>，共检出 <strong>${{m.warnings_total}}</strong> 条处方告警。`,
      k_daemon: '常驻/定时守护进程', k_loop: '代码循环智能体', k_sub: '实战子智能体', k_draft: '归档草稿候选', k_infra: 'MCP 与钩子设施',
      cnt: n => `${{n}}个`, pts: n => `${{n}}分`, spawns: n => `调用 ${{n}}次`, times: n => `${{n}}次`,
      roster_h: n => `实战智能体阵列（${{n}}个 · 点击直达）`,
      roster_leg: '玫瑰红: 常驻守护 · 蓝色: 代码循环 · 翠绿: 实战子智能体',
      t_live: n => `实战智能体 (${{n}})`, t_drafts: n => `归档草稿 (${{n}})`, t_infra: n => `框架与工具设施 (${{n}})`, t_compare: '类型与设备对比',
      search_ph: '按名称、引擎、MCP、告警或项目搜索...', clear: '清空',
      opt_t: '分享匿名评分 (Opt-in，可选)', opt_d: '仅复制不含任何路径、仓库名与代码的匿名数字摘要。', opt_b: '复制匿名 JSON', opt_ok: '已复制!',
      f_trig: '触发器', f_eng: '引擎', f_tool: '工具与 MCP', f_con: '契约', def_tool: '默认工具',
      s_daemon: n => `常驻/定时守护智能体 (${{n}})`, s_loop: n => `代码循环智能体 (${{n}})`, s_sub: n => `实战验证子智能体 (${{n}})`,
      no_live: '未找到匹配的实战智能体。', no_draft: '暂无草稿候选。',
      draft_rev: '建议归档审查', th_name: '名称', th_reason: '原因', th_spawn: '调用', th_mach: '设备',
      th_infra: '设施名称', th_kind: '分类', th_proj: '项目', th_desc: '说明',
      s_arch: '自底向上架构类型分布（实战智能体）', s_mach: '各设备实战智能体对比',
      arch_stat: a => `${{a.count}}个 · 平均 ${{a.avg_score}}分（最高 ${{a.max_score}} / 最低 ${{a.min_score}}）`,
      th_tot: '实战合计', th_dm: '守护进程', th_lp: '代码循环', th_sb: '子智能体', th_avg: '平均分',
    }},
  }};

  const DATA_TR = {{
    '상시 · 스케줄 데몬': {{ en: 'Scheduled Daemon', ja: '常駐・定期デーモン', zh: '常驻/定时守护' }},
    '코드 루프 에이전트': {{ en: 'Code Loop Agent', ja: 'コードループ', zh: '代码循环智能体' }},
    '실전 서브에이전트': {{ en: 'Active Subagent', ja: '実戦サブエージェント', zh: '实战子智能体' }},
    '선언형 서브에이전트': {{ en: 'Declarative Subagent', ja: '宣言型サブエージェント', zh: '声明式子智能体' }},
    'MCP 서버': {{ en: 'MCP Server', ja: 'MCP サーバー', zh: 'MCP 服务器' }},
    '실행형 훅/모드': {{ en: 'Executable Hook / Mod', ja: '実行フック・モッド', zh: '可执行钩子/模组' }},
    '멀티턴 에이전트 루프': {{ en: 'Multi-turn Agent Loop', ja: 'マルチターン・ループ', zh: '多轮智能体循环' }},
    '입출력 스키마/타입 계약': {{ en: 'I/O Schema & Type Contract', ja: '入出力スキーマ契約', zh: '输入输出模式契约' }},
    '입출력 · 상태 계약': {{ en: 'I/O & State Contract', ja: '入出力・状態契約', zh: '输入输出与状态契约' }},
    '입출력 형식 · 스키마 지침': {{ en: 'I/O Format & Schema Spec', ja: '入出力形式・スキーマ指針', zh: '输入输出格式规范' }},
    '대응 자동 테스트 게이트': {{ en: 'Automated Unit Test Gate', ja: '自動テストゲート', zh: '自动单元测试门禁' }},
    '연결된 평가/테스트': {{ en: 'Linked Eval / Test', ja: '対応テスト・評価', zh: '关联评估与测试' }},
    '검증 · 근거 기준 명시': {{ en: 'Verification & Evidence Rules', ja: '検証・根拠基準', zh: '验证与证据标准' }},
    '사전 검증 / 드라이런 게이트': {{ en: 'Preflight / Dry-Run Gate', ja: '事前検証・ドライラン', zh: '预检与干跑门禁' }},
    '실행 상한 (timeout/max_steps)': {{ en: 'Execution Bounds (timeout/max_steps)', ja: '実行上限 (timeout/max_steps)', zh: '执行上限 (timeout/max_steps)' }},
    '루프 · 비용 · 발행량 상한': {{ en: 'Loop / Budget / Rate Caps', ja: 'ループ・予算・件数上限', zh: '循环/预算/频率上限' }},
    '금지 · 제약 · 상한 규칙': {{ en: 'Forbidden Actions & Bounds', ja: '禁止・制約・上限ルール', zh: '禁止项与边界规则' }},
    '모델 · 도구 권한 고정': {{ en: 'Pinned Model & Tool Scope', ja: 'モデル・ツール権限固定', zh: '固定模型与工具权限' }},
    '권한 · 샌드박스 · 세션 격리': {{ en: 'Sandbox & Session Isolation', ja: '権限・サンドボックス隔離', zh: '权限与沙箱隔离' }},
    '안전 가드레일 (dry-run/락/검증)': {{ en: 'Safety Guardrails (dry-run/lock)', ja: '安全ガードレール (dry-run/ロック)', zh: '安全护栏 (dry-run/锁)' }},
    '시크릿 위생': {{ en: 'Secret Hygiene', ja: 'シークレット衛生', zh: '密钥卫生' }},
    '구조화 로깅/트레이스': {{ en: 'Structured Logging & Trace', ja: '構造化ログ・トレース', zh: '结构化日志与追踪' }},
    '전용 로그 및 무에러 상태': {{ en: 'Dedicated Logs & Clean Health', ja: '専用ログ・エラー無し', zh: '专用日志与无报错' }},
    '에러 핸들링 및 복구': {{ en: 'Error Handling & Recovery', ja: '例外処理・復旧', zh: '异常处理与恢复' }},
    '장애 복구 · 예외 처리': {{ en: 'Failure Recovery & Retries', ja: '障害復旧・例外処理', zh: '故障恢复与重试' }},
    '역할 · 목표 명확성': {{ en: 'Role & Goal Clarity', ja: '役割・目標の明確性', zh: '角色与目标清晰度' }},
    '구현 완성도': {{ en: 'Implementation Depth', ja: '実装完成度', zh: '实现完整度' }},
    '지침 완성도': {{ en: 'Spec Depth', ja: '仕様完成度', zh: '规范完整度' }},
    '상위 프로젝트 문서화': {{ en: 'Project Documentation', ja: 'プロジェクト文書化', zh: '项目文档完整度' }},
    '데몬 설정 · 런타임 구조화': {{ en: 'Daemon Config Structure', ja: 'デーモン設定構造化', zh: '守护配置结构化' }},
    '트리거 · 엔진 · 도구 분리 완성도': {{ en: 'Trigger / Engine / Tool Separation', ja: 'トリガー・エンジン・ツール分離', zh: '触发/引擎/工具分离' }},
    '파일 수정 · 진화 이력': {{ en: 'Git Commit & Evolution History', ja: 'ファイル更新・進化履歴', zh: '提交与演进历史' }},
    '지속적 유지보수 이력': {{ en: 'Sustained Maintenance History', ja: '継続的保守履歴', zh: '持续维护记录' }},
    '실사용 활동성': {{ en: 'Live Activity', ja: '実稼働アクティビティ', zh: '实战活跃度' }},
    '세션 실제 스폰 횟수': {{ en: 'Observed Session Spawns', ja: '実セッション起動回数', zh: '真实会话调用次数' }},
    'launchd 실시간 활성 상태': {{ en: 'Live launchd Status', ja: 'launchd 稼働状態', zh: 'launchd 实时状态' }},
    '최근 실행 · 로그 신선도': {{ en: 'Recent Run & Log Freshness', ja: '直近実行・ログ鮮度', zh: '近期运行与日志新鲜度' }},
    '스키마/타입 정의됨': {{ en: 'Schema/types defined', ja: 'スキーマ・型定義済み', zh: '已定义模式/类型' }},
    '명시적 스키마 없음': {{ en: 'No explicit schema', ja: '明示的スキーマなし', zh: '缺少显式模式' }},
    '구조화 스키마/상태 파일 확인됨': {{ en: 'Structured schema/state file found', ja: '構造化スキーマ・状態ファイル確認', zh: '已确认结构化状态契约' }},
    '명시적 입출력 스키마 보강 권장': {{ en: 'Explicit I/O schema recommended', ja: '明示的入出力スキーマ推奨', zh: '建议补充显式输入输出模式' }},
    '입출력 형식 명시': {{ en: 'I/O format specified', ja: '入出力形式明記', zh: '已明确输入输出格式' }},
    '대응 테스트 확인됨': {{ en: 'Matching tests found', ja: '対応テスト確認済み', zh: '已确认对应测试' }},
    '대응 테스트 없음': {{ en: 'No matching test', ja: '対応テストなし', zh: '缺少对应测试' }},
    '전용 테스트 없음': {{ en: 'No dedicated test', ja: '専用テストなし', zh: '缺少专用测试' }},
    '검증 절차 포함': {{ en: 'Verification steps included', ja: '検証手順あり', zh: '包含验证流程' }},
    '실행 상한 설정됨': {{ en: 'Execution bounds configured', ja: '実行上限設定済み', zh: '已配置执行上限' }},
    '실행 상한 없음': {{ en: 'No execution bounds', ja: '実行上限なし', zh: '缺少执行上限' }},
    '상한 미확인': {{ en: 'Bounds unconfirmed', ja: '上限未確認', zh: '未确认上限' }},
    '예산/횟수 상한 명시됨': {{ en: 'Budget/rate caps specified', ja: '予算・回数上限明記', zh: '已明确预算与次数上限' }},
    '하드 스톱 꺼짐 (보강 필요)': {{ en: 'Hard stop disabled (needs hardening)', ja: 'ハードストップ無効（補強推奨）', zh: '硬停止未开启（建议加固）' }},
    '제약 규칙 명시': {{ en: 'Constraint rules specified', ja: '制約ルール明記', zh: '已明确约束规则' }},
    '모델/도구 명시됨': {{ en: 'Model/tools pinned', ja: 'モデル・ツール明記', zh: '已固定模型与工具' }},
    '가드레일 코드 포함': {{ en: 'Guardrail code present', ja: 'ガードレール実装済み', zh: '包含安全护栏代码' }},
    '가드레일 보강 권장': {{ en: 'Guardrails recommended', ja: 'ガードレール補強推奨', zh: '建议补充安全护栏' }},
    '--dry-run / lock / STOP 안전장치 보유': {{ en: 'Has --dry-run / lock / STOP guardrails', ja: '--dry-run / ロック / STOP 安全機構あり', zh: '具备 --dry-run / 锁 / STOP 保护' }},
    '드라이런 또는 실행 락 미확인': {{ en: 'Dry-run or lock unconfirmed', ja: 'ドライランまたはロック未確認', zh: '未确认干跑或执行锁' }},
    '환경변수 분리 양호': {{ en: 'Env vars cleanly separated', ja: '環境変数分離良好', zh: '环境变量分离良好' }},
    '하드코딩 시크릿 없음': {{ en: 'No hardcoded secrets', ja: 'ハードコード秘密情報なし', zh: '无硬编码密钥' }},
    '하드코딩 없음(.env.example 권장)': {{ en: 'No hardcoded secrets (.env.example recommended)', ja: 'ハードコードなし（.env.example推奨）', zh: '无硬编码密钥（建议加 .env.example）' }},
    '시크릿 분리 (plist 하드코딩 부재)': {{ en: 'Secrets separated (clean plist)', ja: 'シークレット分離（plist清浄）', zh: '密钥分离良好（plist 无硬编码）' }},
    '로깅/트레이스 포함': {{ en: 'Logging/trace included', ja: 'ログ・トレース実装済み', zh: '包含日志与追踪' }},
    '로깅/트레이스 없음': {{ en: 'No logging/trace', ja: 'ログ・トレースなし', zh: '缺少日志与追踪' }},
    '로그 경로 설정 및 최근 무에러': {{ en: 'Log path configured & error-free', ja: 'ログ設定済み・直近エラー無し', zh: '日志路径正常且近期无报错' }},
    '예외/복구 경로 포함': {{ en: 'Exception/recovery path present', ja: '例外・復旧経路あり', zh: '包含异常与恢复路径' }},
    '예외 처리 없음': {{ en: 'No exception handling', ja: '例外処理なし', zh: '缺少异常处理' }},
    'KeepAlive / 예외 복구 경로 확인': {{ en: 'KeepAlive / recovery path verified', ja: 'KeepAlive・復旧経路確認', zh: '已确认 KeepAlive 与恢复路径' }},
    '명시적 재시도/복구 보강 권장': {{ en: 'Explicit retry/recovery recommended', ja: '明示的リトライ・復旧推奨', zh: '建议补充显式重试与恢复' }},
    '역할 정의됨': {{ en: 'Role defined', ja: '役割定義済み', zh: '角色已定义' }},
    'README 존재': {{ en: 'README present', ja: 'README あり', zh: '已包含 README' }},
    '현재 실행/로드됨 (Running)': {{ en: 'Loaded & Running', ja: '実行・ロード済み (Running)', zh: '已加载并运行中 (Running)' }},
    '세션 격리 / 안전 계약 확인': {{ en: 'Session isolation & safety verified', ja: 'セッション隔離・安全契約確認', zh: '已确认会话隔离与安全契约' }},
    '권한 격리 수준 명시 권장': {{ en: 'Explicit sandbox level recommended', ja: '権限隔離レベルの明記推奨', zh: '建议明确权限隔离级别' }},
    '--sandbox danger-full-access 사용 중': {{ en: 'Using --sandbox danger-full-access', ja: '--sandbox danger-full-access 使用中', zh: '正在使用 --sandbox danger-full-access' }},
    '연결 도구/채널/엔진 명확히 구성됨': {{ en: 'Tools/channels/engine cleanly wired', ja: 'ツール・チャネル・エンジン明確構成', zh: '工具/渠道/引擎配置清晰' }},
    '120일 이상 미수정 방치 코드 에이전트': {{ en: 'Untouched dormant code agent (120+ days)', ja: '120日以上未更新の休止コードエージェント', zh: '超过 120 天未更新的休眠代码智能体' }},
    '대응 자동 테스트 파일 부재': {{ en: 'Missing matching automated test file', ja: '対応する自動テストファイルが不在', zh: '缺少对应的自动化测试文件' }},
    '루프 실행 상한(max_steps / timeout / budget) 미확인': {{ en: 'Loop execution bounds (max_steps/timeout/budget) unconfirmed', ja: 'ループ実行上限 (max_steps/timeout/budget) 未確認', zh: '未确认循环执行上限 (max_steps/timeout/budget)' }},
    '입출력 타입/스키마 계약 미정의 — 상위 레이어 결합 시 드리프트 위험': {{ en: 'I/O type/schema contract undefined — drift risk on integration', ja: '入出力型/スキーマ契約未定義 — 結合時ドリフトリスク', zh: '未定义输入输出类型契约 — 集成时存在漂移风险' }},
    '실행 횟수·비용 상한(--budget / --max-posts / timeout) 미확인': {{ en: 'Run count/cost cap (--budget / --max-posts / timeout) unconfirmed', ja: '実行回数・コスト上限未確認', zh: '未确认执行次数与成本上限' }},
    '과도한 샌드박스 권한 (--sandbox danger-full-access) — 최소 권한 격리 권장': {{ en: 'Overly broad sandbox (--sandbox danger-full-access) — least privilege recommended', ja: '過度なサンドボックス権限 — 最小権限隔離を推奨', zh: '沙箱权限过大 — 建议采用最小权限隔离' }},
    '도구 루프 강제 중단 꺼짐 (hard_stop_enabled=false, max_turns=500)': {{ en: 'Tool loop hard stop disabled (hard_stop_enabled=false, max_turns=500)', ja: 'ツールループ強制停止が無効 (hard_stop_enabled=false, max_turns=500)', zh: '工具循环硬停止未开启 (hard_stop_enabled=false, max_turns=500)' }},
  }};

  function trData(text) {{
    if (!text || state.lang === 'ko') return String(text ?? '');
    const s = String(text);
    const L = state.lang;
    if (DATA_TR[s] && DATA_TR[s][L]) return DATA_TR[s][L];
    if (s.includes(' · ')) {{
      return s.split(' · ').map(part => trData(part)).join(' · ');
    }}
    let m;
    if ((m = s.match(/^(\\d+)줄$/))) return L === 'en' ? `${{m[1]}} lines` : L === 'ja' ? `${{m[1]}}行` : `${{m[1]}} 行`;
    if ((m = s.match(/^타겟 코드\\/설정 (\\d+)줄$/))) return L === 'en' ? `Target code/config: ${{m[1]}} lines` : L === 'ja' ? `対象コード・設定 ${{m[1]}}行` : `目标代码/配置 ${{m[1]}} 行`;
    if ((m = s.match(/^실제 세션 스폰 (\\d+)회$/))) return L === 'en' ? `${{m[1]}} real session spawns` : L === 'ja' ? `実セッション起動 ${{m[1]}}回` : `真实会话调用 ${{m[1]}} 次`;
    if ((m = s.match(/^일회용\\/미사용 초안 \\(세션 스폰 (\\d+)회\\)$/))) return L === 'en' ? `Unused one-off draft (${{m[1]}} spawns)` : L === 'ja' ? `未使用ドラフト（起動 ${{m[1]}}回）` : `未使用草稿（调用 ${{m[1]}} 次）`;
    if ((m = s.match(/^파일 커밋 (\\d+)회 \\(최근 30일 (\\d+)회\\)$/))) return L === 'en' ? `${{m[1]}} commits (${{m[2]}} in 30d)` : L === 'ja' ? `コミット ${{m[1]}}回（直近30日 ${{m[2]}}回）` : `提交 ${{m[1]}} 次（近30天 ${{m[2]}} 次）`;
    if ((m = s.match(/^일일 상한 (\\d+)건$/))) return L === 'en' ? `Daily cap ${{m[1]}}` : L === 'ja' ? `日次上限 ${{m[1]}}件` : `每日上限 ${{m[1]}} 次`;
    if ((m = s.match(/^상태:\\s*(.+)$/))) return L === 'en' ? `Status: ${{m[1]}}` : L === 'ja' ? `状態: ${{m[1]}}` : `状态: ${{m[1]}}`;
    return s;
  }}

  const KIND_COLORS = {{
    'daemon-agent': ['#e11d48', '#fda4af'],
    'loop-agent': ['#2563eb', '#93c5fd'],
    'active-subagent': ['#059669', '#6ee7b7'],
    'mcp-server': ['#7c3aed', '#c4b5fd'],
    'hook-mod': ['#d97706', '#fcd34d'],
  }};

  function botSvg(name, kind, tier, status, size = 34) {{
    let h = 2166136261 >>> 0;
    const seed = name + ':' + kind;
    for (let i = 0; i < seed.length; i++) h = Math.imul(h ^ seed.charCodeAt(i), 16777619) >>> 0;
    const [body, accent] = KIND_COLORS[kind] || ['#334155', '#94a3b8'];
    let r = '';
    if (kind === 'daemon-agent') {{
      r += `<rect x="2" y="0" width="1" height="1" fill="${{accent}}"/><rect x="5" y="0" width="1" height="1" fill="${{accent}}"/><rect x="3" y="1" width="2" height="1" fill="${{body}}"/>`;
    }} else if (kind === 'loop-agent') {{
      r += `<rect x="3" y="0" width="2" height="1" fill="${{accent}}"/><rect x="3.5" y="1" width="1" height="1" fill="${{body}}"/>`;
    }} else if (kind === 'active-subagent') {{
      r += `<rect x="2" y="0" width="1" height="1" fill="${{accent}}"/><rect x="3.5" y="0" width="1" height="1" fill="${{accent}}"/><rect x="5" y="0" width="1" height="1" fill="${{accent}}"/><rect x="2" y="1" width="4" height="1" fill="${{accent}}"/>`;
    }} else {{
      r += `<rect x="1" y="1" width="1" height="2" fill="${{accent}}"/><rect x="6" y="1" width="1" height="2" fill="${{accent}}"/>`;
    }}
    for (let row = 2; row < 7; row++) {{
      for (let col = 1; col < 4; col++) {{
        const bit = (h >>> ((row - 2) * 3 + (col - 1))) & 1;
        if (bit || (row >= 3 && row <= 5 && col >= 2)) {{
          r += `<rect x="${{col}}" y="${{row}}" width="1" height="1" fill="${{body}}"/><rect x="${{7 - col}}" y="${{row}}" width="1" height="1" fill="${{body}}"/>`;
        }}
      }}
    }}
    r += `<rect x="2" y="7" width="1" height="1" fill="${{accent}}"/><rect x="5" y="7" width="1" height="1" fill="${{accent}}"/>`;
    if (status === 'Dormant' || status === 'Disabled') {{
      r += `<rect x="2" y="4" width="1.2" height="0.45" fill="#fff"/><rect x="4.8" y="4" width="1.2" height="0.45" fill="#fff"/><text x="6.4" y="2.2" font-size="2.1" font-weight="800" fill="#94a3b8">z</text>`;
    }} else if (tier === 'S' || tier === 'A' || status === 'Running') {{
      r += `<rect x="2.1" y="3.5" width="1.1" height="1.1" rx="0.2" fill="#fff"/><rect x="4.8" y="3.5" width="1.1" height="1.1" rx="0.2" fill="#fff"/><rect x="3" y="5.3" width="2" height="0.5" rx="0.2" fill="#fff"/>`;
    }} else {{
      r += `<rect x="2.2" y="3.6" width="1" height="1" fill="#fff"/><rect x="4.8" y="3.6" width="1" height="1" fill="#fff"/><rect x="3.2" y="5.4" width="1.6" height="0.45" fill="#fff"/>`;
    }}
    return `<svg viewBox="0 0 8 8" width="${{size}}" height="${{size}}" shape-rendering="crispEdges" aria-hidden="true">${{r}}</svg>`;
  }}

  // Theme toggle
  const themeBtn = document.getElementById('theme-toggle');
  function syncThemeBtn() {{
    const t = UI[state.lang];
    themeBtn.textContent = document.documentElement.getAttribute('data-theme') === 'dark' ? t.light : t.dark;
  }}
  themeBtn.addEventListener('click', () => {{
    const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    syncThemeBtn();
  }});

  document.getElementById('optin-btn').addEventListener('click', (e) => {{
    navigator.clipboard.writeText(document.getElementById('optin-json').textContent);
    e.target.textContent = UI[state.lang].opt_ok;
    setTimeout(() => {{ e.target.textContent = UI[state.lang].opt_b; }}, 1400);
  }});

  // Roster gallery
  const roster = document.getElementById('roster-grid');
  function renderRoster() {{
    const t = UI[state.lang];
    roster.innerHTML = DATA.live.map(a => `
      <button class="bot-tile" type="button" data-pick="${{esc(a.name)}}" title="${{esc(a.repo)}} · ${{esc(trData(a.role))}}">
        <div>${{botSvg(a.name, a.kind, a.tier, a.status, 40)}}</div>
        <div class="bot-tile-name">${{esc(a.name)}}</div>
        <div class="bot-tile-sub">${{t.pts(a.score)}} · ${{esc(a.status)}}</div>
      </button>
    `).join('');
    roster.querySelectorAll('.bot-tile').forEach(btn => {{
      btn.addEventListener('click', () => {{
        state.tab = 'live';
        document.querySelectorAll('.tab').forEach(tb => tb.classList.toggle('active', tb.dataset.tab === 'live'));
        const inp = document.getElementById('search-input');
        inp.value = btn.dataset.pick;
        state.q = btn.dataset.pick.toLowerCase();
        render();
        document.getElementById('stage').scrollIntoView({{ behavior: 'smooth', block: 'start' }});
      }});
    }});
  }}

  function applyLang(next) {{
    state.lang = UI[next] ? next : 'ko';
    try {{ localStorage.setItem('fd_lang', state.lang); }} catch (_) {{}}
    document.documentElement.lang = state.lang === 'zh' ? 'zh-CN' : state.lang;
    const t = UI[state.lang];
    const ax = AXES_I18N[state.lang];
    document.title = t.title;
    document.querySelectorAll('.lang-btn').forEach(b => b.classList.toggle('active', b.dataset.lang === state.lang));
    document.getElementById('brand-meta').textContent = t.meta(M.scanned_date || '');
    const back = document.getElementById('back-home');
    if (back) {{ back.textContent = t.back; back.href = './index.html?lang=' + state.lang; }}
    document.getElementById('mode-badge').textContent = DATA.is_nda ? t.nda : t.local;
    syncThemeBtn();
    document.getElementById('rel-summary').innerHTML = t.rel(M.overall_top, M.arch_top, M.primary_arch);
    document.getElementById('insight-line').innerHTML = t.insight(M, ax[M.best_ax] || M.best_ax, ax[M.worst_ax] || M.worst_ax);
    document.getElementById('kpi-daemon-l').textContent = t.k_daemon;
    document.getElementById('kpi-daemon-v').textContent = t.cnt(M.daemon_cnt);
    document.getElementById('kpi-loop-l').textContent = t.k_loop;
    document.getElementById('kpi-loop-v').textContent = t.cnt(M.loop_cnt);
    document.getElementById('kpi-sub-l').textContent = t.k_sub;
    document.getElementById('kpi-sub-v').textContent = t.cnt(M.sub_cnt);
    document.getElementById('kpi-draft-l').textContent = t.k_draft;
    document.getElementById('kpi-draft-v').textContent = t.cnt(M.draft_cnt);
    document.getElementById('kpi-infra-l').textContent = t.k_infra;
    document.getElementById('kpi-infra-v').textContent = t.cnt(M.infra_cnt);
    document.querySelectorAll('text[data-ax]').forEach(el => {{
      const k = el.getAttribute('data-ax');
      el.textContent = `${{ax[k] || k}} ${{el.getAttribute('data-val')}}`;
    }});
    document.getElementById('roster-title').textContent = t.roster_h(M.live_cnt);
    document.getElementById('roster-legend').textContent = t.roster_leg;
    document.getElementById('tab-live').textContent = t.t_live(M.live_cnt);
    document.getElementById('tab-drafts').textContent = t.t_drafts(M.draft_cnt);
    document.getElementById('tab-infra').textContent = t.t_infra(M.infra_cnt);
    document.getElementById('tab-compare').textContent = t.t_compare;
    document.getElementById('search-input').placeholder = t.search_ph;
    document.getElementById('clear-search').textContent = t.clear;
    document.getElementById('optin-title').textContent = t.opt_t;
    document.getElementById('optin-desc').textContent = t.opt_d;
    document.getElementById('optin-btn').textContent = t.opt_b;
    renderRoster();
    render();
  }}
  document.querySelectorAll('.lang-btn').forEach(b => b.addEventListener('click', () => applyLang(b.dataset.lang)));

  document.querySelectorAll('.tab').forEach(btn => {{
    btn.addEventListener('click', () => {{
      document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      state.tab = btn.dataset.tab;
      render();
    }});
  }});
  document.getElementById('search-input').addEventListener('input', e => {{ state.q = e.target.value.trim().toLowerCase(); render(); }});
  document.getElementById('clear-search').addEventListener('click', () => {{ document.getElementById('search-input').value = ''; state.q = ''; render(); }});

  function renderLiveCard(a) {{
    const t = UI[state.lang];
    const an = a.anatomy || {{}};
    const tools = (an.tools_mcps || []).map(trData).join(', ') || t.def_tool;
    const warnHtml = (a.warnings && a.warnings.length)
      ? `<div class="warn-box"><ul>${{a.warnings.map(w => `<li>${{esc(trData(w))}}</li>`).join('')}}</ul></div>`
      : '';
    const checks = (a.checks || []).map(c =>
      `<li><span class="st-${{c.status.toLowerCase()}}">${{esc(c.status)}}</span>${{esc(trData(c.label))}} — ${{esc(trData(c.detail))}}</li>`
    ).join('');
    const spawnBadge = a.spawns > 0 ? `<span class="pill pill-spawn">${{t.spawns(a.spawns)}}</span>` : '';
    const statusCls = (a.status === 'Running' || a.status === 'Active') ? 'pill pill-run' : 'pill';
    const kindCls = a.kind === 'daemon-agent' ? 'pill pill-daemon' : 'pill';
    return `
      <details class="ag-card ${{a.kind === 'daemon-agent' ? 'daemon-card' : ''}}">
        <summary>
          <div class="ag-head">
            <div class="ag-id">
              ${{botSvg(a.name, a.kind, a.tier, a.status, 30)}}
              <span class="tier tier-${{esc(a.tier)}}">${{esc(a.tier)}}</span>
              <span class="ag-name">${{esc(a.name)}}</span>
              <span class="${{kindCls}}">${{esc(trData(a.kind_label))}}</span>
              <span class="${{statusCls}}">${{esc(a.status)}}</span>
              ${{spawnBadge}}
              <span class="pill">${{esc(a.machine)}}</span>
            </div>
            <div><strong style="font-size:1.15rem;">${{a.score}}</strong><span class="muted"> / 100</span></div>
          </div>
          <p class="ag-role">${{esc(trData(a.role))}}</p>
          <div class="flow-bar">
            <span class="flow-node"><b>${{t.f_trig}}</b>${{esc(trData(an.trigger || '-'))}}</span>
            <span class="flow-arrow">➔</span>
            <span class="flow-node"><b>${{t.f_eng}}</b>${{esc(trData(an.engine || '-'))}}</span>
            <span class="flow-arrow">➔</span>
            <span class="flow-node"><b>${{t.f_tool}}</b>${{esc(tools)}}</span>
            <span class="flow-arrow">➔</span>
            <span class="flow-node"><b>${{t.f_con}}</b>${{esc(trData(an.contract || '-'))}}</span>
          </div>
          ${{warnHtml}}
          ${{a.path ? `<div class="mono">${{esc(a.repo)}} · ${{esc(a.path)}}</div>` : `<div class="mono">${{esc(a.repo)}}</div>`}}
        </summary>
        <ul class="chk-list">${{checks}}</ul>
      </details>
    `;
  }}

  function render() {{
    const t = UI[state.lang];
    const stage = document.getElementById('stage');
    const q = state.q;

    if (state.tab === 'live') {{
      const list = DATA.live.filter(a => !q || JSON.stringify(a).toLowerCase().includes(q));
      if (!list.length) {{ stage.innerHTML = `<p class="muted" style="text-align:center;padding:24px;">${{t.no_live}}</p>`; return; }}
      const daemons = list.filter(a => a.kind === 'daemon-agent');
      const loops = list.filter(a => a.kind === 'loop-agent');
      const subs = list.filter(a => a.kind === 'active-subagent');
      let out = '';
      if (daemons.length) out += `<h3 class="sec-title">${{t.s_daemon(daemons.length)}}</h3>` + daemons.map(renderLiveCard).join('');
      if (loops.length) out += `<h3 class="sec-title">${{t.s_loop(loops.length)}}</h3>` + loops.map(renderLiveCard).join('');
      if (subs.length) out += `<h3 class="sec-title">${{t.s_sub(subs.length)}}</h3>` + subs.map(renderLiveCard).join('');
      stage.innerHTML = out;
    }} else if (state.tab === 'drafts') {{
      const list = DATA.drafts.filter(d => !q || (d.name + ' ' + d.repo + ' ' + d.reason).toLowerCase().includes(q));
      const byRepo = new Map();
      for (const d of list) {{
        if (!byRepo.has(d.repo)) byRepo.set(d.repo, []);
        byRepo.get(d.repo).push(d);
      }}
      stage.innerHTML = [...byRepo.entries()].sort((a, b) => b[1].length - a[1].length).map(([repo, items]) => `
        <details class="acc"${{q ? ' open' : ''}}>
          <summary><span>${{esc(repo)}} <span class="muted">(${{t.cnt(items.length)}})</span></span><span class="muted" style="font-size:0.82rem;">${{t.draft_rev}}</span></summary>
          <div class="acc-body">
            <table>
              <thead><tr><th>${{t.th_name}}</th><th>${{t.th_reason}}</th><th>${{t.th_spawn}}</th><th>${{t.th_mach}}</th></tr></thead>
              <tbody>${{items.map(x => `<tr><td><strong>${{esc(x.name)}}</strong>${{x.path ? `<div class="mono">${{esc(x.path)}}</div>` : ''}}</td><td>${{esc(trData(x.reason))}}</td><td>${{t.times(x.spawns)}}</td><td>${{esc(x.machine)}}</td></tr>`).join('')}}</tbody>
            </table>
          </div>
        </details>
      `).join('') || `<p class="muted" style="text-align:center;padding:24px;">${{t.no_draft}}</p>`;
    }} else if (state.tab === 'infra') {{
      const list = DATA.infra.filter(x => !q || (x.name + ' ' + x.repo + ' ' + x.kind_label + ' ' + x.role).toLowerCase().includes(q));
      stage.innerHTML = `
        <table>
          <thead><tr><th>${{t.th_infra}}</th><th>${{t.th_kind}}</th><th>${{t.th_proj}}</th><th>${{t.th_mach}}</th><th>${{t.th_desc}}</th></tr></thead>
          <tbody>${{list.map(x => `<tr><td><strong>${{esc(x.name)}}</strong>${{x.path ? `<div class="mono">${{esc(x.path)}}</div>` : ''}}</td><td><span class="pill">${{esc(trData(x.kind_label))}}</span></td><td>${{esc(x.repo)}}</td><td>${{esc(x.machine)}}</td><td>${{esc(trData(x.role))}}</td></tr>`).join('')}}</tbody>
        </table>
      `;
    }} else {{
      const archHtml = (DATA.archetypes || []).map(a => `
        <div style="margin-bottom:14px;">
          <div style="display:flex;justify-content:space-between;font-size:0.9rem;"><strong>${{esc(a.label)}}</strong><span class="muted">${{t.arch_stat(a)}}</span></div>
          <div class="bar-bg"><div class="bar-fill" style="width:${{Math.min(100, Math.round(a.avg_score))}}%"></div></div>
        </div>
      `).join('');
      const machHtml = (DATA.machines || []).map(m => `
        <tr><td><strong>${{esc(m.machine)}}</strong></td><td>${{t.cnt(m.live_count)}}</td><td>${{t.cnt(m.daemon_count)}}</td><td>${{t.cnt(m.loop_count)}}</td><td>${{t.cnt(m.subagent_count)}}</td><td><strong>${{m.avg_score}}</strong></td></tr>
      `).join('');
      stage.innerHTML = `
        <h3 class="sec-title">${{t.s_arch}}</h3>
        ${{archHtml}}
        <h3 class="sec-title" style="margin-top:24px;">${{t.s_mach}}</h3>
        <table>
          <thead><tr><th>${{t.th_mach}}</th><th>${{t.th_tot}}</th><th>${{t.th_dm}}</th><th>${{t.th_lp}}</th><th>${{t.th_sb}}</th><th>${{t.th_avg}}</th></tr></thead>
          <tbody>${{machHtml}}</tbody>
        </table>
      `;
    }}
  }}

  const qsLang = new URLSearchParams(location.search).get('lang');
  const savedLang = (() => {{ try {{ return localStorage.getItem('fd_lang'); }} catch (_) {{ return null; }} }})();
  const navLang = (navigator.language || 'ko').toLowerCase();
  const initLang = (qsLang && UI[qsLang]) ? qsLang : ((savedLang && UI[savedLang]) ? savedLang : (navLang.startsWith('ko') ? 'ko' : navLang.startsWith('ja') ? 'ja' : navLang.startsWith('zh') ? 'zh' : 'en'));
  applyLang(initLang);
}})();
</script>
</body>
</html>
"""


def render_report_md(audit: dict[str, Any]) -> str:
    s = audit["summary"]
    rel = s["relative"]
    lines = [
        "# agent-doctor v5.0 실전 에이전트 심층 진단 리포트",
        "",
        f"- 스캔 장비: {', '.join(m.get('label', 'unknown') for m in audit.get('machines', [audit.get('machine', {})]))}",
        f"- 실전 에이전트: **{s['live_agents_count']}개** (상시 데몬 **{s['daemon_agents_count']}** · 코드 루프 **{s['loop_agents_count']}** · 실전 서브에이전트 **{s['active_subagents_count']}**)",
        f"- 분리 보관: 정리 후보(일회용·비활성) **{s['archived_drafts_count']}개** · 하네스/도구 인프라(MCP·훅) **{s['supporting_infra_count']}개**",
        f"- 종합 절대점수: **{s['overall_score']} / 100 (Tier {s['overall_tier']})** (홈 하네스 보너스 +{s['home_ecosystem_bonus']})",
        f"- 상대점수: 전체 **상위 {rel['overall_top_percent']}%** / 주력 유형({s['primary_archetype_label']}) 내 **상위 {rel['archetype_top_percent']}%**",
        "",
        "## 1. 5축 점수 (실전 에이전트 가중 평균)",
        "",
        "| 축 | 점수 (20점 만점) |",
        "| --- | ---: |",
    ]
    for k, label in AXIS_LABELS:
        lines.append(f"| {label} | {s['overall_axes'].get(k, 0.0)} |")

    lines.extend(["", "## 2. 상시 · 스케줄 데몬 에이전트 심층 진단", "", "| 데몬 | 장비 | 점수 | 상태 | 트리거 | 엔진 | 연결 도구·MCP | 처방 경고 |", "| --- | --- | ---: | --- | --- | --- | --- | --- |"])
    for ag in audit.get("live_agents", []):
        if ag["kind"] != "daemon-agent":
            continue
        an = ag.get("anatomy", {})
        tools = ", ".join(an.get("tools_mcps", [])) or "-"
        warns = " / ".join(ag.get("doctor_warnings", [])) or "양호"
        lines.append(
            f"| `{ag['agent_name']}` | {ag['source_machine']} | {ag['score']['total']} | {ag['usage_status']} | {an.get('trigger', '-')} | {an.get('engine', '-')} | {tools} | {warns} |"
        )

    lines.extend(["", "## 3. 코드 루프 & 실전 서브에이전트", "", "| 에이전트 | 프로젝트 | 구분 | 점수 | 등급 | 상태 | 스폰 | 처방 경고 |", "| --- | --- | --- | ---: | :---: | --- | ---: | --- |"])
    for ag in audit.get("live_agents", []):
        if ag["kind"] == "daemon-agent":
            continue
        warns = " / ".join(ag.get("doctor_warnings", [])[:2]) or "양호"
        lines.append(
            f"| `{ag['agent_name']}` | {ag['repo_name']} | {ag['kind_label']} | {ag['score']['total']} | {ag['score']['tier']} | {ag['usage_status']} | {ag['spawn_count']}회 | {warns} |"
        )

    lines.extend(["", f"## 4. 정리 후보 · 일회용 초안 ({s['archived_drafts_count']}개)", ""])
    by_repo_d: dict[str, list[str]] = {}
    for d in audit.get("archived_drafts", []):
        by_repo_d.setdefault(d["repo_name"], []).append(d["agent_name"])
    for r, names in sorted(by_repo_d.items(), key=lambda x: (-len(x[1]), x[0])):
        lines.append(f"- **{r}** ({len(names)}개): {', '.join(names[:8])}{' 외' if len(names) > 8 else ''}")

    lines.extend(["", f"## 5. 하네스 · 도구 인프라 ({s['supporting_infra_count']}개 — 에이전트 점수 제외)", ""])
    mcp_cnt = sum(1 for x in audit.get("supporting_infra", []) if x["kind"] == "mcp-server")
    hook_cnt = sum(1 for x in audit.get("supporting_infra", []) if x["kind"] == "hook-mod")
    lines.append(f"- MCP 서버: {mcp_cnt}개 · 실행형 훅/모드: {hook_cnt}개")

    return "\n".join(lines) + "\n"


def render_share_card_svg(nda_audit: dict[str, Any]) -> str:
    s = nda_audit["summary"]
    rel = s["relative"]
    mascot = _bot_avatar_svg(s["primary_archetype"], "daemon-agent", s["overall_tier"], "Running", size=88)
    mascot_inner = mascot.split(">", 1)[1].rsplit("</svg>", 1)[0]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="220" viewBox="0 0 640 220" role="img" aria-label="agent-doctor score card">
  <rect width="640" height="220" rx="16" fill="#ffffff" stroke="#e2e8f0" stroke-width="2"/>
  <rect x="0" y="0" width="8" height="220" rx="4" fill="#1d4ed8"/>
  <text x="34" y="42" fill="#1d4ed8" font-family="-apple-system,Segoe UI,sans-serif" font-size="14" font-weight="700">AGENT-DOCTOR v5 · NDA VERIFIED PROFILE</text>
  <text x="34" y="108" fill="#0f172a" font-family="-apple-system,Segoe UI,sans-serif" font-size="56" font-weight="800">{s['overall_score']}</text>
  <text x="164" y="108" fill="#475569" font-family="-apple-system,Segoe UI,sans-serif" font-size="22" font-weight="600">/100 · Tier {html.escape(s['overall_tier'])}</text>
  <text x="34" y="148" fill="#0f172a" font-family="-apple-system,Segoe UI,sans-serif" font-size="15.5" font-weight="600">Live: {s['live_agents_count']} agents ({s['daemon_agents_count']} daemons · {s['loop_agents_count']} loops · {s['active_subagents_count']} subagents)</text>
  <text x="34" y="178" fill="#475569" font-family="-apple-system,Segoe UI,sans-serif" font-size="14">Overall Top {rel['overall_top_percent']}% · {html.escape(s['primary_archetype_label'])} Top {rel['archetype_top_percent']}%</text>
  <g transform="translate(508, 48) scale(11)" shape-rendering="crispEdges">{mascot_inner}</g>
  <text x="608" y="198" text-anchor="end" fill="#64748b" font-family="-apple-system,Segoe UI,sans-serif" font-size="12">100% Local Audit · Zero Code Uploaded</text>
</svg>
"""
