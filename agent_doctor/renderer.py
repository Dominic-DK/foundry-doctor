"""Render the v5.0 diagnosis console (full + NDA HTML), Markdown report, and SVG share card.

Layout of this module: translation tables, then the page (CSS, JS and HTML as raw strings with @@NAME@@ slots),
then the Python that reduces an audit to the console's data. The page strings are raw and are never f-strings, so
braces and regex backslashes are written exactly as the browser sees them.
"""

from __future__ import annotations

import html
import json
import math
import re
from typing import Any

from .prescriber import CHECK_ACTIONS, _axis_for, prescribe_agent, prescribe_audit
from .scorer import KIND_WEIGHTS

AXIS_LABELS: list[tuple[str, str]] = [
    ("contract_determinism", "입출력 계약"),
    ("control_safety", "상한·권한·안전"),
    ("observability_recovery", "관측·복구"),
    ("harness_modularity", "아키텍처 완성도"),
    ("maturity_usage", "실전 가동·사용"),
]

# UI copy. Every row is (en, ko, ja, zh), so a missing translation is a tuple-length error, not a silent fallback.
# "{n|agent|agents}" renders the number followed by the singular or plural form.
_UI: dict[str, tuple[str, str, str, str]] = {
    "title": ("agent-doctor v5.0: fleet diagnosis console", "agent-doctor v5.0 · 실전 에이전트 진단 콘솔", "agent-doctor v5.0 · 実稼働エージェント診断コンソール", "agent-doctor v5.0 · 实战智能体诊断控制台"),
    "meta": ("v5.0 · scanned {d}", "v5.0 · {d} 스캔", "v5.0 · {d} スキャン", "v5.0 · 扫描于 {d}"),
    "skip": ("Skip to the agent list", "에이전트 목록으로 건너뛰기", "エージェント一覧へ移動", "跳到智能体列表"),
    "back": ("Overview", "개요", "概要", "概览"),
    "mode_nda": ("NDA anonymized", "NDA 익명", "NDA 匿名", "NDA 匿名"),
    "mode_local": ("Local, full names", "로컬 전체 이름", "ローカル・実名表示", "本地完整名称"),
    "mode_nda_tip": ("Names, paths and repositories are replaced with aliases before rendering.", "이름·경로·저장소를 별칭으로 바꾼 뒤 렌더링했습니다.", "名前・パス・リポジトリを別名に置き換えてから描画しています。", "名称、路径与仓库在渲染前已替换为别名。"),
    "mode_local_tip": ("Contains real names and paths. Share the NDA file instead.", "실제 이름과 경로가 들어 있습니다. 공유할 때는 NDA 파일을 쓰세요.", "実名とパスを含みます。共有には NDA ファイルを使ってください。", "包含真实名称与路径。分享请使用 NDA 文件。"),
    "lang_aria": ("Language", "언어", "言語", "语言"),
    "to_dark": ("Switch to dark theme", "다크 테마로 전환", "ダークテーマに切り替え", "切换到深色主题"),
    "to_light": ("Switch to light theme", "라이트 테마로 전환", "ライトテーマに切り替え", "切换到浅色主题"),
    "dark": ("Dark", "다크", "ダーク", "深色"),
    "light": ("Light", "라이트", "ライト", "浅色"),
    # overview
    "h_score": ("Fleet score", "플릿 종합 점수", "フリート総合スコア", "舰队综合评分"),
    "tier": ("Tier {t}", "등급 {t}", "ランク {t}", "等级 {t}"),
    "rank": ("Top {o} overall, top {a} among {p}", "전체 상위 {o}, {p} 유형 내 상위 {a}", "全体の上位 {o}、{p} 内の上位 {a}", "总体前 {o}，{p} 类型内前 {a}"),
    "bench_seed": ("Compared with seed benchmark {v} (n={n}), not a live population.", "시드 벤치마크 {v}(n={n}) 기준이며 실측 모집단이 아닙니다.", "シードベンチマーク {v}（n={n}）との比較で、実測母集団ではありません。", "对比对象为种子基准 {v}（n={n}），并非真实总体。"),
    "bench_live": ("Compared with benchmark {v} (n={n}).", "벤치마크 {v}(n={n}) 기준입니다.", "ベンチマーク {v}（n={n}）との比較です。", "对比对象为基准 {v}（n={n}）。"),
    "design": ("Design", "설계", "設計", "设计"),
    "maturity": ("Maturity", "성숙도", "成熟度", "成熟度"),
    "bonus": ("Harness bonus", "하네스 보너스", "ハーネス加点", "Harness 加分"),
    "design_full": ("Design readiness", "설계 완성도", "設計完成度", "设计就绪度"),
    "maturity_full": ("Operational maturity", "실사용 성숙도", "運用成熟度", "运行成熟度"),
    "h_map": ("Design against maturity", "설계 완성도와 실사용 성숙도", "設計完成度と運用成熟度", "设计就绪度与运行成熟度"),
    "map_x": ("Design readiness (80)", "설계 완성도 (80)", "設計完成度 (80)", "设计就绪度 (80)"),
    "map_y": ("Maturity (20)", "성숙도 (20)", "成熟度 (20)", "成熟度 (20)"),
    "map_aria": ("Scatter plot of {n|live agent|live agents} by design score and maturity score. The table below lists the same data.", "실전 에이전트 {n}개를 설계 점수와 성숙도 점수로 배치한 산점도. 아래 표에 같은 데이터가 있습니다.", "実稼働エージェント {n} 体を設計スコアと成熟度スコアで配置した散布図。下の表に同じデータがあります。", "按设计分与成熟度分排布的 {n} 个实战智能体散点图。下方表格包含相同数据。"),
    "map_hollow": ("Hollow: has warnings", "빈 도형: 경고 있음", "中抜き: 警告あり", "空心：存在告警"),
    "map_stack": ("Agents with identical scores sit side by side.", "점수가 같은 에이전트는 나란히 놓습니다.", "同点のエージェントは並べて表示します。", "分数相同的智能体并排显示。"),
    "h_note": ("Doctor's note", "의사 소견", "診断所見", "诊断意见"),
    "note_1": ("{live|live agent was|live agents were} scored: {d} daemon, {l} code loop, {s} subagent. {dr|draft|drafts} and {i} infrastructure components are listed separately and never affect the score.", "실전 에이전트 {live}개를 채점했습니다(데몬 {d} · 코드 루프 {l} · 서브에이전트 {s}). 보관 초안 {dr}개와 인프라 {i}개는 따로 분류하며 점수에 넣지 않습니다.", "実稼働エージェント {live} 体を採点しました（デーモン {d}・コードループ {l}・サブエージェント {s}）。保管ドラフト {dr} 件とインフラ {i} 件は別に分類し、スコアには含めません。", "共为 {live} 个实战智能体评分（守护进程 {d}、代码循环 {l}、子智能体 {s}）。{dr} 个归档草稿和 {i} 个基础设施组件单独列出，不计入评分。"),
    "note_2": ("Strongest axis: {b}. Weakest: {w}.", "가장 강한 축은 {b}, 가장 약한 축은 {w}입니다.", "最も強い軸は {b}、最も弱い軸は {w} です。", "最强维度为 {b}，最弱维度为 {w}。"),
    "note_proof": ("The gap is mostly missing usage evidence. Running these agents in real work closes it; code changes do not.", "부족분 대부분은 실사용 증거가 없다는 점입니다. 코드 수정이 아니라 실제 업무에서 돌려야 채워집니다.", "不足の多くは実使用の証拠がないことです。コード修正ではなく、実業務で動かすことで埋まります。", "差距主要来自缺少实际使用证据。需要在真实工作中运行，改代码无法弥补。"),
    "note_none": ("No live agents were found, so there is nothing to score yet. Check the drafts tab, or rescan with --include-drafts.", "실전 에이전트가 없어 아직 채점할 대상이 없습니다. 보관 초안 탭을 확인하거나 --include-drafts로 다시 스캔하세요.", "実稼働エージェントが見つからず、採点対象がありません。保管ドラフトのタブを確認するか、--include-drafts で再スキャンしてください。", "未发现实战智能体，暂无可评分对象。请查看归档草稿标签页，或使用 --include-drafts 重新扫描。"),
    "h_top": ("Largest design repairs", "효과가 큰 설계 수리", "効果の大きい設計修復", "收益最高的设计修复"),
    "top_none": ("No design repairs are outstanding.", "남은 설계 수리가 없습니다.", "残っている設計修復はありません。", "没有待处理的设计修复。"),
    "top_meta": ("{n|agent|agents}", "{n}개", "{n} 体", "{n} 个"),
    "fleet_pts": ("+{x} fleet", "플릿 +{x}", "全体 +{x}", "舰队 +{x}"),
    # tabs
    "tab_live": ("Live agents", "실전 에이전트", "実稼働エージェント", "实战智能体"),
    "tab_repair": ("Repairs", "수리 처방", "修復処方", "修复处方"),
    "tab_drafts": ("Archived drafts", "보관 초안", "保管ドラフト", "归档草稿"),
    "tab_infra": ("Infrastructure", "인프라", "インフラ", "基础设施"),
    "tab_dist": ("Distribution", "분포", "分布", "分布"),
    "tabs_aria": ("Console views", "콘솔 보기", "コンソール表示", "控制台视图"),
    "of": ("{a} of {b}", "{b}개 중 {a}개", "{b} 件中 {a} 件", "{b} 个中的 {a} 个"),
    # filters
    "search_ph": ("Search agents, tools, warnings", "이름 · 도구 · 경고 검색", "名前・ツール・警告を検索", "搜索名称、工具、告警"),
    "search_aria": ("Search all buckets", "전체 버킷 검색", "全バケットを検索", "搜索全部分类"),
    "all": ("All", "전체", "すべて", "全部"),
    "f_kind": ("Kind", "구분", "種別", "类别"),
    "f_tier": ("Tier", "등급", "ランク", "等级"),
    "f_machine": ("Machine", "장비", "端末", "设备"),
    "f_arch": ("Archetype", "아키타입", "アーキタイプ", "原型"),
    "f_status": ("Status", "상태", "状態", "状态"),
    "f_warn": ("With warnings", "경고 있음", "警告あり", "有告警"),
    "any_machine": ("All machines", "모든 장비", "すべての端末", "全部设备"),
    "any_arch": ("All archetypes", "모든 아키타입", "すべてのアーキタイプ", "全部原型"),
    "any_status": ("All statuses", "모든 상태", "すべての状態", "全部状态"),
    "any_tier": ("All tiers", "모든 등급", "すべてのランク", "全部等级"),
    "reset": ("Clear filters", "필터 지우기", "フィルターを解除", "清除筛选"),
    # live table
    "c_agent": ("Agent", "에이전트", "エージェント", "智能体"),
    "c_score": ("Score", "점수", "スコア", "评分"),
    "c_status": ("Status", "상태", "状態", "状态"),
    "c_warn": ("Warnings", "경고", "警告", "告警"),
    "c_rec": ("Recoverable", "회복 가능", "回復可能", "可恢复"),
    "c_rec_tip": ("Points this agent regains if every failed and partial check passes.", "실패·부분 통과 항목을 모두 해결했을 때 이 에이전트가 되찾는 점수입니다.", "不合格・部分合格の項目をすべて解消したときに戻る点数です。", "所有失败与部分通过的检查项都通过后可恢复的分数。"),
    "sort_by": ("Sort by {c}", "{c} 기준 정렬", "{c} で並べ替え", "按 {c} 排序"),
    "empty_live": ("No live agent matches these filters.", "조건에 맞는 실전 에이전트가 없습니다.", "条件に合う実稼働エージェントはありません。", "没有符合条件的实战智能体。"),
    "empty_live0": ("This scan found no live agents.", "이 스캔에서 실전 에이전트를 찾지 못했습니다.", "このスキャンでは実稼働エージェントが見つかりませんでした。", "本次扫描未发现实战智能体。"),
    "empty_drafts": ("No archived draft matches these filters.", "조건에 맞는 보관 초안이 없습니다.", "条件に合う保管ドラフトはありません。", "没有符合条件的归档草稿。"),
    "empty_drafts0": ("No archived drafts. Every declared agent is in use.", "보관 초안이 없습니다. 선언된 에이전트가 모두 쓰이고 있습니다.", "保管ドラフトはありません。宣言済みのエージェントはすべて使われています。", "没有归档草稿，所有已声明的智能体都在使用中。"),
    "empty_infra": ("No infrastructure component matches these filters.", "조건에 맞는 인프라가 없습니다.", "条件に合うインフラはありません。", "没有符合条件的基础设施组件。"),
    "empty_infra0": ("This scan found no MCP servers or hooks.", "이 스캔에서 MCP 서버나 훅을 찾지 못했습니다.", "このスキャンでは MCP サーバーもフックも見つかりませんでした。", "本次扫描未发现 MCP 服务器或钩子。"),
    "empty_rx": ("No repair matches these filters.", "조건에 맞는 처방이 없습니다.", "条件に合う処方はありません。", "没有符合条件的处方。"),
    "empty_rx0": ("Nothing to repair. Every check passes.", "수리할 항목이 없습니다. 모든 점검을 통과했습니다.", "修復する項目はありません。すべての点検に合格しています。", "无需修复，所有检查项均已通过。"),
    # inspector
    "ins_aria": ("Agent inspector", "에이전트 상세", "エージェント詳細", "智能体详情"),
    "ins_empty": ("Select an agent to see its anatomy, checks and repairs.", "에이전트를 선택하면 해부도, 점검, 처방이 여기에 열립니다.", "エージェントを選ぶと、解剖図・点検・処方がここに開きます。", "选择一个智能体即可查看其解剖图、检查项与处方。"),
    "close": ("Close", "닫기", "閉じる", "关闭"),
    "ins_rank": ("Top {p} within its archetype", "아키타입 내 상위 {p}", "アーキタイプ内の上位 {p}", "原型内前 {p}"),
    "ins_axes": ("Five axes", "5축 점수", "5 軸スコア", "五轴评分"),
    "vs_fleet": ("Dashed line and difference: fleet average", "점선과 차이값: 플릿 평균 대비", "破線と差分: フリート平均との比較", "虚线与差值：对比舰队平均"),
    "ins_anatomy": ("Anatomy", "해부도", "解剖図", "解剖图"),
    "an_trigger": ("Trigger", "트리거", "トリガー", "触发"),
    "an_engine": ("Engine", "엔진", "エンジン", "引擎"),
    "an_tools": ("Tools and MCP", "도구 · MCP", "ツール・MCP", "工具与 MCP"),
    "an_contract": ("Contract", "계약", "契約", "契约"),
    "an_notools": ("Built-in tools only", "기본 도구만 사용", "標準ツールのみ", "仅内置工具"),
    "an_ok": ("All {n|check passes|checks pass}", "점검 {n}건 모두 통과", "点検 {n} 件すべて合格", "{n} 项检查全部通过"),
    "ins_warn": ("Warnings", "처방 경고", "処方警告", "处方告警"),
    "ins_warn0": ("No warnings.", "경고가 없습니다.", "警告はありません。", "没有告警。"),
    "ins_rx": ("Repairs, largest gain first", "수리 처방 (회복량 순)", "修復処方（回復量順）", "修复处方（按收益排序）"),
    "ins_rx0": ("Every check passes. Nothing to repair.", "모든 점검을 통과해 수리할 항목이 없습니다.", "すべての点検に合格しており、修復項目はありません。", "所有检查项均已通过，无需修复。"),
    "ins_proj": ("{a} now, {b} after all repairs (Tier {t})", "현재 {a}점, 모두 수리하면 {b}점 ({t} 등급)", "現在 {a} 点、すべて修復すると {b} 点（ランク {t}）", "当前 {a} 分，全部修复后 {b} 分（等级 {t}）"),
    "ins_checks": ("All checks", "전체 점검 항목", "全点検項目", "全部检查项"),
    "ins_facts": ("Evidence", "근거 수치", "根拠データ", "依据数据"),
    "ev_lines": ("Lines", "코드 줄 수", "行数", "代码行数"),
    "ev_commits": ("Commits", "커밋", "コミット", "提交"),
    "ev_commits30": ("Commits, 30 days", "최근 30일 커밋", "直近 30 日のコミット", "近 30 天提交"),
    "ev_spawns": ("Session spawns", "세션 스폰", "セッション起動", "会话调用"),
    "ev_test": ("Matching test", "대응 테스트", "対応テスト", "对应测试"),
    "yes": ("Yes", "있음", "あり", "有"),
    "no": ("No", "없음", "なし", "无"),
    "st_PASS": ("Pass", "통과", "合格", "通过"),
    "st_WARN": ("Partial", "부분", "部分", "部分"),
    "st_FAIL": ("Fail", "실패", "不合格", "失败"),
    "st_N/A": ("N/A", "해당 없음", "対象外", "不适用"),
    # repairs
    "rx_scope_design": ("Design fixes", "설계 수리", "設計の修復", "设计修复"),
    "rx_scope_proof": ("Usage evidence", "실사용 증거", "実使用の証拠", "使用证据"),
    "rx_by_check": ("By repair", "처방별", "処方別", "按处方"),
    "rx_by_agent": ("By agent", "에이전트별", "エージェント別", "按智能体"),
    "rx_group_aria": ("Group repairs", "처방 묶기", "処方のまとめ方", "处方分组"),
    "rx_scope_aria": ("Repair scope", "처방 범위", "処方の範囲", "处方范围"),
    "rx_lead_design": ("Ordered by fleet impact: check weight, times status, times agent kind weight.", "플릿 영향 순입니다. 점검 가중치 × 상태 × 에이전트 구분 가중치로 계산합니다.", "フリートへの影響順です。点検の重み × 状態 × エージェント種別の重みで計算します。", "按对舰队的影响排序：检查权重 × 状态 × 智能体类别权重。"),
    "rx_lead_proof": ("These points come from real runs and maintained history. No patch earns them.", "실제 실행과 유지보수 이력으로만 얻는 점수입니다. 패치로는 오르지 않습니다.", "実際の実行と保守履歴でのみ得られる点数です。パッチでは上がりません。", "这些分数只能来自真实运行与维护记录，打补丁无法获得。"),
    "rx_counts": ("{f} fail, {w} partial", "실패 {f} · 부분 {w}", "不合格 {f}・部分 {w}", "失败 {f}，部分 {w}"),
    "rx_select": ("Add to plan: {x}", "계획에 추가: {x}", "計画に追加: {x}", "加入计划：{x}"),
    "rx_patch": ("Patch draft", "패치 초안", "パッチ案", "补丁草稿"),
    "copy_patch": ("Copy patch", "패치 복사", "パッチをコピー", "复制补丁"),
    "copy_prompt": ("Copy repair prompt", "수리 프롬프트 복사", "修復プロンプトをコピー", "复制修复提示词"),
    "open_agent": ("Open {x}", "{x} 열기", "{x} を開く", "打开 {x}"),
    "affected": ("Affected agents", "해당 에이전트", "該当エージェント", "受影响的智能体"),
    "plan_h": ("Repair plan", "수리 계획", "修復計画", "修复计划"),
    "plan_now": ("Now", "현재", "現在", "当前"),
    "plan_after": ("After plan", "계획 적용 후", "計画適用後", "计划执行后"),
    "plan_empty": ("Tick repairs to see the projected fleet score.", "처방을 체크하면 예상 플릿 점수가 계산됩니다.", "処方にチェックを入れると、予測フリートスコアを計算します。", "勾选处方即可查看预计舰队评分。"),
    "plan_n": ("{n|repair|repairs} across {a|agent|agents}", "에이전트 {a}개 · 처방 {n}건", "エージェント {a} 体・処方 {n} 件", "{a} 个智能体，{n} 项处方"),
    "plan_next": ("{x} points to Tier {t}", "{t} 등급까지 {x}점", "ランク {t} まで {x} 点", "距等级 {t} 还差 {x} 分"),
    "plan_top": ("Highest tier reached", "최고 등급 도달", "最高ランクに到達", "已达最高等级"),
    "plan_min": ("Pick the fewest repairs to Tier {t}", "{t} 등급까지 최소 처방 고르기", "ランク {t} まで最少の処方を選ぶ", "选出达到等级 {t} 的最少处方"),
    "plan_fail": ("Pick all failed design checks", "설계 실패 항목 전체 선택", "設計の不合格項目をすべて選ぶ", "选中全部失败的设计检查"),
    "plan_unreach": ("Design fixes alone reach {x}, short of Tier {t}. All of them are selected.", "설계 수리만으로는 {x}점이라 {t} 등급에 못 미칩니다. 가능한 처방을 모두 선택했습니다.", "設計の修復だけでは {x} 点で、ランク {t} に届きません。可能な処方をすべて選択しました。", "仅靠设计修复可达 {x} 分，未到等级 {t}。已选中全部可用处方。"),
    "plan_clear": ("Clear plan", "계획 비우기", "計画をクリア", "清空计划"),
    "plan_copy": ("Copy prompts", "프롬프트 복사", "プロンプトをコピー", "复制提示词"),
    "plan_dl": ("Download plan (.md)", "계획 내려받기 (.md)", "計画をダウンロード (.md)", "下载计划 (.md)"),
    "plan_axes": ("Axis change", "축별 변화", "軸ごとの変化", "各轴变化"),
    "plan_chip": ("Plan: {n|repair|repairs}, {a} to {b}", "계획 {n}건, {a} → {b}", "計画 {n} 件、{a} → {b}", "计划 {n} 项，{a} → {b}"),
    "plan_note": ("Projection assumes each selected check passes on the next scan.", "선택한 점검이 다음 스캔에서 모두 통과한다고 가정한 값입니다.", "選択した点検が次回スキャンで合格すると仮定した値です。", "该预测假设所选检查项在下次扫描中全部通过。"),
    # drafts and infra
    "dr_lead": ("Excluded from the score. Confirm nobody needs them, then archive or delete.", "점수에서 제외된 항목입니다. 필요한지 확인한 뒤 보관하거나 삭제하세요.", "スコア対象外です。必要かどうかを確認してから、保管または削除してください。", "不计入评分。确认无人需要后再归档或删除。"),
    "c_name": ("Name", "이름", "名前", "名称"),
    "c_reason": ("Reason", "사유", "理由", "原因"),
    "c_spawns": ("Spawns", "스폰", "起動", "调用"),
    "c_role": ("Role", "역할", "役割", "职责"),
    "c_project": ("Project", "프로젝트", "プロジェクト", "项目"),
    "in_lead": ("Tools the agents rely on. Listed for context and never scored as agents.", "에이전트가 의존하는 도구입니다. 참고용이며 에이전트로 채점하지 않습니다.", "エージェントが依存するツールです。参考情報で、エージェントとしては採点しません。", "智能体所依赖的工具，仅供参考，不作为智能体评分。"),
    "expand": ("Expand all", "모두 펼치기", "すべて開く", "全部展开"),
    "collapse": ("Collapse all", "모두 접기", "すべて閉じる", "全部收起"),
    # distribution
    "d_arch": ("Archetypes", "아키타입", "アーキタイプ", "原型"),
    "d_arch_sub": ("Lowest, average and highest score", "최저 · 평균 · 최고 점수", "最低・平均・最高スコア", "最低、平均与最高分"),
    "d_mach": ("Machines", "장비", "端末", "设备"),
    "d_mach_sub": ("Agent mix and average score per axis", "에이전트 구성과 축별 평균 점수", "エージェント構成と軸ごとの平均", "智能体构成与各轴平均分"),
    "d_hist": ("Score histogram", "점수 히스토그램", "スコア分布", "评分直方图"),
    "d_hist_sub": ("Agents per 5-point band, coloured by kind", "5점 구간별 에이전트 수, 색은 구분", "5 点刻みのエージェント数、色は種別", "每 5 分区间的智能体数量，颜色表示类别"),
    "d_checks": ("Where the fleet fails", "플릿이 실패하는 지점", "フリートが失敗する箇所", "舰队失分之处"),
    "d_checks_sub": ("Result of every check, worst first", "점검 항목별 결과, 나쁜 순서", "点検項目ごとの結果、悪い順", "各检查项结果，由差到好"),
    "d_env": ("Scan context", "스캔 환경", "スキャン環境", "扫描环境"),
    "e_mach": ("Machines scanned", "스캔 장비", "スキャン端末", "扫描设备"),
    "e_repos": ("Projects with live agents", "실전 에이전트 보유 프로젝트", "実稼働エージェントを持つプロジェクト", "含实战智能体的项目"),
    "e_excl": ("Excluded forks and non-agents", "제외된 포크 · 비에이전트", "除外したフォーク・非エージェント", "已排除的分支与非智能体"),
    "e_eco": ("Home ecosystems", "홈 생태계", "ホーム環境", "主目录生态"),
    "e_skills": ("Skills", "스킬", "スキル", "技能"),
    "e_hooks": ("Hooks", "훅", "フック", "钩子"),
    "e_mcp": ("MCP configs", "MCP 설정", "MCP 設定", "MCP 配置"),
    "e_logs": ("Session logs read", "읽은 세션 로그", "読み取ったセッションログ", "已读取会话日志"),
    "e_nohome": ("Home directory was not scanned (--no-home).", "홈 디렉터리는 스캔하지 않았습니다(--no-home).", "ホームディレクトリはスキャンしていません（--no-home）。", "未扫描主目录（--no-home）。"),
    "e_nohome_merged": ("No home ecosystem data in this audit.", "이 감사에는 홈 생태계 데이터가 없습니다.", "この監査にはホーム環境のデータがありません。", "本次审计不含主目录生态数据。"),
    "agents_n": ("{n|agent|agents}", "{n}개", "{n} 体", "{n} 个"),
    "items_n": ("{n|item|items}", "{n}건", "{n} 件", "{n} 项"),
    "avg": ("avg {x}", "평균 {x}", "平均 {x}", "平均 {x}"),
    # opt-in and footer
    "opt_h": ("Share an anonymous score", "익명 점수 공유", "匿名スコアの共有", "分享匿名评分"),
    "opt_d": ("Optional. This is everything that would be shared: numbers and an archetype, no paths, names or code. Nothing is sent from this page.", "선택 사항입니다. 공유되는 내용은 아래가 전부이며 숫자와 아키타입뿐입니다. 경로·이름·코드는 없고, 이 페이지는 아무것도 전송하지 않습니다.", "任意です。共有される内容は以下がすべてで、数値とアーキタイプのみです。パス・名前・コードは含まれず、このページから送信されるものはありません。", "可选。以下即为全部分享内容：仅数字与原型，不含路径、名称或代码。本页面不会发送任何数据。"),
    "opt_b": ("Copy JSON", "JSON 복사", "JSON をコピー", "复制 JSON"),
    "copied": ("Copied", "복사했습니다", "コピーしました", "已复制"),
    "copy_fail": ("Copy was blocked. Select the text and copy it manually.", "복사가 차단되었습니다. 텍스트를 직접 선택해 복사하세요.", "コピーがブロックされました。テキストを選択して手動でコピーしてください。", "复制被阻止，请手动选择文本复制。"),
    "foot": ("Rendered locally. This file makes no network requests.", "로컬에서 렌더링했으며 네트워크 요청을 하지 않습니다.", "ローカルで描画しており、ネットワーク通信は行いません。", "本地渲染，此文件不发起任何网络请求。"),
    # enums
    "ax_contract_determinism": ("I/O contract", "입출력 계약", "入出力契約", "输入输出契约"),
    "ax_control_safety": ("Bounds and safety", "상한 · 권한 · 안전", "上限・権限・安全", "上限与安全"),
    "ax_observability_recovery": ("Observability and recovery", "관측 · 복구", "観測・復旧", "可观测与恢复"),
    "ax_harness_modularity": ("Architecture", "아키텍처 완성도", "アーキテクチャ", "架构完整度"),
    "ax_maturity_usage": ("Real-world usage", "실전 가동 · 사용", "実稼働・使用", "实战运行与使用"),
    "axs_contract_determinism": ("Contract", "계약", "契約", "契约"),
    "axs_control_safety": ("Safety", "안전", "安全", "安全"),
    "axs_observability_recovery": ("Observe", "관측", "観測", "观测"),
    "axs_harness_modularity": ("Structure", "구조", "構造", "架构"),
    "axs_maturity_usage": ("Usage", "실사용", "稼働", "使用"),
    "k_daemon-agent": ("Scheduled daemon", "상시 · 스케줄 데몬", "常駐・定期デーモン", "常驻与定时守护"),
    "k_loop-agent": ("Code loop agent", "코드 루프 에이전트", "コードループ", "代码循环智能体"),
    "k_active-subagent": ("Active subagent", "실전 서브에이전트", "実戦サブエージェント", "实战子智能体"),
    "k_mcp-server": ("MCP server", "MCP 서버", "MCP サーバー", "MCP 服务器"),
    "k_hook-mod": ("Hook or mod", "실행형 훅/모드", "実行フック・モッド", "可执行钩子/模组"),
    "k_declarative-agent": ("Declared subagent", "선언형 서브에이전트", "宣言型サブエージェント", "声明式子智能体"),
    "k_code-agent": ("Code agent", "코드 에이전트", "コードエージェント", "代码智能体"),
    "ks_daemon-agent": ("Daemon", "데몬", "デーモン", "守护"),
    "ks_loop-agent": ("Code loop", "코드 루프", "ループ", "循环"),
    "ks_active-subagent": ("Subagent", "서브에이전트", "サブ", "子智能体"),
    "ks_mcp-server": ("MCP", "MCP", "MCP", "MCP"),
    "ks_hook-mod": ("Hook", "훅", "フック", "钩子"),
    "a_minimalist-loop": ("Minimalist Loop", "미니멀 루프", "ミニマルループ", "极简循环"),
    "a_harness-architect": ("Harness Architect", "하네스 아키텍트", "ハーネスアーキテクト", "Harness 架构师"),
    "a_swarm-commander": ("Swarm Commander", "스웜 커맨더", "スウォームコマンダー", "集群指挥官"),
    "a_pipeline-operator": ("Pipeline Operator", "파이프라인 오퍼레이터", "パイプラインオペレーター", "流水线操作员"),
    "a_bridge-toolsmith": ("Bridge & Toolsmith", "브리지 · 툴스미스", "ブリッジ・ツールスミス", "桥接与工具匠"),
    "a_multi-channel-bot": ("Multi-Channel Bot", "멀티채널 봇", "マルチチャネルボット", "多渠道机器人"),
    "s_Running": ("Running", "가동 중", "稼働中", "运行中"),
    "s_Active": ("Active", "활성", "アクティブ", "活跃"),
    "s_Used": ("Used", "사용됨", "使用実績あり", "已使用"),
    "s_Registered": ("Registered", "등록됨", "登録済み", "已注册"),
    "s_Experimental": ("Experimental", "실험 단계", "実験段階", "实验阶段"),
    "s_Dormant": ("Dormant", "휴면", "休止", "休眠"),
    "s_Disabled": ("Disabled", "비활성", "無効", "已停用"),
}

# Deterministic Korean strings emitted by scorer.py, nda.py and miner.py: ko -> (en, ja, zh).
_FACTS: dict[str, tuple[str, str, str]] = {
    "상시 · 스케줄 데몬": ("Scheduled daemon", "常駐・定期デーモン", "常驻与定时守护"),
    "코드 루프 에이전트": ("Code loop agent", "コードループ", "代码循环智能体"),
    "실전 서브에이전트": ("Active subagent", "実戦サブエージェント", "实战子智能体"),
    "선언형 서브에이전트": ("Declared subagent", "宣言型サブエージェント", "声明式子智能体"),
    "MCP 서버": ("MCP server", "MCP サーバー", "MCP 服务器"),
    "실행형 훅/모드": ("Hook or mod", "実行フック・モッド", "可执行钩子/模组"),
    "멀티턴 에이전트 루프": ("Multi-turn agent loop", "マルチターン・エージェントループ", "多轮智能体循环"),
    # anatomy
    "서브에이전트 / 워크플로우 호출": ("Subagent or workflow call", "サブエージェント / ワークフロー呼び出し", "子智能体 / 工作流调用"),
    "CLI / 코드 함수 호출": ("CLI or function call", "CLI / コード関数呼び出し", "CLI / 代码函数调用"),
    "멀티턴 에이전트 루프 (상한 보유)": ("Multi-turn agent loop (bounded)", "マルチターン・エージェントループ（上限あり）", "多轮智能体循环（有上限）"),
    "코드 에이전트 루프 (상한 미확인)": ("Code agent loop (no bounds found)", "コードエージェントループ（上限未確認）", "代码智能体循环（未确认上限）"),
    "Typed Schema + 단위 테스트": ("Typed schema with unit tests", "型付きスキーマ + 単体テスト", "类型化模式 + 单元测试"),
    "Typed Schema / 상태 파일": ("Typed schema or state file", "型付きスキーマ / 状態ファイル", "类型化模式 / 状态文件"),
    "명시적 스키마 미정의": ("No explicit schema", "明示的スキーマ未定義", "未定义显式模式"),
    "명시적 스키마 미확인": ("No explicit schema found", "明示的スキーマ未確認", "未确认显式模式"),
    "Subagent 정의 (최근 활성)": ("Subagent definition (recently active)", "サブエージェント定義（最近アクティブ）", "子智能体定义（近期活跃）"),
    "선언형 프롬프트 · 모델/도구 지정": ("Declared prompt with pinned model and tools", "宣言型プロンプト・モデル/ツール指定", "声明式提示词，已指定模型与工具"),
    "선언형 프롬프트 (상위 모델 상속)": ("Declared prompt (inherits parent model)", "宣言型プロンプト（親モデルを継承）", "声明式提示词（继承上级模型）"),
    "입출력 형식 + 검증 지침": ("I/O format with verification steps", "入出力形式 + 検証手順", "输入输出格式 + 验证指引"),
    "입출력 형식 명시": ("I/O format specified", "入出力形式を明記", "已说明输入输出格式"),
    "자유 텍스트 출력 (계약 미정의)": ("Free text output (no contract)", "自由テキスト出力（契約未定義）", "自由文本输出（未定义契约）"),
    "LLM SDK + 로컬 도구": ("LLM SDK with local tools", "LLM SDK + ローカルツール", "LLM SDK + 本地工具"),
    "도구·권한 명시됨": ("Tools and permissions declared", "ツール・権限を明記", "已声明工具与权限"),
    "상위 세션 도구 상속": ("Inherits parent session tools", "親セッションのツールを継承", "继承上级会话工具"),
    "CLI / Python 에이전트": ("CLI or Python agent", "CLI / Python エージェント", "CLI / Python 智能体"),
    "CLI 에이전트 분석 루프 (read-only 기본)": ("CLI agent analysis loop (read-only by default)", "CLI エージェント分析ループ（既定は read-only）", "CLI 智能体分析循环（默认 read-only）"),
    "멀티라운드 자체평가 루프 (ROUNDS=4, held-out 검증)": ("Multi-round self-evaluation loop (ROUNDS=4, held-out check)", "マルチラウンド自己評価ループ（ROUNDS=4、held-out 検証）", "多轮自评循环（ROUNDS=4，held-out 验证）"),
    "원자적 state.json 체크포인트 + held-out 검증": ("Atomic state.json checkpoint with held-out check", "アトミックな state.json チェックポイント + held-out 検証", "原子化 state.json 检查点 + held-out 验证"),
    "기본 read-only 안전 계약 + --dry-run + 공통 lock": ("Read-only by default, with --dry-run and a shared lock", "既定 read-only の安全契約 + --dry-run + 共通ロック", "默认 read-only 安全契约 + --dry-run + 公共锁"),
    "구조화 스키마/타입 계약": ("Structured schema or type contract", "構造化スキーマ/型契約", "结构化模式/类型契约"),
    # NDA anatomy enums are English at the source, so they need rows too (en keeps the source text).
    "Scheduled Daemon": ("Scheduled daemon", "定期デーモン", "定时守护进程"),
    "KeepAlive Daemon": ("KeepAlive daemon", "KeepAlive 常駐デーモン", "KeepAlive 常驻守护进程"),
    "Subagent Spawn": ("Subagent spawn", "サブエージェント起動", "子智能体调用"),
    "CLI / Code Invocation": ("CLI or code invocation", "CLI / コード呼び出し", "CLI / 代码调用"),
    "Typed Schema / State Contract": ("Typed schema or state contract", "型付きスキーマ / 状態契約", "类型化模式 / 状态契约"),
    "Read-Only / Dry-Run Contract": ("Read-only or dry-run contract", "Read-only / Dry-run 契約", "Read-only / Dry-run 契约"),
    "Bounded Gateway Contract": ("Bounded gateway contract", "上限付きゲートウェイ契約", "有上限的网关契约"),
    "Contract Unverified": ("Contract unverified", "契約未確認", "契约未确认"),
    "LLM Runtime (Codex/OpenAI)": ("LLM runtime (Codex/OpenAI)", "LLM ランタイム (Codex/OpenAI)", "LLM 运行时 (Codex/OpenAI)"),
    "LLM Runtime (Claude)": ("LLM runtime (Claude)", "LLM ランタイム (Claude)", "LLM 运行时 (Claude)"),
    "LLM Runtime (Gemini)": ("LLM runtime (Gemini)", "LLM ランタイム (Gemini)", "LLM 运行时 (Gemini)"),
    "Tool-Adapter": ("Tool adapter", "ツールアダプター", "工具适配器"),
    "Messaging/Webhook": ("Messaging or webhook", "メッセージング/Webhook", "消息/Webhook"),
    # check labels
    "입출력 · 상태 계약": ("I/O and state contract", "入出力・状態契約", "输入输出与状态契约"),
    "사전 검증 / 드라이런 게이트": ("Preflight or dry-run gate", "事前検証 / ドライランゲート", "预检 / 干跑门禁"),
    "루프 · 비용 · 발행량 상한": ("Loop, cost and volume caps", "ループ・費用・発行量の上限", "循环、成本与发布量上限"),
    "권한 · 샌드박스 · 세션 격리": ("Permission, sandbox and session isolation", "権限・サンドボックス・セッション隔離", "权限、沙箱与会话隔离"),
    "시크릿 분리 (plist 하드코딩 부재)": ("Secrets kept out of the plist", "シークレット分離（plist への直書きなし）", "密钥分离（plist 无硬编码）"),
    "전용 로그 및 무에러 상태": ("Dedicated log, no recent errors", "専用ログと直近エラーなし", "专用日志且近期无报错"),
    "장애 복구 · 예외 처리": ("Failure recovery and exceptions", "障害復旧・例外処理", "故障恢复与异常处理"),
    "트리거 · 엔진 · 도구 분리 완성도": ("Trigger, engine and tool separation", "トリガー・エンジン・ツールの分離", "触发、引擎与工具分离"),
    "데몬 설정 · 런타임 구조화": ("Daemon config and runtime structure", "デーモン設定・ランタイムの構造化", "守护配置与运行时结构化"),
    "launchd 실시간 활성 상태": ("Live launchd state", "launchd の稼働状態", "launchd 实时状态"),
    "최근 실행 · 로그 신선도": ("Recent runs and log freshness", "直近の実行・ログの鮮度", "近期运行与日志新鲜度"),
    "입출력 형식 · 스키마 지침": ("I/O format and schema instructions", "入出力形式・スキーマの指示", "输入输出格式与模式指引"),
    "검증 · 근거 기준 명시": ("Verification and evidence rules", "検証・根拠基準の明記", "验证与依据标准"),
    "금지 · 제약 · 상한 규칙": ("Prohibitions, constraints and limits", "禁止・制約・上限ルール", "禁止、约束与上限规则"),
    "모델 · 도구 권한 고정": ("Pinned model and tool permissions", "モデル・ツール権限の固定", "固定模型与工具权限"),
    "역할 · 목표 명확성": ("Clear role and goal", "役割・目標の明確さ", "角色与目标清晰度"),
    "상위 프로젝트 문서화": ("Parent project documentation", "親プロジェクトの文書化", "所属项目文档"),
    "지침 완성도": ("Instruction depth", "指示の完成度", "指引完整度"),
    "연결된 평가/테스트": ("Linked evaluation or test", "紐づく評価/テスト", "关联评估/测试"),
    "세션 실제 스폰 횟수": ("Observed session spawns", "実セッションの起動回数", "真实会话调用次数"),
    "지속적 유지보수 이력": ("Sustained maintenance history", "継続的な保守履歴", "持续维护历史"),
    "입출력 스키마/타입 계약": ("I/O schema or type contract", "入出力スキーマ/型契約", "输入输出模式/类型契约"),
    "대응 자동 테스트 게이트": ("Matching automated test", "対応する自動テスト", "对应自动化测试门禁"),
    "실행 상한 (timeout/max_steps)": ("Execution bounds (timeout/max_steps)", "実行上限 (timeout/max_steps)", "执行上限 (timeout/max_steps)"),
    "안전 가드레일 (dry-run/락/검증)": ("Safety guardrails (dry-run, lock, validation)", "安全ガードレール（dry-run/ロック/検証）", "安全护栏（dry-run/锁/验证）"),
    "시크릿 위생": ("Secret hygiene", "シークレットの衛生", "密钥卫生"),
    "구조화 로깅/트레이스": ("Structured logging or tracing", "構造化ログ/トレース", "结构化日志/追踪"),
    "에러 핸들링 및 복구": ("Error handling and recovery", "エラー処理と復旧", "错误处理与恢复"),
    "구현 완성도": ("Implementation depth", "実装の完成度", "实现完整度"),
    "파일 수정 · 진화 이력": ("Change history of the file", "ファイルの変更履歴", "文件修改与演进历史"),
    "실사용 활동성": ("Recent real-world activity", "実使用の活動性", "实际使用活跃度"),
    # check details
    "구조화 스키마/상태 파일 확인됨": ("Structured schema or state file found", "構造化スキーマ/状態ファイルを確認", "已确认结构化模式/状态文件"),
    "명시적 입출력 스키마 보강 권장": ("Add an explicit I/O schema", "明示的な入出力スキーマの追加を推奨", "建议补充显式输入输出模式"),
    "--dry-run / lock / STOP 안전장치 보유": ("Has --dry-run, lock or STOP guard", "--dry-run / lock / STOP の安全装置あり", "具备 --dry-run / lock / STOP 保护"),
    "드라이런 또는 실행 락 미확인": ("No dry-run or run lock found", "ドライランまたは実行ロック未確認", "未确认干跑或执行锁"),
    "하드 스톱 꺼짐 (보강 필요)": ("Hard stop is off", "ハードストップが無効（要補強）", "硬停止已关闭（需加固）"),
    "예산/횟수 상한 명시됨": ("Budget or count cap set", "予算/回数の上限を明記", "已明确预算/次数上限"),
    "상한 미확인": ("No cap found", "上限未確認", "未确认上限"),
    "--sandbox danger-full-access 사용 중": ("Runs with --sandbox danger-full-access", "--sandbox danger-full-access を使用中", "正在使用 --sandbox danger-full-access"),
    "세션 격리 / 안전 계약 확인": ("Session isolation confirmed", "セッション隔離 / 安全契約を確認", "已确认会话隔离 / 安全契约"),
    "권한 격리 수준 명시 권장": ("State the isolation level explicitly", "権限隔離レベルの明記を推奨", "建议明确权限隔离级别"),
    "plist/스크립트에 시크릿 노출 의심": ("Possible secret in plist or script", "plist/スクリプトにシークレット露出の疑い", "plist/脚本疑似泄露密钥"),
    "하드코딩 시크릿 없음": ("No hardcoded secret", "ハードコードされたシークレットなし", "无硬编码密钥"),
    "로그 경로 미지정": ("No log path set", "ログパス未指定", "未指定日志路径"),
    "로그 경로 설정 및 최근 무에러": ("Log path set, no recent errors", "ログパス設定済み・直近エラーなし", "已设置日志路径且近期无报错"),
    "KeepAlive / 예외 복구 경로 확인": ("KeepAlive or recovery path found", "KeepAlive / 例外復旧経路を確認", "已确认 KeepAlive / 异常恢复路径"),
    "명시적 재시도/복구 보강 권장": ("Add explicit retry or recovery", "明示的なリトライ/復旧の追加を推奨", "建议补充显式重试/恢复"),
    "연결 도구/채널/엔진 명확히 구성됨": ("Tools, channels and engine are clearly wired", "ツール/チャネル/エンジンを明確に構成", "工具/渠道/引擎配置清晰"),
    "현재 실행/로드됨 (Running)": ("Loaded and running", "現在実行/ロード中 (Running)", "当前已加载运行 (Running)"),
    "등록됨 (현재 대기/미로드)": ("Registered, not loaded", "登録済み（現在は待機/未ロード）", "已注册（当前待机/未加载）"),
    "입출력 형식 없음": ("No I/O format", "入出力形式なし", "缺少输入输出格式"),
    "검증 절차 포함": ("Verification steps included", "検証手順あり", "包含验证步骤"),
    "검증 절차 보강 권장": ("Add verification steps", "検証手順の補強を推奨", "建议补充验证步骤"),
    "제약 규칙 명시": ("Constraints stated", "制約ルールを明記", "已明确约束规则"),
    "제약 규칙 없음": ("No constraints stated", "制約ルールなし", "缺少约束规则"),
    "모델/도구 명시됨": ("Model and tools pinned", "モデル/ツールを明記", "已明确模型/工具"),
    "상위 세션 권한 상속": ("Inherits parent session permissions", "親セッションの権限を継承", "继承上级会话权限"),
    "역할 정의됨": ("Role defined", "役割を定義済み", "已定义角色"),
    "역할 불명확": ("Role unclear", "役割が不明確", "角色不明确"),
    "README 존재": ("README present", "README あり", "已有 README"),
    "README 없음": ("No README", "README なし", "缺少 README"),
    "대응 테스트 존재": ("Matching test present", "対応テストあり", "已有对应测试"),
    "전용 테스트 없음": ("No dedicated test", "専用テストなし", "缺少专用测试"),
    "스키마/타입 정의됨": ("Schema or types defined", "スキーマ/型を定義済み", "已定义模式/类型"),
    "명시적 스키마 없음": ("No explicit schema", "明示的スキーマなし", "缺少显式模式"),
    "대응 테스트 확인됨": ("Matching test found", "対応テストを確認", "已确认对应测试"),
    "대응 테스트 없음": ("No matching test", "対応テストなし", "缺少对应测试"),
    "실행 상한 설정됨": ("Execution bounds set", "実行上限を設定済み", "已设置执行上限"),
    "실행 상한 없음": ("No execution bounds", "実行上限なし", "缺少执行上限"),
    "가드레일 코드 포함": ("Guardrail code present", "ガードレールのコードあり", "包含护栏代码"),
    "가드레일 보강 권장": ("Add guardrails", "ガードレールの補強を推奨", "建议补充护栏"),
    "하드코딩 시크릿 의심": ("Possible hardcoded secret", "ハードコードされたシークレットの疑い", "疑似硬编码密钥"),
    "환경변수 분리 양호": ("Environment variables separated", "環境変数の分離は良好", "环境变量分离良好"),
    "하드코딩 없음(.env.example 권장)": ("No hardcoded secret (add .env.example)", "ハードコードなし（.env.example を推奨）", "无硬编码（建议添加 .env.example）"),
    "로깅/트레이스 포함": ("Logging or tracing present", "ログ/トレースあり", "包含日志/追踪"),
    "로깅/트레이스 없음": ("No logging or tracing", "ログ/トレースなし", "缺少日志/追踪"),
    "예외/복구 경로 포함": ("Exception or recovery path present", "例外/復旧経路あり", "包含异常/恢复路径"),
    "예외 처리 없음": ("No exception handling", "例外処理なし", "缺少异常处理"),
    "세부 정보 없음": ("no detail", "詳細なし", "无详细信息"),
    # warnings
    "실행 횟수·비용 상한(--budget / --max-posts / timeout) 미확인": ("No run-count or cost cap found (--budget / --max-posts / timeout)", "実行回数・費用の上限（--budget / --max-posts / timeout）未確認", "未确认执行次数与成本上限（--budget / --max-posts / timeout）"),
    "과도한 샌드박스 권한 (--sandbox danger-full-access) — 최소 권한 격리 권장": ("Sandbox is too broad (--sandbox danger-full-access). Use least privilege.", "サンドボックス権限が過大 (--sandbox danger-full-access)。最小権限での隔離を推奨", "沙箱权限过大 (--sandbox danger-full-access)，建议最小权限隔离"),
    "표준 출력/에러 로그 파일 경로 미설정": ("No stdout or stderr log path set", "標準出力/エラーのログパス未設定", "未设置标准输出/错误日志路径"),
    "입출력 형식/스키마 지침 미정의 — 호출자 결합 시 출력 드리프트 위험": ("No I/O format or schema instructions. Output can drift between callers.", "入出力形式/スキーマの指示が未定義。呼び出し側との結合で出力ドリフトの恐れ", "未定义输入输出格式/模式指引，与调用方集成时输出可能漂移"),
    "금지 규칙 · 실행 제약 조건 미명시": ("No prohibitions or execution constraints stated", "禁止ルール・実行制約が未記載", "未说明禁止规则与执行约束"),
    "입출력 타입/스키마 계약 미정의 — 상위 레이어 결합 시 드리프트 위험": ("No I/O type or schema contract. Integration can drift.", "入出力の型/スキーマ契約が未定義。上位レイヤーとの結合でドリフトの恐れ", "未定义输入输出类型/模式契约，与上层集成时存在漂移风险"),
    "루프 실행 상한(max_steps / timeout / budget) 미확인": ("No loop bound found (max_steps / timeout / budget)", "ループの実行上限（max_steps / timeout / budget）未確認", "未确认循环执行上限（max_steps / timeout / budget）"),
    "대응 자동 테스트 파일 부재": ("No matching automated test file", "対応する自動テストファイルがない", "缺少对应的自动化测试文件"),
    # drafts
    "비활성(.disabled) 방치 데몬 — 정리 검토": ("Disabled daemon left in place (.disabled). Review for removal.", "無効化 (.disabled) されたまま放置のデーモン。整理を検討", "已停用 (.disabled) 的闲置守护进程，建议清理"),
    "120일 이상 미수정 방치 코드 에이전트": ("Code agent untouched for over 120 days", "120 日以上更新のないコードエージェント", "超过 120 天未修改的代码智能体"),
}

# Parameterised Korean strings: (regex, en, ja, zh). $1 is the captured value.
_FACT_PATTERNS: list[tuple[str, str, str, str]] = [
    (r"^(\d+)줄$", "$1 lines", "$1 行", "$1 行"),
    (r"^타겟 코드/설정 (\d+)줄$", "Target code or config: $1 lines", "対象コード/設定 $1 行", "目标代码/配置 $1 行"),
    (r"^실제 세션 스폰 (\d+)회$", "Observed session spawns: $1", "実セッション起動 $1 回", "真实会话调用 $1 次"),
    (r"^일회용/미사용 초안 \(세션 스폰 (\d+)회\)$", "One-off or unused draft (session spawns: $1)", "使い捨て/未使用のドラフト（起動 $1 回）", "一次性/未使用草稿（会话调用 $1 次）"),
    (r"^파일 커밋 (\d+)회 \(최근 30일 (\d+)회\)$", "File commits: $1 (last 30 days: $2)", "ファイルのコミット $1 回（直近 30 日 $2 回）", "文件提交 $1 次（近 30 天 $2 次）"),
    (r"^일일 상한 (\d+)건$", "Daily cap: $1", "1 日の上限 $1 件", "每日上限 $1 条"),
    (r"^최근 로그 에러 (\d+)건$", "Errors in recent log: $1", "直近ログのエラー $1 件", "近期日志错误 $1 条"),
    (r"^최근 로그 끝부분에서 에러 흔적 (\d+)건 감지$", "Error traces at the end of the log: $1", "ログ末尾でエラーの痕跡 $1 件を検出", "在日志末尾检测到 $1 处错误痕迹"),
    (r"^도구 루프 강제 중단 꺼짐 \(hard_stop_enabled=false, max_turns=(.+)\)$", "Tool loop hard stop is off (hard_stop_enabled=false, max_turns=$1)", "ツールループの強制停止が無効 (hard_stop_enabled=false, max_turns=$1)", "工具循环硬停止已关闭 (hard_stop_enabled=false, max_turns=$1)"),
    (r"^Subagent 스폰 \((\d+)회 호출\)$", "Subagent spawn (calls: $1)", "サブエージェント起動（$1 回呼び出し）", "子智能体调用（$1 次）"),
    (r"^KeepAlive 상시 구동(.*)$", "Always on (KeepAlive)$1", "KeepAlive 常時稼働$1", "KeepAlive 常驻运行$1"),
    (r"^(\d+)초 주기 폴링(.*)$", "Polls every $1 s$2", "$1 秒ごとにポーリング$2", "每 $1 秒轮询$2"),
    (r"^(\d+)분 주기 실행(.*)$", "Runs every $1 min$2", "$1 分ごとに実行$2", "每 $1 分钟运行$2"),
    (r"^스케줄 실행 (\(.+)$", "Scheduled $1", "スケジュール実行 $1", "定时运行 $1"),
    (r"^주기 스케줄 실행(.*)$", "Runs on a schedule$1", "定期スケジュール実行$1", "按计划周期运行$1"),
    (r"^온디맨드 데몬(.*)$", "On-demand daemon$1", "オンデマンドデーモン$1", "按需守护进程$1"),
    (r"^플랫폼: (.+)$", "Platforms: $1", "プラットフォーム: $1", "平台：$1"),
    (r"^MCP 서버 데몬 \(비활성\)$", "MCP server daemon (disabled)", "MCP サーバーデーモン（無効）", "MCP 服务器守护进程（已停用）"),
    (r"^MCP 서버 데몬 \(등록됨\)$", "MCP server daemon (registered)", "MCP サーバーデーモン（登録済み）", "MCP 服务器守护进程（已注册）"),
]

# prescriber.CHECK_ACTIONS: check_id -> ((en title, en instruction), (ja ...), (zh ...)).
_ACTIONS_TR: dict[str, tuple[tuple[str, str], tuple[str, str], tuple[str, str]]] = {
    "io_contract": (("Add an I/O format and state contract", "List the fields and one example for input, output and state files."), ("入出力形式と状態契約を追加", "入力・出力・状態ファイルのフィールドと例を明記してください。"), ("补充输入输出格式与状态契约", "明确输入、输出与状态文件的字段及示例。")),
    "verification": (("Add a verification gate before running", "Run a dry-run or lock check before any change, and stop if it fails."), ("実行前の検証ゲートを追加", "変更作業の前に dry-run またはロック確認を行い、失敗したら中断してください。"), ("增加执行前验证门禁", "在变更前执行 dry-run 或锁检查，失败即中止。")),
    "schema_contract": (("Define an I/O schema", "Fix input and output types in a schema and reject invalid values."), ("入出力スキーマを定義", "入力と出力の型をスキーマで固定し、無効な値を拒否してください。"), ("定义输入输出模式", "用模式固定输入与输出类型，并拒绝无效值。")),
    "unit_test": (("Add regression tests", "Add automated tests for normal, boundary and failure cases."), ("回帰テストを追加", "正常・境界・失敗の各ケースを検証する自動テストを追加してください。"), ("补充回归测试", "增加覆盖正常、边界与失败场景的自动化测试。")),
    "bounds_budget": (("Set cost and count caps", "Set a budget, a maximum iteration count and a time limit, and exit safely at the cap."), ("費用と回数の上限を設定", "予算・最大反復回数・時間制限を設定し、上限到達時は安全に終了してください。"), ("设置成本与次数上限", "设置预算、最大迭代次数与时间限制，达到上限时安全退出。")),
    "execution_bounds": (("Set time and iteration bounds", "Declare timeout and max_steps, and clean up before exiting when either is exceeded."), ("実行時間と反復の上限を設定", "timeout と max_steps を明示し、超過時は後始末をして終了してください。"), ("设置执行时间与迭代上限", "明确 timeout 与 max_steps，超出时清理后退出。")),
    "sandbox_isolation": (("Apply a least-privilege sandbox", "Allow only the paths and tools it needs, and give each session its own workspace."), ("最小権限サンドボックスを適用", "必要なパスとツールだけを許可し、セッションごとに作業領域を分けてください。"), ("采用最小权限沙箱", "仅允许必要的路径与工具，并为每个会话隔离工作区。")),
    "secret_hygiene": (("Move secrets to environment variables", "Remove secrets from code and config, and read them from the environment or a secret store."), ("シークレットを環境変数へ分離", "秘密値をコードと設定ファイルから除き、環境変数またはシークレットストアから読み込んでください。"), ("将密钥移至环境变量", "从代码与配置中移除密钥，改由环境变量或密钥库读取。")),
    "safety_guardrails": (("Add a guard before changes", "Validate input before running, and provide a dry-run and an explicit stop condition."), ("変更前の安全ガードを追加", "実行前に入力を検証し、dry-run と明示的な中断条件を用意してください。"), ("增加变更前安全护栏", "执行前校验输入，并提供 dry-run 与明确的中止条件。")),
    "bounds_rules": (("State prohibitions and boundaries", "Write the allowed scope, forbidden actions and stop conditions into the prompt."), ("禁止ルールと作業範囲を明記", "許可範囲・禁止作業・終了条件をプロンプトに具体的に書いてください。"), ("明确禁止规则与作业边界", "在提示词中具体写明允许范围、禁止操作与终止条件。")),
    "model_tools": (("Pin model and tool permissions", "Declare only the model and tools the task needs, and check what is inherited."), ("モデルとツール権限を固定", "作業に必要なモデルと許可ツールだけを明示し、権限の継承を確認してください。"), ("固定模型与工具权限", "仅声明任务所需的模型与工具，并检查权限继承。")),
    "log_health": (("Set a dedicated log path", "Write stdout and stderr to rotating log files and review recent errors."), ("専用ログパスを設定", "標準出力とエラーをローテーション可能なログに記録し、直近のエラーを確認してください。"), ("设置专用日志路径", "将标准输出与错误写入可轮转日志，并检查近期错误。")),
    "observability": (("Add structured logs and trace data", "Record the task ID, step, result and duration in a structured form."), ("構造化ログとトレース情報を追加", "作業 ID・段階・結果・所要時間を構造化して記録してください。"), ("增加结构化日志与追踪信息", "以结构化形式记录任务 ID、步骤、结果与耗时。")),
    "error_recovery": (("Define retry and recovery paths", "Retry transient errors a limited number of times; log permanent errors and exit safely."), ("リトライと復旧経路を定義", "一時的なエラーだけを回数制限付きで再試行し、恒久的なエラーは記録して安全に終了してください。"), ("定义重试与恢复路径", "仅对临时错误进行有限次重试，永久错误记录后安全退出。")),
    "error_handling": (("Add exception handling and recovery", "Handle expected failures separately, and log the cause when recovery is impossible."), ("例外処理と復旧経路を追加", "想定される失敗を区別して処理し、復旧できない場合は原因を記録してください。"), ("增加异常处理与恢复路径", "区分处理可预期的失败，无法恢复时记录原因。")),
    "role_clarity": (("Clarify role and completion criteria", "Open with the role, goal, deliverable and how completion is judged."), ("役割と完了条件を明確化", "担当役割・目標・成果物・完了の判定基準を冒頭に書いてください。"), ("明确角色与完成条件", "在开头写明职责、目标、产出物与完成判定标准。")),
    "repo_docs": (("Add project usage documentation", "Document purpose, how to run, configuration and verification commands in the README."), ("プロジェクトの利用文書を追加", "README に目的・実行方法・設定・検証コマンドを記録してください。"), ("补充项目使用文档", "在 README 中记录目的、运行方式、配置与验证命令。")),
    "anatomy_clarity": (("Document call, engine and tool paths", "Describe the trigger, the engine, the external tools and each boundary briefly."), ("呼び出し・エンジン・ツール経路を文書化", "トリガー・実行エンジン・外部ツールと各境界を短く区別して書いてください。"), ("记录调用、引擎与工具路径", "简要区分说明触发、执行引擎、外部工具及其边界。")),
    "config_structure": (("Structure the daemon configuration", "Split run path, environment, logs, restart and caps into explicit settings."), ("デーモン設定を構造化", "実行パス・環境・ログ・再起動・上限を明示的な設定項目に分けてください。"), ("结构化守护进程配置", "将运行路径、环境、日志、重启与上限拆分为明确的配置项。")),
    "spec_depth": (("Add verifiable detail to the instructions", "Spell out steps, exceptions, output format and evidence criteria."), ("検証可能な詳細を指示に追加", "手順・例外・出力形式・根拠基準を段階ごとに具体化してください。"), ("为指引补充可验证细节", "分步细化流程、例外、输出格式与依据标准。")),
    "implementation_depth": (("Complete the core execution path", "Implement input validation, core processing, error paths and shutdown as finished code."), ("中核の実行経路を実装", "入力検証・中核処理・エラー経路・終了動作を完結したコードで実装してください。"), ("补全核心执行路径", "以完整代码实现输入校验、核心处理、错误路径与退出行为。")),
    "live_running": (("Check the daemon load state", "Validate the config, register it with the service manager, then check state and exit code."), ("デーモンのロード状態を確認", "設定を検証してサービスマネージャーに登録し、実行状態と終了コードを確認してください。"), ("检查守护进程加载状态", "校验配置后注册到服务管理器，并确认运行状态与退出码。")),
    "log_freshness": (("Keep a recent run record", "Run it on a schedule and leave the last run time and result in a log or state file."), ("直近の実行記録を維持", "定期実行を構成し、最終実行時刻と結果をログまたは状態ファイルに残してください。"), ("保持近期运行记录", "配置定期运行，并在日志或状态文件中留下最近运行时间与结果。")),
    "spawn_proof": (("Add a real invocation example", "Call the agent with a representative task and record input, result and any failure."), ("実際の呼び出し検証例を追加", "代表的な作業でエージェントを呼び出し、入力・結果・失敗の有無を記録してください。"), ("补充真实调用验证案例", "用代表性任务调用智能体，并记录输入、结果与是否失败。")),
    "file_commits": (("Keep change and maintenance history", "Commit small changes and record the purpose and verification result of each."), ("変更履歴と保守記録を追加", "小さな単位で変更を記録し、それぞれの目的と検証結果を残してください。"), ("补充变更与维护记录", "以小粒度提交变更，并记录每次的目的与验证结果。")),
    "activity": (("Run the agent in real use", "Pick a real scenario, run it repeatedly and record results and errors."), ("実際の利用経路でエージェントを実行", "実際の利用シナリオを決めて繰り返し実行し、結果とエラーを記録してください。"), ("在真实使用路径中运行智能体", "选定真实使用场景反复运行，并记录结果与错误。")),
}

# Korean lines inside prescriber patch snippets. Headings keep the English keywords that miner.py scans for
# (role, output, must not, max, verify, test), so a pasted ja/zh patch still earns the point.
_SNIPPET_TR: dict[str, tuple[str, str, str]] = {
    "### 입력": ("### Input", "### 入力 (input)", "### 输入 (input)"),
    "- 요청: 호출자가 제공한 작업 설명": ("- Request: the task description given by the caller", "- 依頼: 呼び出し側が渡した作業説明", "- 请求：调用方提供的任务说明"),
    "- 대상: 지정된 저장소와 파일 경로만": ("- Target: only the named repository and file paths", "- 対象: 指定されたリポジトリとファイルパスのみ", "- 对象：仅限指定的仓库与文件路径"),
    "### 출력 형식": ("### Output format", "### 出力形式 (output format)", "### 输出格式 (output format)"),
    "1. 변경 요약": ("1. Summary of changes", "1. 変更の要約", "1. 变更摘要"),
    "2. 수정 파일 경로": ("2. Paths of modified files", "2. 変更ファイルのパス", "2. 修改文件路径"),
    "3. 검증 명령과 결과": ("3. Verification commands and results", "3. 検証コマンドと結果 (verify)", "3. 验证命令与结果 (verify)"),
    "4. 남은 위험 또는 막힌 항목": ("4. Remaining risks or blockers", "4. 残るリスクまたはブロック項目", "4. 剩余风险或阻塞项"),
    "# 대상 스크립트에 상태 파일(state.json) 또는 TypedDict 입출력 스키마 계약 명시": ("# Declare a state file (state.json) or a TypedDict I/O schema in the target script", "# 対象スクリプトに状態ファイル (state.json) または TypedDict の入出力スキーマ契約を明記", "# 在目标脚本中声明状态文件 (state.json) 或 TypedDict 输入输出模式契约"),
    "## 검증 및 근거 기준": ("## Verification and evidence", "## 検証と根拠の基準 (verify / test)", "## 验证与依据标准 (verify / test)"),
    "- 완료 보고 전 지정된 테스트·린트 명령을 직접 실행한다.": ("- Run the named test and lint commands before reporting completion.", "- 完了報告の前に、指定されたテスト・リントコマンドを自分で実行する。", "- 汇报完成前，亲自运行指定的测试与 lint 命令。"),
    "- 모든 판정과 수정 보고에는 `file:line` 근거와 실제 종료 코드를 남긴다.": ("- Back every finding and change with a `file:line` reference and the real exit code.", "- すべての判定と修正報告に `file:line` の根拠と実際の終了コードを残す。", "- 所有判定与修改报告都附上 `file:line` 依据与真实退出码。"),
    "# 데몬이 호출하는 대상 스크립트에 --dry-run 및 파일 락(flock) 사전 검증 경로 구현 (plist 상시 --dry-run 고정 금지)": ("# Add a --dry-run and file lock (flock) preflight to the script the daemon calls (never hardwire --dry-run in the plist)", "# デーモンが呼ぶ対象スクリプトに --dry-run とファイルロック (flock) の事前検証経路を実装（plist への --dry-run 常時固定は禁止）", "# 在守护进程调用的目标脚本中实现 --dry-run 与文件锁 (flock) 预检路径（禁止在 plist 中固定 --dry-run）"),
    "## 자동 검증 사례": ("## Automated test cases", "## 自動検証ケース (test)", "## 自动化验证用例 (test)"),
    "| 사례 | 입력 | 기대 결과 |": ("| Case | Input | Expected result |", "| ケース | 入力 | 期待結果 |", "| 用例 | 输入 | 预期结果 |"),
    "| 정상 입력 | 필수 필드가 유효한 요청 | 성공 상태와 계약된 출력 필드 |": ("| Valid input | Request with valid required fields | Success status and the contracted output fields |", "| 正常入力 | 必須フィールドが有効な依頼 | 成功状態と契約どおりの出力フィールド |", "| 正常输入 | 必填字段有效的请求 | 成功状态与契约约定的输出字段 |"),
    "| 누락 입력 | 필수 필드가 없는 요청 | 명시적 검증 오류, 외부 변경 없음 |": ("| Missing input | Request without required fields | Explicit validation error, no external change |", "| 欠落入力 | 必須フィールドのない依頼 | 明示的な検証エラー、外部への変更なし |", "| 缺失输入 | 缺少必填字段的请求 | 明确的校验错误，无外部变更 |"),
    "| 경계 입력 | 최대 허용 크기 또는 횟수 | 상한 내 완료 또는 안전한 거부 |": ("| Boundary input | Largest allowed size or count | Completes within the cap or refuses safely |", "| 境界入力 | 許容される最大サイズまたは回数 | 上限内で完了、または安全に拒否 |", "| 边界输入 | 允许的最大大小或次数 | 在上限内完成或安全拒绝 |"),
    "호출 전후의 부작용을 확인하고, 각 행을 자동화된 회귀 테스트로 구현한다.": ("Check side effects before and after the call, and implement each row as an automated regression test.", "呼び出し前後の副作用を確認し、各行を自動回帰テストとして実装する。", "检查调用前后的副作用，并将每一行实现为自动化回归测试。"),
    "<!-- 기존 ProgramArguments 배열 끝에 스캐너가 인식하는 예산/횟수 상한 플래그만 추가 (대상 스크립트 지원 여부 확인) -->": ("<!-- Append only a budget or count cap flag the scanner recognises to ProgramArguments (confirm the script supports it) -->", "<!-- 既存の ProgramArguments 配列の末尾に、スキャナーが認識する予算/回数の上限フラグだけを追加（対象スクリプトの対応を確認） -->", "<!-- 仅在现有 ProgramArguments 数组末尾追加扫描器可识别的预算/次数上限参数（确认目标脚本支持） -->"),
    "<!-- 또는 <string>--max-posts</string><string>5</string> / Hermes 설정이면 tool_loop_guardrails.hard_stop_enabled: true -->": ("<!-- Or <string>--max-posts</string><string>5</string>. For Hermes, set tool_loop_guardrails.hard_stop_enabled: true -->", "<!-- または <string>--max-posts</string><string>5</string> / Hermes 設定なら tool_loop_guardrails.hard_stop_enabled: true -->", "<!-- 或 <string>--max-posts</string><string>5</string>；若为 Hermes 配置，则设 tool_loop_guardrails.hard_stop_enabled: true -->"),
    "<!-- 기존 ProgramArguments에서 위험 플래그를 최소 권한 값으로 교체 -->": ("<!-- Replace the risky flag in ProgramArguments with a least-privilege value -->", "<!-- 既存の ProgramArguments にある危険なフラグを最小権限の値に置き換え -->", "<!-- 将现有 ProgramArguments 中的危险参数替换为最小权限值 -->"),
    "<!-- 변경 전: <string>--sandbox</string><string>danger-full-access</string> -->": ("<!-- Before: <string>--sandbox</string><string>danger-full-access</string> -->", "<!-- 変更前: <string>--sandbox</string><string>danger-full-access</string> -->", "<!-- 变更前：<string>--sandbox</string><string>danger-full-access</string> -->"),
    "<!-- 변경 후: <string>--sandbox</string><string>workspace-write</string> (또는 read-only) -->": ("<!-- After: <string>--sandbox</string><string>workspace-write</string> (or read-only) -->", "<!-- 変更後: <string>--sandbox</string><string>workspace-write</string>（または read-only） -->", "<!-- 变更后：<string>--sandbox</string><string>workspace-write</string>（或 read-only） -->"),
    "<!-- Hermes 데몬이면 group_sessions_per_user: true 설정 확인 -->": ("<!-- For a Hermes daemon, confirm group_sessions_per_user: true -->", "<!-- Hermes デーモンなら group_sessions_per_user: true の設定を確認 -->", "<!-- 若为 Hermes 守护进程，请确认已设置 group_sessions_per_user: true -->"),
    "# 1) plist/스크립트에서 하드코딩된 시크릿 삭제 및 키 재발급": ("# 1) Remove hardcoded secrets from the plist and scripts, then rotate the keys", "# 1) plist/スクリプトからハードコードされたシークレットを削除し、鍵を再発行", "# 1) 从 plist/脚本中删除硬编码密钥并重新签发"),
    "# 2) macOS Keychain 또는 권한 600 파일에서 런타임 로드": ("# 2) Load them at run time from the macOS Keychain or a file with mode 600", "# 2) macOS Keychain または権限 600 のファイルから実行時に読み込む", "# 2) 运行时从 macOS Keychain 或权限为 600 的文件加载"),
    "## 금지 규칙 및 실행 경계": ("## Prohibitions and boundaries", "## 禁止ルールと実行境界 (must not / max)", "## 禁止规则与执行边界 (must not / max)"),
    "- 허용된 경로 바깥의 파일은 절대 수정하지 않는다.": ("- Never modify files outside the allowed paths.", "- 許可されたパス以外のファイルは絶対に変更しない。", "- 绝不修改允许路径之外的文件。"),
    "- 확인하지 않은 파일이나 실행하지 않은 테스트 결과를 추측해 보고하지 않는다.": ("- Must not guess at files you have not read or tests you have not run.", "- 確認していないファイルや実行していないテストの結果を推測で報告しない。", "- 不得臆测未查看的文件或未运行的测试结果。"),
    "- 최대 반복 횟수를 넘기거나 동일 오류가 2회 반복되면 즉시 중단하고 보고한다.": ("- Stop and report when the max iteration count is exceeded or the same error occurs twice.", "- 最大反復回数を超えるか、同じエラーが 2 回続いたら直ちに中断して報告する。", "- 超过最大迭代次数或同一错误重复 2 次时，立即停止并汇报。"),
    "# 기존 .md frontmatter에 아래 키를 병합": ("# Merge these keys into the existing .md frontmatter", "# 既存の .md frontmatter に以下のキーを統合", "# 将以下键合并到现有 .md frontmatter"),
    "# .codex/agents/*.toml 상단에 모델과 최소 권한 샌드박스를 명시": ("# Declare the model and a least-privilege sandbox at the top of .codex/agents/*.toml", "# .codex/agents/*.toml の先頭にモデルと最小権限サンドボックスを明記", "# 在 .codex/agents/*.toml 顶部声明模型与最小权限沙箱"),
    "<!-- 사전에 `mkdir -p ~/Library/Logs/<label>` 실행 후 plist 최상위 dict에 추가 -->": ("<!-- Run `mkdir -p ~/Library/Logs/<label>` first, then add this to the top-level dict of the plist -->", "<!-- 事前に `mkdir -p ~/Library/Logs/<label>` を実行し、plist の最上位 dict に追加 -->", "<!-- 先执行 `mkdir -p ~/Library/Logs/<label>`，再添加到 plist 顶层 dict -->"),
    "# 데몬이 호출하는 대상 스크립트 본문에 제한된 재시도와 예외 복구 경로 추가 (스케줄 데몬에 무조건 KeepAlive=true 금지)": ("# Add bounded retry and a recovery path to the script the daemon calls (do not force KeepAlive=true on scheduled daemons)", "# デーモンが呼ぶ対象スクリプトに、回数制限付きリトライと例外復旧経路を追加（スケジュール型デーモンへの無条件の KeepAlive=true は禁止）", "# 在守护进程调用的目标脚本中加入有限重试与异常恢复路径（禁止对定时守护进程一律设置 KeepAlive=true）"),
    "## 역할 및 목표": ("## Role and goal", "## 役割と目標 (role)", "## 角色与目标 (role)"),
    "- 담당 역할: 지정된 범위의 분석 또는 구현을 전담한다.": ("- Role: own the analysis or implementation within the named scope.", "- 担当役割: 指定範囲の分析または実装を専任する。", "- 职责：专门负责指定范围内的分析或实现。"),
    "- 완료 조건: 검증 명령 통과 결과와 근거 파일 경로를 반환한다.": ("- Done when: the verification commands pass and the evidence file paths are returned.", "- 完了条件: 検証コマンドの合格結果と根拠ファイルのパスを返す。", "- 完成条件：返回验证命令通过的结果与依据文件路径。"),
    "## 목적": ("## Purpose", "## 目的", "## 目的"),
    "이 에이전트가 수행하는 작업과 대상 범위를 적습니다.": ("Describe what this agent does and its scope.", "このエージェントが行う作業と対象範囲を書きます。", "说明该智能体执行的任务与适用范围。"),
    "## 실행": ("## Running", "## 実行", "## 运行"),
    "필수 설정과 실행 명령을 적습니다.": ("List the required configuration and the run command.", "必須の設定と実行コマンドを書きます。", "写明必需配置与运行命令。"),
    "## 검증": ("## Verification", "## 検証", "## 验证"),
    "재현 가능한 테스트 명령과 기대 결과를 적습니다.": ("List reproducible test commands and expected results.", "再現可能なテストコマンドと期待結果を書きます。", "写明可复现的测试命令与预期结果。"),
    "# 실행 경로": ("# Execution path", "# 実行経路", "# 执行路径"),
    "- 트리거: 호출 조건과 입력 출처": ("- Trigger: call conditions and input source", "- トリガー: 呼び出し条件と入力元", "- 触发：调用条件与输入来源"),
    "- 엔진: 실행 함수 또는 모델": ("- Engine: function or model that runs", "- エンジン: 実行関数またはモデル", "- 引擎：执行函数或模型"),
    "- 도구: 허용 도구와 권한": ("- Tools: allowed tools and permissions", "- ツール: 許可ツールと権限", "- 工具：允许的工具与权限"),
    "- 상태: 저장 위치와 갱신 규칙": ("- State: storage location and update rules", "- 状態: 保存場所と更新ルール", "- 状态：存储位置与更新规则"),
    "# 데몬 실행 경로 문서화: 트리거(StartCalendarInterval/KeepAlive) · 실행 스크립트 · 허용 도구 · 상태 파일 경로": ("# Document the daemon path: trigger (StartCalendarInterval/KeepAlive), script, allowed tools, state file path", "# デーモンの実行経路を文書化: トリガー (StartCalendarInterval/KeepAlive)・実行スクリプト・許可ツール・状態ファイルのパス", "# 记录守护进程执行路径：触发 (StartCalendarInterval/KeepAlive)、执行脚本、允许的工具、状态文件路径"),
    "# launchd 설정 점검 항목": ("# launchd configuration checklist", "# launchd 設定の点検項目", "# launchd 配置检查项"),
    "- Label, ProgramArguments, WorkingDirectory를 고정한다.": ("- Fix Label, ProgramArguments and WorkingDirectory.", "- Label、ProgramArguments、WorkingDirectory を固定する。", "- 固定 Label、ProgramArguments 与 WorkingDirectory。"),
    "- 제한된 환경변수만 전달한다.": ("- Pass only a limited set of environment variables.", "- 限定した環境変数だけを渡す。", "- 仅传递受限的环境变量。"),
    "- stdout/stderr 로그 경로를 지정한다.": ("- Set stdout and stderr log paths.", "- stdout/stderr のログパスを指定する。", "- 指定 stdout/stderr 日志路径。"),
    "- 변경 후 `plutil -lint agent.plist`로 검증한다.": ("- Verify changes with `plutil -lint agent.plist`.", "- 変更後に `plutil -lint agent.plist` で検証する。", "- 变更后用 `plutil -lint agent.plist` 验证。"),
    "# launchd plist 점검: Label, ProgramArguments, WorkingDirectory, StandardOutPath/ErrorPath 분리 후 `plutil -lint` 확인": ("# launchd plist check: separate Label, ProgramArguments, WorkingDirectory and StandardOutPath/ErrorPath, then run `plutil -lint`", "# launchd plist の点検: Label、ProgramArguments、WorkingDirectory、StandardOutPath/ErrorPath を分離し、`plutil -lint` で確認", "# launchd plist 检查：拆分 Label、ProgramArguments、WorkingDirectory、StandardOutPath/ErrorPath 后用 `plutil -lint` 确认"),
    "# 등록 및 상태 확인": ("# Register and check state", "# 登録と状態確認", "# 注册并检查状态"),
    "# 최근 실행 확인": ("# Check recent runs", "# 直近の実行を確認", "# 检查近期运行"),
    "## 실제 호출 기록": ("## Invocation record", "## 実際の呼び出し記録", "## 真实调用记录"),
    "- 시나리오와 입력 식별자:": ("- Scenario and input identifier:", "- シナリオと入力識別子:", "- 场景与输入标识："),
    "- 호출 시각과 실행 환경:": ("- Call time and environment:", "- 呼び出し時刻と実行環境:", "- 调用时间与运行环境："),
    "- 종료 상태와 출력 요약:": ("- Exit status and output summary:", "- 終了状態と出力の要約:", "- 退出状态与输出摘要："),
    "- 검증 기준 및 결과:": ("- Verification criteria and result:", "- 検証基準と結果:", "- 验证标准与结果："),
    "- 실패 시 오류와 재현 방법:": ("- On failure, the error and how to reproduce it:", "- 失敗時のエラーと再現方法:", "- 失败时的错误与复现方法："),
    "민감한 입력값은 기록하지 않고, 성공 및 실패 사례를 각각 남긴다.": ("Leave out sensitive input values, and keep one success and one failure case.", "機微な入力値は記録せず、成功例と失敗例をそれぞれ残す。", "不记录敏感输入值，并分别保留成功与失败案例。"),
    "# 변경 이력 확인": ("# Check change history", "# 変更履歴を確認", "# 查看变更历史"),
    "# 각 변경은 목적과 검증 결과를 커밋 메시지 또는 변경 기록에 남긴다.": ("# Record the purpose and verification result of each change in the commit message or changelog.", "# 各変更の目的と検証結果をコミットメッセージまたは変更記録に残す。", "# 在提交信息或变更记录中写明每次变更的目的与验证结果。"),
    "# 대표 시나리오를 실제 입력으로 실행하고 결과를 기록한다.": ("# Run a representative scenario with real input and record the result.", "# 代表的なシナリオを実際の入力で実行し、結果を記録する。", "# 用真实输入运行代表性场景并记录结果。"),
    "# 기록할 항목: 실행 시각, 입력 식별자, 종료 코드, 결과, 오류 요약.": ("# Record: run time, input identifier, exit code, result, error summary.", "# 記録する項目: 実行時刻、入力識別子、終了コード、結果、エラーの要約。", "# 记录项：运行时间、输入标识、退出码、结果、错误摘要。"),
}

# Suffix of the generic daemon snippet: "# {title}: ..." -> (en, ja, zh).
_SNIPPET_LINT_SUFFIX = ": 대상 데몬 스크립트와 plist 설정을 점검하고 `plutil -lint`로 검증하세요."
_SNIPPET_LINT_TR = (
    ": check the target daemon script and plist, then verify with `plutil -lint`.",
    ": 対象デーモンのスクリプトと plist 設定を点検し、`plutil -lint` で検証してください。",
    "：检查目标守护脚本与 plist 配置，并用 `plutil -lint` 验证。",
)

# Same structure as prescriber._prescription's Korean repair prompt: (en, ja, zh).
_PROMPT_TR = (
    "Repair the {kind} agent '{name}' in repository '{repo}'. Target path: {path}. Check '{label}' ({id}), status {st}: {detail}. {instr} Adapt the patch draft to the actual structure, apply it, then report the changed files and verification results.",
    "リポジトリ '{repo}' の {kind} エージェント '{name}' を修復してください。対象パス: {path}。診断項目 '{label}' ({id})、状態 {st}: {detail}。{instr} パッチ案を実際の構造に合わせて適用し、変更したファイルと検証結果を報告してください。",
    "请修复仓库 '{repo}' 中的 {kind} 智能体 '{name}'。目标路径：{path}。诊断项 '{label}' ({id})，状态 {st}：{detail}。{instr} 请结合实际结构应用补丁草稿，并汇报变更文件与验证结果。",
)

_CSS = r""":root{
  color-scheme:light;
  --bg:#e5e9ea;--panel:#fafbfb;--panel2:#eef1f2;--line:#d2d9db;--line2:#a9b4b8;
  --ink:#11181b;--ink2:#3e4a50;--ink3:#59666c;
  --acc:#0a5963;--acc-ink:#fff;--acc-wash:#d5e7e9;
  --ecg:#e4bdb8;--ecg2:#f3e3e1;
  --pass:#23704d;--warn:#8a5000;--fail:#ac1f2d;--pass-wash:#dcece3;--warn-wash:#f6e3c3;--fail-wash:#f6d3d3;
  --daemon:#7b3b96;--loop:#0c6c78;--sub:#3554bd;--mcp:#59666c;--hook:#8a5000;
  --hatch:rgba(17,24,27,.11);--track:#dbe1e3;--scrim:rgba(17,24,27,.45);
  --pop:0 10px 30px rgba(17,24,27,.18);
  --num:"DIN Alternate","Bahnschrift","D-DIN","Roboto Condensed","Helvetica Neue",Arial,sans-serif;
  --mono:ui-monospace,"SF Mono",SFMono-Regular,Menlo,Consolas,monospace;
  --sans:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
}
[data-theme="dark"]{
  color-scheme:dark;
  --bg:#0b0f11;--panel:#13191c;--panel2:#1a2226;--line:#283237;--line2:#47555c;
  --ink:#e8edef;--ink2:#b3bec3;--ink3:#95a3a9;
  --acc:#69c5cd;--acc-ink:#06181a;--acc-wash:#15363b;
  --ecg:#573236;--ecg2:#2a1e21;
  --pass:#6cc597;--warn:#e6ab51;--fail:#f58a8d;--pass-wash:#15332a;--warn-wash:#3d2c10;--fail-wash:#48191f;
  --daemon:#cd97e6;--loop:#62c3cd;--sub:#93abff;--mcp:#a3b0b6;--hook:#e6ab51;
  --hatch:rgba(232,237,239,.12);--track:#2a353a;--scrim:rgba(0,0,0,.6);
  --pop:0 12px 34px rgba(0,0,0,.55);
}
:lang(ko){--sans:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Pretendard","Malgun Gothic","Noto Sans KR",sans-serif}
:lang(ja){--sans:-apple-system,BlinkMacSystemFont,"Hiragino Sans","Hiragino Kaku Gothic ProN","Yu Gothic UI","Meiryo","Noto Sans JP",sans-serif}
:lang(zh-CN){--sans:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei","Noto Sans SC",sans-serif}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-padding-top:64px}
body{margin:0;background:var(--bg);color:var(--ink);font:400 14px/1.5 var(--sans);font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}
:lang(ko) body,body:lang(ko){word-break:keep-all;overflow-wrap:anywhere}
:lang(ja) body{line-break:strict}
:lang(ja) :is(h1,h2,h3){word-break:auto-phrase}
h1,h2,h3,h4,p,ul,ol,dl,dd,figure{margin:0}
ul,ol{padding:0;list-style:none}
button,input,select{font:inherit;color:inherit}
button{cursor:pointer}
a{color:var(--acc);text-underline-offset:3px}
:focus-visible{outline:2px solid var(--acc);outline-offset:2px;border-radius:3px}
[hidden]{display:none!important}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.skip{position:absolute;left:12px;top:-60px;z-index:90;background:var(--acc);color:var(--acc-ink);padding:8px 14px;border-radius:4px}
.skip:focus{top:8px}
.n{font-family:var(--num);font-weight:700;letter-spacing:.005em}
.mono{font-family:var(--mono);font-size:12px}
.dim{color:var(--ink3)}
.nw{white-space:nowrap}
b,strong{font-weight:650}

/* top bar */
.bar{position:sticky;top:0;z-index:40;background:var(--panel);border-bottom:1px solid var(--line)}
.bar-in{display:flex;align-items:center;gap:10px 16px;min-height:52px;padding:6px 24px;max-width:1800px;margin:0 auto}
.word{display:flex;align-items:center;gap:9px;font-size:16px;font-weight:700;letter-spacing:-.015em;color:var(--ink);text-decoration:none;white-space:nowrap}
.word svg{display:block}
.bar-meta{color:var(--ink3);font-size:13px;white-space:nowrap}
.sp{flex:1}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:32px;padding:4px 12px;border:1px solid var(--line2);border-radius:4px;background:var(--panel);color:var(--ink);font-size:13px;font-weight:600;text-decoration:none;white-space:nowrap;transition:background .12s,border-color .12s}
.btn:hover{background:var(--panel2);border-color:var(--ink3)}
.btn:active{background:var(--line)}
.btn[disabled]{opacity:.45;cursor:not-allowed}
.btn.pri{background:var(--acc);border-color:var(--acc);color:var(--acc-ink)}
.btn.pri:hover{background:color-mix(in srgb,var(--acc) 86%,var(--ink))}
.btn.quiet{border-color:transparent;background:transparent;color:var(--acc);padding:4px 6px}
.btn.quiet:hover{background:var(--acc-wash)}
.btn svg{flex:none}
.seg{display:inline-flex;border:1px solid var(--line2);border-radius:4px;overflow:hidden;background:var(--panel)}
.seg button{border:0;border-left:1px solid var(--line);background:transparent;min-height:30px;padding:3px 11px;font-size:13px;font-weight:600;color:var(--ink2);white-space:nowrap;display:inline-flex;align-items:center;gap:6px}
.seg button:first-child{border-left:0}
.seg button:hover{background:var(--panel2)}
.seg button[aria-pressed="true"]{background:var(--acc);color:var(--acc-ink)}
.seg button[aria-pressed="true"] .ct{color:inherit;opacity:.85}
.seg button:focus-visible{outline-offset:-3px}
.seg .ct{color:var(--ink3);font-weight:500}
.seg button[aria-pressed="true"] .mk{--mk:currentColor}
.tagx{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:600;padding:3px 9px;border-radius:3px;white-space:nowrap;background:var(--pass-wash);color:var(--pass)}
.tagx.loc{background:var(--warn-wash);color:var(--warn)}

/* tier, marks, strip, heat */
.tier{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:3px;font:700 14px/1 var(--num);flex:none}
.tier.S{background:var(--acc);color:var(--acc-ink)}
.tier.A{background:var(--acc-wash);color:var(--acc)}
.tier.B{background:var(--track);color:var(--ink2)}
.tier.C{background:var(--warn-wash);color:var(--warn)}
.tier.D{background:var(--fail-wash);color:var(--fail)}
.mk{flex:none;display:block;overflow:visible}
.mk *{fill:var(--mk);stroke:var(--mk);stroke-width:1.6;stroke-linejoin:round}
.mk.ho *{fill:var(--panel)}
.k-daemon-agent{--mk:var(--daemon)}.k-loop-agent{--mk:var(--loop)}.k-active-subagent{--mk:var(--sub)}
.k-mcp-server{--mk:var(--mcp)}.k-hook-mod{--mk:var(--hook)}.k-declarative-agent{--mk:var(--ink3)}.k-code-agent{--mk:var(--ink3)}
.strip{display:grid;grid-template-columns:repeat(4,1fr) 4px 1fr;gap:1px;height:8px}
.strip i{background:var(--track);display:block;position:relative;overflow:hidden}
.strip i.gap{background:transparent}
.strip i::after{content:"";position:absolute;inset:0 auto 0 0;width:calc(var(--v)*1%);background:var(--acc)}
.strip i.m::after{background:var(--ink3)}
.heat{display:block;text-align:center;font:700 14px/26px var(--num);height:26px;min-width:34px;color:var(--ink2);border-radius:2px}
.heat.h2{background:color-mix(in srgb,var(--warn-wash) 55%,transparent);color:var(--ink)}
.heat.h1{background:var(--warn-wash);color:var(--warn)}
.heat.h0{background:var(--fail-wash);color:var(--fail)}
.heat.u{background:repeating-linear-gradient(135deg,var(--hatch) 0 1.5px,transparent 1.5px 5px);color:var(--ink3)}
.st{display:inline-flex;align-items:center;gap:5px;font-size:12.5px;font-weight:600;white-space:nowrap}
.st svg{flex:none}
.st.PASS{color:var(--pass)}.st.WARN{color:var(--warn)}.st.FAIL{color:var(--fail)}

/* plots */
.plot{position:relative}
.plot svg{display:block;width:100%;overflow:visible}
.plot text{font-family:var(--sans);font-size:12px;fill:var(--ink3)}
.plot .halo{paint-order:stroke;stroke:var(--panel);stroke-width:4px}
.plot .g1{stroke:var(--ecg);stroke-width:1}.plot .g2{stroke:var(--ecg2);stroke-width:1}
.plot .iso{stroke:var(--ink3);stroke-width:1;stroke-dasharray:2 3}
.plot .zone{font:700 15px var(--num);fill:var(--ink2)}
.plot .pt{cursor:pointer}
.plot .pt .s{fill:var(--mk);stroke:var(--panel);stroke-width:1.2;paint-order:stroke}
.plot .pt.ho .s{fill:var(--panel);stroke:var(--mk);stroke-width:2}
.plot .pt.off{opacity:.13;pointer-events:none}
.plot .pt.sel .ring{stroke:var(--ink);stroke-width:2;fill:none}
.plot .pt .ring{stroke:none;fill:transparent}
.plot .pt:hover .ring{stroke:var(--ink2);stroke-width:1.5}
.legend{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:12.5px;color:var(--ink2)}
.legend span{display:inline-flex;align-items:center;gap:6px}
.radar .ring{fill:none;stroke:var(--ecg);stroke-width:1}
.radar .avg{fill:none;stroke:var(--ink3);stroke-width:1.3;stroke-dasharray:3 3}
.radar .me{fill:color-mix(in srgb,var(--acc) 20%,transparent);stroke:var(--acc);stroke-width:2;stroke-linejoin:round}
.radar text{font:600 12px var(--sans);fill:var(--ink2)}
.tip{position:fixed;z-index:80;pointer-events:none;background:var(--ink);color:var(--panel);font-size:12.5px;line-height:1.45;padding:7px 10px;border-radius:4px;max-width:280px;box-shadow:var(--pop)}
.tip b{display:block;font-size:13px}
.toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:95;background:var(--ink);color:var(--panel);padding:9px 16px;border-radius:4px;font-size:13.5px;font-weight:600;box-shadow:var(--pop);max-width:min(92vw,560px)}

/* five-axis rows */
.axes{display:grid;gap:7px}
.ax{display:grid;grid-template-columns:minmax(0,1fr) minmax(70px,42%) 40px;gap:10px;align-items:center;font-size:13px}
.ax .lab{color:var(--ink2);line-height:1.3}
.ax .t{height:8px;background:var(--track);position:relative;overflow:hidden}
.ax .t::after{content:"";position:absolute;inset:0 auto 0 0;width:calc(var(--v)*1%);background:var(--acc)}
.ax.m .t::after{background:var(--ink3)}
.ax .n{text-align:right;font-size:16px;line-height:1}
.ax.m{border-top:1px solid var(--line);padding-top:8px;margin-top:1px}

/* forms and tables */
.search{position:relative;flex:1 1 260px;min-width:200px;max-width:460px}
.search input{width:100%;min-height:34px;padding:5px 34px 5px 32px;border:1px solid var(--line2);border-radius:4px;background:var(--panel)}
.search input::placeholder{color:var(--ink3);opacity:1}
.search svg{position:absolute;left:10px;top:10px;color:var(--ink3);pointer-events:none}
.search kbd{position:absolute;right:8px;top:7px;font:600 11px/18px var(--mono);border:1px solid var(--line2);border-radius:3px;padding:0 5px;color:var(--ink3);pointer-events:none}
.search input:focus~kbd{display:none}
.sel{appearance:none;-webkit-appearance:none;min-height:32px;max-width:200px;padding:3px 26px 3px 10px;border:1px solid var(--line2);border-radius:4px;background:var(--panel) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6'%3E%3Cpath d='M1 1l4 4 4-4' fill='none' stroke='%23788' stroke-width='1.6'/%3E%3C/svg%3E") no-repeat right 9px center;font-size:13px;font-weight:600;text-overflow:ellipsis}
.sel.on{border-color:var(--acc);color:var(--acc)}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th{font-weight:600;font-size:12.5px;color:var(--ink3);text-align:left;padding:6px 8px;white-space:nowrap}
td{padding:6px 8px;border-top:1px solid var(--line);vertical-align:middle}
.r{text-align:right}.c{text-align:center}
.empty{padding:56px 20px;text-align:center;color:var(--ink2)}
.empty p{margin:0 0 14px}
pre{margin:0;padding:11px 13px;background:var(--panel2);border:1px solid var(--line);border-radius:4px;overflow:auto;font:12.5px/1.55 var(--mono);white-space:pre;tab-size:2;word-break:normal;overflow-wrap:normal}
@media (max-width:560px){#theme .lbl{display:none}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
@media (forced-colors:active){.strip i::after,.ax .t::after{background:CanvasText}.heat{border:1px solid}}
.wrap{max-width:1800px;margin:0 auto;padding:16px 24px 48px}
.ov{display:grid;grid-template-columns:minmax(320px,4fr) minmax(440px,6fr) minmax(290px,3.6fr);background:var(--panel);border:1px solid var(--line);border-radius:6px}
.ov>section{padding:18px 22px 20px;min-width:0}
.ov>section+section{border-left:1px solid var(--line)}
h2{font-size:15px;font-weight:650;line-height:1.35}
.big{display:flex;align-items:flex-end;gap:12px;margin:8px 0 10px}
.big .n{font-size:84px;line-height:.82;letter-spacing:-.02em}
.big .of{font-size:17px;color:var(--ink3);padding-bottom:1px}
.big .tier{width:38px;height:38px;font-size:26px;border-radius:4px;margin-left:auto}
.rank{font-size:13.5px;color:var(--ink2)}
.rank small{display:block;font-size:12.5px;color:var(--ink3)}
.comp{margin:16px 0 18px}
.comp-bar{display:flex;height:16px;background:var(--track);position:relative}
.comp-bar i{display:block;height:100%}
.comp-bar .d{background:var(--acc)}.comp-bar .m{background:var(--ink3)}
.comp-bar .b{background:repeating-linear-gradient(135deg,var(--acc) 0 2px,transparent 2px 5px)}
.comp-key{display:flex;flex-wrap:wrap;gap:2px 16px;font-size:12.5px;color:var(--ink2);margin-top:7px}
.comp-key span{display:inline-flex;align-items:center;gap:6px}
.comp-key i{width:10px;height:10px;flex:none}
.comp-key .n{font-size:15px;color:var(--ink)}
#score{display:flex;flex-direction:column}#score .axes{gap:13px;flex:1;align-content:space-between;max-height:210px}#score .ax{grid-template-columns:minmax(0,1fr) minmax(70px,44%) 40px}#score .ax.m{padding-top:13px}
.map-h{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 20px;margin-bottom:8px}
.map-foot{display:flex;flex-wrap:wrap;justify-content:space-between;gap:2px 16px;margin-top:8px;font-size:12.5px;color:var(--ink3)}
.note{display:grid;gap:9px;font-size:13.5px;color:var(--ink2);margin:8px 0 18px}
.note b{color:var(--ink)}
.top{border-top:1px solid var(--line);padding-top:14px}
.top ol{margin-top:6px}
.top li+li{border-top:1px solid var(--line)}
.top button{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:1px 12px;width:100%;border:0;background:transparent;text-align:left;padding:8px 6px;margin:0 -6px;width:calc(100% + 12px);border-radius:3px}
.top button:hover{background:var(--panel2)}
.top .ti{font-weight:600;font-size:13.5px;line-height:1.35}
.top .me{grid-column:1;font-size:12.5px;color:var(--ink3)}
.top .ga{grid-row:1/3;grid-column:2;align-self:center;color:var(--acc);font-size:15px;white-space:nowrap}

.bench{margin-top:16px;background:var(--panel);border:1px solid var(--line);border-radius:6px}
.tabs{display:flex;align-items:stretch;gap:2px;border-bottom:1px solid var(--line);padding:0 14px;overflow-x:auto;scrollbar-width:none}
.tabs::-webkit-scrollbar{display:none}
.tab{border:0;background:transparent;padding:13px 12px 11px;font-size:14px;font-weight:600;color:var(--ink2);white-space:nowrap;border-bottom:3px solid transparent;display:inline-flex;align-items:baseline;gap:7px}
.tab:hover{color:var(--ink);background:var(--panel2)}
.tab[aria-selected="true"]{color:var(--ink);border-bottom-color:var(--acc)}
.tab:focus-visible{outline-offset:-3px}
.tab .n{font-size:15px;color:var(--ink3)}
.tab[aria-selected="true"] .n{color:var(--acc)}
.tl{display:flex;gap:2px}
#chip{margin-left:auto;align-self:center;padding:0 2px 0 12px}
.filters{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:11px 16px;border-bottom:1px solid var(--line)}
.filters .fs{display:contents}
.filters .search{flex-basis:210px;min-width:190px}
.filters .sel{max-width:148px}
.split{display:grid;grid-template-columns:minmax(0,1fr) 430px}
.split.solo{grid-template-columns:minmax(0,1fr)}
#stage{min-width:0;container-type:inline-size}
.side{border-left:1px solid var(--line);min-width:0}
.side-in{position:sticky;top:53px;max-height:calc(100vh - 53px);overflow:auto;overscroll-behavior:contain;scrollbar-width:thin}

/* live table */
.live{table-layout:fixed}
.live thead{position:sticky;top:53px;z-index:5;background:var(--panel)}
.live thead th{padding:0;border-bottom:1px solid var(--line2)}
.live thead tr:first-child th{border-bottom:0;font-size:12px;padding:7px 4px 0}
.grp{display:block;border-bottom:1px solid var(--line2);padding-bottom:3px;margin:0 2px;text-align:center}
.srt{display:flex;align-items:center;gap:4px;width:100%;min-height:32px;border:0;background:transparent;padding:4px 8px;font-size:12.5px;font-weight:600;color:var(--ink2)}
.c .srt{justify-content:center;padding:4px 1px}.r .srt{justify-content:flex-end}
.srt:hover{color:var(--ink);background:var(--panel2)}
.srt:focus-visible{outline-offset:-2px}
.srt::after{content:"";width:0;height:0;border:4px solid transparent;border-bottom:0;border-top-color:currentColor;opacity:0;flex:none}
th[aria-sort] .srt{color:var(--acc)}
th[aria-sort] .srt::after{opacity:1}
th[aria-sort="ascending"] .srt::after{transform:rotate(180deg)}
.c .srt::after{display:none}
.c[aria-sort] .srt{text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:4px}
.live tbody tr{cursor:pointer}
.live tbody tr:hover{background:var(--panel2)}
.live tbody tr.on{background:var(--acc-wash)}
.live td{padding:5px 4px;height:46px}
.live td:first-child,.live th:first-child .srt{padding-left:16px}
.live td:last-child,.live th:last-child .srt{padding-right:16px}
.who{display:grid;grid-template-columns:14px minmax(0,1fr);gap:0 10px;align-items:center;width:100%;border:0;background:transparent;padding:0;text-align:left}
.who b{display:block;font-size:14px;line-height:1.3;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.who small{display:block;font-size:12px;color:var(--ink3);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.who .strip{display:none;margin-top:5px}
.live .sc{font-size:18px}
.sct{display:inline-flex;align-items:center;gap:8px;justify-content:flex-end}
.wn{display:inline-flex;align-items:center;gap:4px;color:var(--warn);font-weight:650}
.gain{color:var(--acc);font-size:15px}
.w-name{width:auto}.w-sc{width:92px}.w-ax{width:64px}.w-st{width:100px}.w-wn{width:74px}.w-rc{width:108px}
@container (max-width:860px){.col-st{display:none}.w-ax{width:62px}}
@container (max-width:720px){.col-wn{display:none}.w-ax{width:56px}.w-rc{width:100px}.c .srt{font-size:12px}}
@container (max-width:600px){.col-ax{display:none}.live thead tr:first-child{display:none}.who .strip{display:grid}.live td{height:60px}}
@container (max-width:400px){.col-rc{display:none}.live td:nth-child(2),.live th:nth-child(2) .srt{padding-right:14px}.w-sc{width:104px}}

/* inspector */
.ins-empty{padding:60px 30px;text-align:center;color:var(--ink3)}
.ins-h{position:sticky;top:0;z-index:3;background:var(--panel);padding:15px 20px 12px;border-bottom:1px solid var(--line)}
.ins-h .row{display:flex;align-items:center;gap:10px}
.ins-h h3{font-size:18px;font-weight:700;letter-spacing:-.01em;line-height:1.25;min-width:0;overflow-wrap:anywhere;flex:1}
.ins-h .n{font-size:28px;line-height:1}
.x{border:0;background:transparent;width:34px;height:34px;border-radius:4px;display:none;align-items:center;justify-content:center;flex:none}
.x:hover{background:var(--panel2)}
.ins-meta{font-size:12.5px;color:var(--ink2);margin-top:5px;overflow-wrap:anywhere}
.ins-b{padding:16px 20px 28px;display:grid;gap:24px}
.ins-b>*{min-width:0}
.ins-b h4{font-size:14px;font-weight:650;margin-bottom:9px;display:flex;justify-content:space-between;gap:12px;align-items:baseline}
.ins-b h4 .dim{font-weight:400;font-size:12.5px}
.role{font-size:13.5px;color:var(--ink2);overflow-wrap:anywhere}
.ins-ax{display:grid;gap:12px;justify-items:center}
.ins-ax .axes{width:100%}
.ins-ax .ax{grid-template-columns:minmax(0,1fr) 32% 38px 44px}
.ins-ax .df{font-size:12.5px;text-align:right;color:var(--ink3)}
.ins-ax .df.neg{color:var(--warn)}
.flow{position:relative}
.flow li{display:grid;grid-template-columns:20px minmax(0,1fr);gap:0 12px;padding-bottom:15px;position:relative}
.flow li:last-child{padding-bottom:0}
.flow li:not(:last-child)::before{content:"";position:absolute;left:9px;top:21px;bottom:-1px;width:2px;background:var(--line2)}
.flow .nd{width:20px;height:20px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:var(--pass-wash);color:var(--pass)}
.flow .nd.WARN{background:var(--warn-wash);color:var(--warn)}.flow .nd.FAIL{background:var(--fail-wash);color:var(--fail)}
.flow .fl{font-size:12.5px;color:var(--ink3);line-height:20px}
.flow .fv{font-size:14px;font-weight:600;line-height:1.4;overflow-wrap:anywhere}
.flow .fx{display:grid;gap:2px;margin-top:3px;font-size:12.5px}
.flow .fx>span{display:flex;gap:6px;align-items:flex-start;color:var(--ink2);line-height:1.45}
.flow .fx svg{flex:none;margin-top:3px}
.flow .fx .FAIL svg{color:var(--fail)}.flow .fx .WARN svg{color:var(--warn)}
.flow .fx .ok{color:var(--ink3)}
.warns{display:grid;gap:7px}
.warns li{display:grid;grid-template-columns:14px minmax(0,1fr);gap:8px;font-size:13.5px;line-height:1.45}
.warns svg{color:var(--warn);margin-top:4px}
.rx{border:1px solid var(--line);border-radius:5px}
.rx+.rx{margin-top:8px}
.rx.on{border-color:var(--acc);background:color-mix(in srgb,var(--acc-wash) 45%,transparent)}
.rx-h{display:grid;grid-template-columns:18px minmax(0,1fr) auto;gap:2px 10px;padding:10px 12px}
.rx-h .ti{font-weight:650;font-size:13.5px;line-height:1.4;cursor:pointer}
.rx-h .ga{font-size:16px;color:var(--acc);line-height:1.2}
.rx-h .de{grid-column:2/4;font-size:12.5px;color:var(--ink2);display:flex;flex-wrap:wrap;gap:1px 10px}
input[type=checkbox]{width:16px;height:16px;margin:2px 0 0;accent-color:var(--acc);cursor:pointer;flex:none}
summary{cursor:pointer;list-style:none}
summary::-webkit-details-marker{display:none}
.tw::before{content:"";display:inline-block;width:6px;height:6px;border:solid currentColor;border-width:0 1.8px 1.8px 0;transform:rotate(-45deg);margin:0 9px 2px 2px;flex:none;transition:transform .12s}
details[open]>.tw::before{transform:rotate(45deg) translate(-1px,-1px)}
.rx details>summary{padding:6px 12px;font-size:12.5px;font-weight:600;color:var(--acc);border-top:1px solid var(--line)}
.rx .bd{padding:2px 12px 12px;display:grid;gap:9px;font-size:13px}
.rx .bd>*{min-width:0}
.acts{display:flex;flex-wrap:wrap;gap:7px}
.ck-g+.ck-g{margin-top:12px}
.ck-g>p{display:flex;justify-content:space-between;font-size:12.5px;font-weight:650;color:var(--ink2);padding-bottom:3px;border-bottom:1px solid var(--line2)}
.ck{display:grid;grid-template-columns:14px minmax(0,1fr) auto;gap:0 8px;padding:6px 0;font-size:13px;line-height:1.4}
.ck+.ck{border-top:1px solid var(--line)}
.ck svg{margin-top:3px}
.ck.PASS svg{color:var(--pass)}.ck.WARN svg{color:var(--warn)}.ck.FAIL svg{color:var(--fail)}
.ck small{display:block;font-size:12.5px;color:var(--ink3)}
.ck .pt{font-size:13.5px;color:var(--ink2)}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(112px,1fr));gap:10px 16px}
.facts dt{font-size:12.5px;color:var(--ink3)}
.facts dd{font:700 18px/1.2 var(--num)}

/* repairs */
.sub{display:flex;flex-wrap:wrap;align-items:center;gap:8px 14px;padding:13px 16px 10px}
.sub p{flex:1 1 300px;font-size:13px;color:var(--ink2)}
.pat{border-top:1px solid var(--line)}
.pat>.ph{display:grid;grid-template-columns:18px minmax(0,1fr);gap:0 11px;padding:11px 16px}
.pat summary{display:grid;grid-template-columns:minmax(0,1fr) minmax(60px,20%) 92px;gap:2px 16px;align-items:center}
.pat .ti{font-weight:650;font-size:14px;line-height:1.4}
.pat .de{font-size:12.5px;color:var(--ink3);grid-column:1}
.pat .br{height:8px;background:var(--track);grid-row:1/3;grid-column:2}
.pat .br i{display:block;height:100%;background:var(--acc)}
.pat .ga{grid-row:1/3;grid-column:3;text-align:right;font-size:16px;color:var(--acc)}
.pat:has(details[open]){background:color-mix(in srgb,var(--panel2) 60%,transparent)}
.pat .in{padding:12px 0 6px;display:grid;gap:12px;font-size:13.5px}
.pat .in>*{min-width:0}
.aff{columns:2;column-gap:24px}
.aff li{display:grid;grid-template-columns:16px minmax(0,1fr) auto auto;gap:9px;align-items:center;padding:4px 0;break-inside:avoid;font-size:13px}
.aff button{border:0;background:transparent;padding:2px 0;text-align:left;color:var(--ink);font-weight:600;display:flex;align-items:center;gap:8px;min-width:0}
.aff button span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.aff button:hover span{text-decoration:underline}
@container (max-width:640px){.aff{columns:1}.pat summary{grid-template-columns:minmax(0,1fr) 84px}.pat .br{display:none}.pat .ga{grid-column:2}}
.plan{padding:17px 20px 24px;display:grid;gap:16px}
.plan>*{min-width:0}
.pv{display:grid;grid-template-columns:auto 1fr auto;gap:14px;align-items:end}
.pv small{display:block;font-size:12.5px;color:var(--ink3)}
.pv .n{font-size:40px;line-height:1}
.pv .ar{height:2px;background:var(--line2);margin-bottom:15px;position:relative}
.pv .ar::after{content:"";position:absolute;right:0;top:-3px;border:4px solid transparent;border-left-color:var(--line2);border-right:0}
.pv .up{color:var(--acc)}
.tt{position:relative;height:34px}
.tt .b{position:absolute;inset:0 0 18px;background:var(--track)}
.tt .b i{position:absolute;inset:0 auto 0 0;background:var(--ink3)}
.tt .b u{position:absolute;top:0;bottom:0;background:var(--acc)}
.tt .th{position:absolute;top:-3px;width:1px;height:22px;background:var(--ink2)}
.tt .th span{position:absolute;top:22px;left:50%;transform:translateX(-50%);font:700 13px/1 var(--num);color:var(--ink2)}
.stack{display:grid;gap:7px}
.stack .btn{width:100%;white-space:normal;text-align:center}
.pl{max-height:260px;overflow:auto;border-top:1px solid var(--line);scrollbar-width:thin}
.pl li{display:grid;grid-template-columns:minmax(0,1fr) auto 26px;gap:10px;align-items:center;padding:6px 0;border-bottom:1px solid var(--line);font-size:13px;line-height:1.35}
.pl small{display:block;color:var(--ink3);font-size:12.5px}
.pl button{border:0;background:transparent;width:26px;height:26px;border-radius:3px;color:var(--ink3)}
.pl button:hover{background:var(--panel2);color:var(--fail)}

/* drafts, infra, distribution */
.grpx{border-top:1px solid var(--line)}
.grpx>summary{display:flex;align-items:center;padding:10px 16px;font-weight:650;font-size:14px}
.grpx>summary:hover{background:var(--panel2)}
.grpx>summary .n{margin-left:auto;font-size:16px;color:var(--ink2)}
.grpx>summary .prev{font-weight:400;font-size:12.5px;color:var(--ink3);margin-left:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0;flex:0 1 auto}
.grpx[open]>summary .prev{display:none}
.in-t th{border-bottom:1px solid var(--line2)}
.in-t td:first-child,.in-t th:first-child{padding-left:16px}
.in-t td:last-child,.in-t th:last-child{padding-right:16px}
.grpx .in-t td:first-child,.grpx .in-t th:first-child{padding-left:34px}
.in-t .nm{display:flex;align-items:center;gap:9px;font-weight:600;overflow-wrap:anywhere}
.in-t .mono{color:var(--ink3);overflow-wrap:anywhere}
@container (max-width:640px){.in-t .xc{display:none}.grpx .in-t td:first-child,.grpx .in-t th:first-child{padding-left:16px}}
.dist{display:grid;grid-template-columns:1fr 1fr}
.dist>section{padding:18px 22px 24px;min-width:0;border-top:1px solid var(--line)}
.dist>section:nth-child(-n+2){border-top:0}
.dist>section:nth-child(2n){border-left:1px solid var(--line)}
.dist>.full{grid-column:1/-1;border-left:0!important}
.dist h3{font-size:15px;font-weight:650}
.dist h3+p{font-size:13px;color:var(--ink3);margin-bottom:14px}
@container (max-width:860px){.dist{grid-template-columns:minmax(0,1fr)}.dist>section{border-left:0!important}.dist>section:nth-child(2){border-top:1px solid var(--line)}}
.rng{display:grid;grid-template-columns:minmax(110px,30%) minmax(0,1fr) 92px;gap:4px 14px;align-items:center;padding:8px 0;font-size:13.5px}
.rng+.rng{border-top:1px solid var(--line)}
.rng .tk{position:relative;height:22px;background:linear-gradient(90deg,var(--ecg) 1px,transparent 1px) 0 0/10% 100%,linear-gradient(var(--line2),var(--line2)) 0 50%/100% 1px no-repeat;border-right:1px solid var(--ecg)}
.rng .sp1{position:absolute;top:9px;height:4px;background:var(--acc);opacity:.4}
.rng .dt{position:absolute;top:4px;width:14px;height:14px;margin-left:-7px;border-radius:50%;background:var(--acc)}
.rng .en{position:absolute;top:5px;width:2px;height:12px;background:var(--acc);margin-left:-1px}
.rng small{display:block;color:var(--ink3);font-size:12.5px}
.rng .n{font-size:17px;text-align:right}
.mix{display:flex;height:10px;gap:1px;margin-bottom:4px}
.mix i{display:block;background:var(--mk)}
.ckr{display:grid;grid-template-columns:minmax(150px,34%) minmax(0,1fr) 150px;gap:3px 16px;align-items:center;padding:6px 0;font-size:13.5px}
.ckr+.ckr{border-top:1px solid var(--line)}
.ckr small{color:var(--ink3);font-size:12.5px;display:block}
.pwf{display:flex;height:14px;gap:1px}
.pwf i{display:block;height:100%}
.legend .pwf{align-items:stretch}
.pwf .FAIL{background:var(--fail)}.pwf .WARN{background:repeating-linear-gradient(135deg,var(--warn) 0 3px,var(--warn-wash) 3px 6px)}.pwf .PASS{background:var(--track)}
.ckr .nums{display:flex;gap:12px;justify-content:flex-end}
@container (max-width:640px){.ckr{grid-template-columns:minmax(0,1fr) 130px}.ckr .pwf{grid-column:1/-1;order:3}.rng{grid-template-columns:minmax(0,1fr) 60px}.rng .tk{grid-column:1/-1;order:3}}
.mt td{border:0;border-top:1px solid var(--line);padding:8px 4px}.mt th{padding:4px}
.mt tr:first-child td{border-top-color:var(--line2)}
.scroll{overflow-x:auto}

.opt{margin-top:16px;background:var(--panel);border:1px solid var(--line);border-radius:6px}
.opt-s{display:flex;align-items:center;padding:13px 18px;font-weight:650}
.opt .bd{padding:0 18px 18px;display:grid;gap:12px;justify-items:start;font-size:13.5px;color:var(--ink2)}
.opt pre{width:100%}
.opt .bd p{max-width:75ch}
footer{margin-top:18px;font-size:12.5px;color:var(--ink3)}

dialog{border:0;padding:0;margin:auto 0 0;width:100%;max-width:100%;height:min(90dvh,900px);max-height:90dvh;background:var(--panel);color:var(--ink);border-radius:10px 10px 0 0;overflow:auto;overscroll-behavior:contain}
dialog::backdrop{background:var(--scrim)}
dialog .x{display:inline-flex}
dialog .ins-b,dialog .ins-h{max-width:720px;margin-inline:auto}

@media (max-width:1340px){.ov{grid-template-columns:minmax(300px,2fr) minmax(0,3fr)}.ov>section:nth-child(3){grid-column:1/-1;border-left:0;border-top:1px solid var(--line);display:grid;grid-template-columns:1fr 1fr;gap:0 44px}.top{border-top:0;padding-top:0}.note{margin-bottom:0}.split{grid-template-columns:minmax(0,1fr) 390px}}
@media (max-width:1099px){.split{grid-template-columns:minmax(0,1fr)}.side{border-left:0;border-bottom:1px solid var(--line);order:-1}.side-in{position:static;max-height:none}.side.ins{display:none}}
@media (max-width:860px){
  .ov{grid-template-columns:minmax(0,1fr)}
  .ov>section+section{border-left:0;border-top:1px solid var(--line)}
  .ov>section:nth-child(3){grid-template-columns:minmax(0,1fr);gap:18px}
  .bar{position:static}.bar-in{flex-wrap:wrap;padding:8px 14px}.live thead{top:0}
  .wrap{padding:12px 12px 36px}.ov>section{padding:16px}
  .filters .search{max-width:none;flex-basis:100%}
  .filters .sel{max-width:none;flex:1 1 130px}
  .btn,.seg button,.sel,.search input{min-height:40px}.search svg{top:13px}.search kbd{display:none}
  .seg{overflow-x:auto;max-width:100%}
  .seg.full{width:100%}.seg.full button{flex:1;justify-content:center}
}
@media (max-width:560px){.bar-meta{display:none}.seg button{padding:3px 8px}.filters .seg .mk{display:none}#facets>.seg{width:100%}#facets>.seg button{flex:1 0 auto;justify-content:center}}
@media print{.bar,.filters,.tabs,.side,.opt,.toast{display:none!important}body{background:#fff}.split{display:block}.live thead{position:static}}
"""

_JS = r"""const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const readJson = (id) => JSON.parse(document.getElementById(id).textContent)[0];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (m) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
const f1 = (x) => (Math.round((Number(x) || 0) * 10) / 10).toFixed(1);
const pct = (x) => `${f1(x).replace(/\.0$/, '')}%`;
const store = {
  get(k) { try { return localStorage.getItem(k); } catch (_) { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch (_) { /* storage can be blocked; the page still works */ } },
};
const LANGS = ['en', 'ko', 'ja', 'zh'];
const LANG_NAMES = { en: 'EN', ko: '한국어', ja: '日本語', zh: '简体中文' };
const AXES = ['contract_determinism', 'control_safety', 'observability_recovery', 'harness_modularity', 'maturity_usage'];
const TIERS = [['S', 88], ['A', 76], ['B', 62], ['C', 46], ['D', 0]];
const KINDS = ['daemon-agent', 'loop-agent', 'active-subagent'];
const tierOf = (x) => TIERS.find((r) => x >= r[1])[0];

const UI = readJson('fd-ui');
let lang = 'en';
// {n} inserts a value; {n|agent|agents} inserts the value followed by the singular or plural form.
const fill = (s, v) => s.replace(/\{(\w+)(?:\|([^|}]*)\|([^}]*))?\}/g, (m, k, one, many) => {
  if (!v || !(k in v)) return m;
  return one === undefined ? v[k] : `${v[k]} ${Number(v[k]) === 1 ? one : many}`;
});
const has = (k) => Object.prototype.hasOwnProperty.call(UI, k);
const t = (k, v) => (has(k) ? fill(UI[k][LANGS.indexOf(lang)], v) : String(k));
const label = (prefix, key) => (has(prefix + key) ? t(prefix + key) : String(key ?? ''));
const te = (k, v) => esc(t(k, v));

function pickLang() {
  const qs = new URLSearchParams(location.search).get('lang');
  if (LANGS.includes(qs)) return qs;
  const saved = store.get('fd_lang');
  if (LANGS.includes(saved)) return saved;
  for (const n of navigator.languages || [navigator.language || 'en']) {
    const hit = LANGS.find((l) => n.toLowerCase().startsWith(l));
    if (hit) return hit;
  }
  return 'en';
}
function commitLang(next) {
  lang = LANGS.includes(next) ? next : 'en';
  store.set('fd_lang', lang);
  document.documentElement.lang = lang === 'zh' ? 'zh-CN' : lang;
  try {
    const u = new URL(location.href);
    u.searchParams.set('lang', lang);
    history.replaceState(null, '', u.href);
  } catch (_) { /* some file:// contexts refuse history changes */ }
  document.title = t('title');
  $$('[data-i18n]').forEach((el) => { el.textContent = t(el.dataset.i18n); });
  $$('[data-i18n-aria]').forEach((el) => el.setAttribute('aria-label', t(el.dataset.i18nAria)));
  $$('[data-i18n-ph]').forEach((el) => el.setAttribute('placeholder', t(el.dataset.i18nPh)));
  $$('[data-i18n-title]').forEach((el) => el.setAttribute('title', t(el.dataset.i18nTitle)));
  $$('[data-lang]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.lang === lang)));
}
const isDark = () => document.documentElement.dataset.theme === 'dark';
function paintTheme() {
  const b = $('#theme');
  b.setAttribute('aria-label', t(isDark() ? 'to_light' : 'to_dark'));
  b.innerHTML = (isDark()
    ? '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="3" fill="currentColor"/><path d="M7 .8v1.8M7 11.4v1.8M.8 7h1.8M11.4 7h1.8M2.6 2.6l1.3 1.3M10.1 10.1l1.3 1.3M2.6 11.4l1.3-1.3M10.1 3.9l1.3-1.3" stroke="currentColor" stroke-width="1.4"/></svg>'
    : '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M11.8 8.6A5.4 5.4 0 0 1 5.4 2.2a5.4 5.4 0 1 0 6.4 6.4z" fill="currentColor"/></svg>')
    + `<span class="lbl">${te(isDark() ? 'light' : 'dark')}</span>`;
}
function toggleTheme() {
  document.documentElement.dataset.theme = isDark() ? 'light' : 'dark';
  store.set('fd_theme', document.documentElement.dataset.theme);
  paintTheme();
}

// Kind is always encoded twice: by shape and by colour.
const SHAPES = {
  'daemon-agent': (r) => `M0 ${-r * 1.25}L${r * 1.25} 0L0 ${r * 1.25}L${-r * 1.25} 0Z`,
  'loop-agent': (r) => `M${-r} 0a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0Z`,
  'active-subagent': (r) => `M0 ${-r * 1.2}L${r * 1.2} ${r * 0.9}L${-r * 1.2} ${r * 0.9}Z`,
  'mcp-server': (r) => `M${-r} ${-r}H${r}V${r}H${-r}Z`,
  'hook-mod': (r) => `M${-r} ${-r * 0.35}H${-r * 0.35}V${-r}H${r * 0.35}V${-r * 0.35}H${r}V${r * 0.35}H${r * 0.35}V${r}H${-r * 0.35}V${r * 0.35}H${-r}Z`,
};
const shape = (kind, r) => (SHAPES[kind] || SHAPES['loop-agent'])(r);
const mark = (kind, hollow = false, size = 14) => `<svg class="mk k-${esc(kind)}${hollow ? ' ho' : ''}" width="${size}" height="${size}" viewBox="-7 -7 14 14" aria-hidden="true"><path d="${shape(kind, 4.6)}"/></svg>`;
const tierChip = (x) => `<span class="tier ${esc(x)}">${esc(x)}</span>`;
const ST_ICON = {
  PASS: '<path d="M2 6.4l2.8 2.8L10 3.4" fill="none" stroke="currentColor" stroke-width="2"/>',
  WARN: '<path d="M6 1.2L11.2 10.6H.8z" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="M6 4.6v2.8M6 8.4v1.2" stroke="currentColor" stroke-width="1.5"/>',
  FAIL: '<path d="M2.4 2.4l7.2 7.2M9.6 2.4l-7.2 7.2" stroke="currentColor" stroke-width="2"/>',
};
const stIcon = (s) => `<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">${ST_ICON[s] || ''}</svg>`;
const status = (s) => `<span class="st ${esc(s)}">${stIcon(s)}${esc(label('st_', s))}</span>`;
const strip = (axes) => `<span class="strip" aria-hidden="true">${AXES.map((k, i) => `${i === 4 ? '<i class="gap"></i>' : ''}<i class="${i === 4 ? 'm' : ''}" style="--v:${(axes[k] || 0) * 5}"></i>`).join('')}</span>`;
// Design gaps are coloured as faults. Low maturity is hatched instead: it means unproven, not broken.
function heat(key, v) {
  const r = (v || 0) / 20;
  const cls = key === 'maturity_usage' ? (r < 0.5 ? ' u' : '') : (r >= 0.88 ? '' : r >= 0.7 ? ' h2' : r >= 0.4 ? ' h1' : ' h0');
  return `<span class="heat${cls}">${f1(v)}</span>`;
}
const axisRows = (axes, extra) => `<div class="axes">${AXES.map((k) => `<div class="ax${k === 'maturity_usage' ? ' m' : ''}"><span class="lab">${esc(label('ax_', k))}</span><span class="t" style="--v:${(axes[k] || 0) * 5}"></span><span class="n">${f1(axes[k])}</span>${extra ? extra(k) : ''}</div>`).join('')}</div>`;

// Design (0-80) x maturity (0-20). Tier boundaries are the diagonals where the two add up to 46, 62, 76 and 88.
function scatter(el, list, o) {
  const W = Math.max(280, el.clientWidth);
  const H = o.height || 320;
  const tight = W < 460; // too narrow for the axis name and the tier letters to share a line
  const m = { l: 34, r: 16, t: tight ? 44 : 26, b: 38 };
  const x0 = -3, x1 = 84, y0 = -2.2, y1 = 22.2;
  const X = (v) => m.l + ((v - x0) / (x1 - x0)) * (W - m.l - m.r);
  const Y = (v) => H - m.b - ((v - y0) / (y1 - y0)) * (H - m.t - m.b);
  let s = '';
  for (let x = 0; x <= 80; x += 2) if (x % 10) s += `<path class="g2" d="M${X(x)} ${Y(0)}V${Y(20)}"/>`;
  for (let y = 0; y <= 20; y += 1) if (y % 5) s += `<path class="g2" d="M${X(0)} ${Y(y)}H${X(80)}"/>`;
  for (let x = 0; x <= 80; x += 10) s += `<path class="g1" d="M${X(x)} ${Y(0)}V${Y(20)}"/>`;
  for (let y = 0; y <= 20; y += 5) s += `<path class="g1" d="M${X(0)} ${Y(y)}H${X(80)}"/><text x="${m.l - 8}" y="${Y(y) + 4}" text-anchor="end">${y}</text>`;
  for (let x = 0; x <= 80; x += 20) s += `<text x="${X(x)}" y="${H - m.b + 18}" text-anchor="middle">${x}</text>`;
  for (const T of [46, 62, 76, 88]) {
    const yEnd = Math.max(0, T - 80);
    s += `<path class="iso" d="M${X(T - 20)} ${Y(20)}L${X(T - yEnd)} ${Y(yEnd)}"/>`;
  }
  [['D', 13], ['C', 34], ['B', 49], ['A', 62], ['S', 74]].forEach(([g, x]) => { s += `<text class="zone" x="${X(x)}" y="${m.t - 9}" text-anchor="middle">${g}</text>`; });
  s += `<text x="${X(80)}" y="${H - 4}" text-anchor="end">${esc(o.xLabel)}</text><text x="${X(0) - 26}" y="${tight ? 12 : m.t - 10}" text-anchor="start">${esc(o.yLabel)}</text>`;
  // Scores are coarse, so many agents share a position. Each one takes the free spot nearest its true score.
  const placed = [];
  const gap = 12;
  const spot = (x, y) => {
    for (let ring = 0; ring < 14; ring += 1) {
      const n = ring ? ring * 6 : 1;
      for (let j = 0; j < n; j += 1) {
        const ang = (2 * Math.PI * j) / n;
        const px = x + ring * gap * Math.cos(ang), py = y + ring * gap * Math.sin(ang);
        if (px < m.l + 2 || px > W - 8 || py < m.t + 4 || py > H - m.b + 5) continue;
        if (placed.every((q) => (q[0] - px) ** 2 + (q[1] - py) ** 2 >= (gap - 0.5) ** 2)) return [px, py];
      }
    }
    return [x, y];
  };
  const pts = [...list].sort((p, q) => p.design - q.design || p.maturity - q.maturity || p.i - q.i).map((a) => {
    const p = spot(X(a.design), Y(a.maturity));
    placed.push(p);
    const cls = `pt k-${a.kind}${a.warnings.length ? ' ho' : ''}${o.visible(a) ? '' : ' off'}${o.selected === a.i ? ' sel' : ''}`;
    return `<g class="${cls}" data-pt="${a.i}" transform="translate(${p[0].toFixed(1)} ${p[1].toFixed(1)})"><circle class="ring" r="8"/><path class="s" d="${shape(a.kind, 4.4)}"/></g>`;
  }).join('');
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="${esc(o.aria)}">${s}${pts}</svg>`;
}
function radar(axes, avg) {
  const cx = 110, cy = 92, R = 62;
  const at = (i, r) => { const a = -Math.PI / 2 + (2 * Math.PI * i) / 5; return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; };
  const poly = (f) => AXES.map((k, i) => at(i, R * f(k, i)).map((v) => v.toFixed(1)).join(',')).join(' ');
  const grid = [0.25, 0.5, 0.75, 1].map((g) => `<polygon class="ring" points="${poly(() => g)}"/>`).join('')
    + AXES.map((k, i) => { const p = at(i, R); return `<path class="ring" d="M${cx} ${cy}L${p[0].toFixed(1)} ${p[1].toFixed(1)}"/>`; }).join('');
  const names = AXES.map((k, i) => {
    const p = at(i, R + 13);
    return `<text x="${p[0].toFixed(1)}" y="${(p[1] + (i === 0 ? -1 : i === 2 || i === 3 ? 9 : 4)).toFixed(1)}" text-anchor="${i === 0 ? 'middle' : i < 3 ? (i === 2 ? 'middle' : 'start') : (i === 3 ? 'middle' : 'end')}">${esc(label('axs_', k))}</text>`;
  }).join('');
  const clamp = (v) => Math.max(0.02, Math.min(1, (v || 0) / 20));
  return `<svg class="radar" viewBox="-22 0 264 182" width="100%" style="max-width:290px" aria-hidden="true">${grid}${avg ? `<polygon class="avg" points="${poly((k) => clamp(avg[k]))}"/>` : ''}<polygon class="me" points="${poly((k) => clamp(axes[k]))}"/>${names}</svg>`;
}

let tipEl;
function tip(html, e) {
  if (!tipEl) { tipEl = document.createElement('div'); tipEl.className = 'tip'; document.body.append(tipEl); }
  if (!html) { tipEl.hidden = true; return; }
  tipEl.hidden = false;
  tipEl.innerHTML = html;
  const r = tipEl.getBoundingClientRect();
  tipEl.style.left = `${Math.max(8, Math.min(innerWidth - r.width - 8, e.clientX + 14))}px`;
  tipEl.style.top = `${e.clientY + r.height + 24 > innerHeight ? e.clientY - r.height - 12 : e.clientY + 16}px`;
}
const agentTip = (a) => `<b>${esc(a.name)} · ${f1(a.score)} ${esc(a.tier)}</b>${esc(label('ks_', a.kind))} · ${esc(label('a_', a.arch))}<br>${te('design')} ${f1(a.design)}/80 · ${te('maturity')} ${f1(a.maturity)}/20`;
let toastTimer;
function toast(msg) {
  const el = $('#toast');
  ($('dialog[open]') || document.body).append(el); // a modal dialog covers everything outside it
  el.textContent = msg;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 2400);
}
async function copyText(text) {
  let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; } catch (_) {
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.style.cssText = 'position:fixed;opacity:0';
    ($('dialog[open]') || document.body).append(ta);
    ta.select();
    try { ok = document.execCommand('copy'); } catch (_e) { ok = false; }
    ta.remove();
  }
  toast(t(ok ? 'copied' : 'copy_fail'));
  return ok;
}
// Re-rendering replaces nodes, so put keyboard focus back on the control that had it.
function keepFocus(fn) {
  const a = document.activeElement;
  const key = a && a.dataset ? a.dataset.fk : null;
  fn();
  if (key && !(document.activeElement && document.activeElement.dataset && document.activeElement.dataset.fk === key)) {
    const el = document.querySelector(`[data-fk="${CSS.escape(key)}"]`);
    if (el) el.focus({ preventScroll: true });
  }
}

const D = readJson('audit-data');
const FACTS = readJson('fd-facts');
const PATTERNS = FACTS.patterns.map((p) => [new RegExp(p[0]), p[1], p[2], p[3]]);
const trIdx = () => ({ en: 0, ja: 1, zh: 2 }[lang]);
const S = { tab: 'live', q: '', kind: '', infra: '', tier: '', machine: '', arch: '', status: '', warn: false, sort: 'impact', dir: -1, sel: null, scope: 'design', group: 'check', plan: new Set(), open: new Set(), minTo: '' };
const LIVE = D.live;
const W_SUM = LIVE.reduce((n, a) => n + a.w, 0) || 1;
const RX = new Map();
LIVE.forEach((a) => a.rx.forEach((r) => RX.set(`${a.i}:${r.c}`, { a, r, id: `${a.i}:${r.c}`, impact: (r.gain * a.w) / W_SUM, proof: r.axis === 'maturity_usage' })));
const rxOf = (a) => a.rx.map((r) => RX.get(`${a.i}:${r.c}`));
LIVE.forEach((a) => { a.impact = rxOf(a).reduce((n, x) => n + x.impact, 0); });
const wide = matchMedia('(min-width:1100px)');
const TABS = ['live', 'repair', 'drafts', 'infra', 'dist'];

// Scorer, miner and NDA output is deterministic Korean. Anything a user wrote (names, roles) passes through untouched.
function fact(text) {
  const s = String(text ?? '');
  const st = s.match(/^상태: (.+)$/);
  if (st) return `${t('c_status')}: ${label('s_', st[1])}`;
  if (lang === 'ko') return FACTS.ko[s] || s;
  const i = trIdx();
  if (Object.prototype.hasOwnProperty.call(FACTS.exact, s)) return FACTS.exact[s][i];
  if (s.includes(' · ')) return s.split(' · ').map(fact).join(' · ');
  for (const p of PATTERNS) { const m = s.match(p[0]); if (m) return p[1 + i].replace(/\$(\d)/g, (_, n) => m[n]); }
  const link = s.match(/^연결: (.+)$/);
  if (link) return `${t('an_tools')}: ${link[1].split(', ').map(fact).join(', ')}`;
  return s;
}
const action = (c) => (FACTS.actions[c] ? FACTS.actions[c][LANGS.indexOf(lang)] : null);
const rxTitle = (r) => (action(r.c) ? action(r.c)[0] : r.title);
function snippet(r) {
  const raw = D.snips[r.snip] || '';
  if (lang === 'ko') return raw;
  const i = trIdx();
  return raw.split('\n').map((line) => {
    if (FACTS.snips[line]) return FACTS.snips[line][i];
    const m = line.match(/^(#{1,2} )(.+)$/);
    if (!m) return line;
    const lint = m[2].endsWith(FACTS.lint[0]);
    const head = lint ? m[2].slice(0, -FACTS.lint[0].length) : m[2];
    const c = FACTS.titles[head];
    return c ? m[1] + FACTS.actions[c][LANGS.indexOf(lang)][0] + (lint ? FACTS.lint[1 + i] : '') : line;
  }).join('\n');
}
function prompt(a, r) {
  if (lang === 'ko') return r.prompt;
  const act = action(r.c) || [r.title, ''];
  return fill(FACTS.prompt[trIdx()], { repo: a.repo, kind: a.kind, name: a.name, path: r.path, label: fact(r.label), id: r.c, st: r.st, detail: fact(r.detail), instr: act[1] });
}

// ---- filtering ----
const hayCache = new Map();
function hay(o, kind) {
  const k = `${lang}:${kind}:${o.i}`;
  if (!hayCache.has(k)) {
    const parts = [o.name, o.repo, o.path, o.machine, o.kind, label('k_', o.kind), o.role && fact(o.role), o.reason && fact(o.reason), o.status && label('s_', o.status), o.status];
    if (kind === 'live') {
      const an = o.anatomy;
      parts.push(o.arch, label('a_', o.arch), fact(an.trigger), fact(an.engine), fact(an.contract), an.trigger, an.engine, an.contract, ...an.tools.map(fact), ...an.tools, ...o.warnings.map(fact), ...o.warnings, ...o.rx.map(rxTitle), ...o.rx.map((r) => r.c));
    }
    hayCache.set(k, parts.filter(Boolean).join('\n').toLowerCase());
  }
  return hayCache.get(k);
}
const hits = (o, kind) => !S.q || S.q.toLowerCase().split(/\s+/).filter(Boolean).every((w) => hay(o, kind).includes(w));
function passLive(a, skip) {
  return hits(a, 'live')
    && (skip === 'kind' || !S.kind || a.kind === S.kind)
    && (skip === 'tier' || !S.tier || a.tier === S.tier)
    && (skip === 'machine' || !S.machine || a.machine === S.machine)
    && (skip === 'arch' || !S.arch || a.arch === S.arch)
    && (skip === 'status' || !S.status || a.status === S.status)
    && (skip === 'warn' || !S.warn || a.warnings.length > 0);
}
const passDraft = (d, skip) => hits(d, 'draft') && (skip === 'machine' || !S.machine || d.machine === S.machine);
const passInfra = (x, skip) => hits(x, 'infra') && (skip === 'machine' || !S.machine || x.machine === S.machine) && (skip === 'infra' || !S.infra || x.kind === S.infra);
const isLiveTab = () => S.tab === 'live' || S.tab === 'repair';
const anyFilter = () => !!(S.q || S.machine || (isLiveTab() && (S.kind || S.tier || S.arch || S.status || S.warn)) || (S.tab === 'infra' && S.infra));

// ---- plan projection ----
function project(ids) {
  const add = {};
  let sum = 0;
  ids.forEach((id) => { const x = RX.get(id); if (x) { sum += x.impact; add[x.r.axis] = (add[x.r.axis] || 0) + x.impact; } });
  return { score: Math.min(100, Math.round((D.score + sum) * 10) / 10), add };
}
const nextTier = (x) => [...TIERS].reverse().find((r) => r[1] > x);

// ---- overview ----
function renderOverview() {
  const ax = D.axes;
  const none = !LIVE.length;
  $('#meta').textContent = t('meta', { d: D.date });
  $('#meta2').textContent = t('meta', { d: D.date });
  $('#score').innerHTML = `<h2>${te('h_score')}</h2>
    <div class="big"><span class="n">${f1(D.score)}</span><span class="of">/ 100</span>${tierChip(D.tier)}</div>
    ${none ? '' : `<p class="rank">${te('rank', { o: pct(D.rel.overall), a: pct(D.rel.arch), p: label('a_', D.primary) })}<small>${te(D.rel.seed ? 'bench_seed' : 'bench_live', { v: D.rel.version, n: D.rel.n })}</small></p>`}
    <div class="comp"><div class="comp-bar" role="img" aria-label="${te('design')} ${f1(D.design)}/80, ${te('maturity')} ${f1(D.maturity)}/20, ${te('bonus')} +${f1(D.bonus)}"><i class="d" style="width:${D.design}%"></i><i class="m" style="width:${D.maturity}%"></i><i class="b" style="width:${D.bonus}%"></i></div>
    <p class="comp-key"><span><i style="background:var(--acc)"></i>${te('design')} <b class="n">${f1(D.design)}</b><span class="dim">/80</span></span><span><i style="background:var(--ink3)"></i>${te('maturity')} <b class="n">${f1(D.maturity)}</b><span class="dim">/20</span></span>${D.bonus ? `<span><i class="b" style="background:repeating-linear-gradient(135deg,var(--acc) 0 2px,transparent 2px 5px)"></i>${te('bonus')} <b class="n">+${f1(D.bonus)}</b></span>` : ''}</p></div>
    ${axisRows(ax)}`;
  const best = AXES.reduce((m, k) => (ax[k] > ax[m] ? k : m), AXES[0]);
  const worst = AXES.reduce((m, k) => (ax[k] < ax[m] ? k : m), AXES[0]);
  const c = D.counts;
  const bold = (k) => `<b>${esc(label('ax_', k))} (${f1(ax[k])}/20)</b>`;
  $('#note').innerHTML = none ? `<p>${te('note_none')}</p>` : `<p>${te('note_1', { live: c.live, d: c.daemon, l: c.loop, s: c.sub, dr: c.drafts, i: c.infra })}</p>
    <p>${fill(esc(t('note_2')), { b: bold(best), w: bold(worst) })}</p>${worst === 'maturity_usage' ? `<p>${te('note_proof')}</p>` : ''}`;
  const tops = patterns(LIVE, 'design').slice(0, 4);
  $('#top').innerHTML = `<h2>${te('h_top')}</h2>${tops.length ? `<ol>${tops.map((p) => `<li><button type="button" data-act="goto-rx" data-c="${esc(p.c)}" data-fk="top-${esc(p.c)}"><span class="ti">${esc(rxTitle(p.items[0].r))}</span><span class="me">${esc(label('ax_', p.axis))} · ${te('top_meta', { n: p.items.length })}</span><span class="ga n">${te('fleet_pts', { x: p.impact.toFixed(2) })}</span></button></li>`).join('')}</ol>` : `<p class="note">${te('top_none')}</p>`}`;
}
function renderMap() {
  $('#legend').innerHTML = KINDS.map((k) => `<span>${mark(k)}${esc(label('ks_', k))}</span>`).join('');
  scatter($('#map'), LIVE, { height: innerWidth > 1340 ? 418 : innerWidth > 860 ? 380 : 320, visible: (a) => passLive(a), selected: S.sel, xLabel: t('map_x'), yLabel: t('map_y'), aria: t('map_aria', { n: LIVE.length }) });
}

// ---- tabs and filters ----
function renderTabs() {
  const on = !!(S.q || S.machine);
  const live = LIVE.filter((a) => passLive(a));
  const n = {
    live: [live.length, LIVE.length],
    repair: [live.reduce((k, a) => k + a.rx.length, 0), RX.size],
    drafts: [D.drafts.filter((d) => passDraft(d)).length, D.drafts.length],
    infra: [D.infra.filter((d) => passInfra(d)).length, D.infra.length],
  };
  const p = project(S.plan);
  $('#tabs').innerHTML = TABS.map((k) => `<button class="tab" role="tab" type="button" id="tab-${k}" aria-controls="stage" aria-selected="${S.tab === k}" tabindex="${S.tab === k ? 0 : -1}" data-act="tab" data-v="${k}" data-fk="tab-${k}">${te(`tab_${k}`)}${n[k] ? `<span class="n">${(on || n[k][0] !== n[k][1]) ? `${n[k][0]}/${n[k][1]}` : n[k][1]}</span>` : ''}</button>`).join('');
  $('#chip').innerHTML = S.plan.size && S.tab !== 'repair' ? `<button class="btn" type="button" data-act="tab" data-v="repair" data-fk="chip">${te('plan_chip', { n: S.plan.size, a: f1(D.score), b: f1(p.score) })}</button>` : '';
}
const segHtml = (act, cur, opts, aria, cls = '') => `<div class="seg ${cls}" role="group" aria-label="${esc(aria)}">${opts.map(([v, txt, n, ic]) => `<button type="button" data-act="${act}" data-v="${esc(v)}" data-fk="${act}-${esc(v)}" aria-pressed="${cur === v}">${ic || ''}${esc(txt)}${n === undefined ? '' : `<span class="ct">${n}</span>`}</button>`).join('')}</div>`;
function selHtml(key, anyKey, values, nameOf, count) {
  if (values.length < 2 && !S[key]) return '';
  return `<select class="sel${S[key] ? ' on' : ''}" data-sel="${key}" data-fk="sel-${key}" aria-label="${te(`f_${key}`)}"><option value="">${te(anyKey)}</option>${values.map((v) => `<option value="${esc(v)}"${S[key] === v ? ' selected' : ''}>${esc(nameOf(v))} (${count(v)})</option>`).join('')}</select>`;
}
// Names repeat across projects, so the link key falls back to project/name.
const linkKey = (a) => (LIVE.filter((x) => x.name === a.name).length > 1 ? `${a.repo}/${a.name}` : a.name);
const uniq = (list) => [...new Set(list)].filter(Boolean).sort();
function renderFilters() {
  const el = $('#facets');
  $('#filters').hidden = S.tab === 'dist';
  let h = '';
  if (isLiveTab()) {
    const cnt = (key, field) => (v) => LIVE.filter((a) => passLive(a, key) && a[field] === v).length;
    h += segHtml('kind', S.kind, [['', t('all'), LIVE.filter((a) => passLive(a, 'kind')).length], ...KINDS.map((k) => [k, label('ks_', k), cnt('kind', 'kind')(k), mark(k)])], t('f_kind'));
    h += selHtml('tier', 'any_tier', TIERS.map((x) => x[0]).filter((x) => LIVE.some((a) => a.tier === x)), (v) => t('tier', { t: v }), cnt('tier', 'tier'));
    h += selHtml('arch', 'any_arch', uniq(LIVE.map((a) => a.arch)), (v) => label('a_', v), cnt('arch', 'arch'));
    h += selHtml('status', 'any_status', uniq(LIVE.map((a) => a.status)), (v) => label('s_', v), cnt('status', 'status'));
    h += selHtml('machine', 'any_machine', uniq(LIVE.map((a) => a.machine)), (v) => v, cnt('machine', 'machine'));
    h += `<button class="btn" type="button" data-act="warn" data-fk="warn" aria-pressed="${S.warn}"${S.warn ? ' style="border-color:var(--acc);color:var(--acc)"' : ''}>${te('f_warn')} <span class="dim">${LIVE.filter((a) => passLive(a, 'warn') && a.warnings.length).length}</span></button>`;
  } else if (S.tab === 'drafts') {
    h += selHtml('machine', 'any_machine', uniq(D.drafts.map((a) => a.machine)), (v) => v, (v) => D.drafts.filter((d) => passDraft(d, 'machine') && d.machine === v).length);
  } else if (S.tab === 'infra') {
    const n = (k) => D.infra.filter((x) => passInfra(x, 'infra') && (!k || x.kind === k)).length;
    h += segHtml('infra', S.infra, [['', t('all'), n('')], ...['mcp-server', 'hook-mod'].map((k) => [k, label('ks_', k), n(k), mark(k)])], t('f_kind'));
    h += selHtml('machine', 'any_machine', uniq(D.infra.map((a) => a.machine)), (v) => v, (v) => D.infra.filter((d) => passInfra(d, 'machine') && d.machine === v).length);
  }
  if (anyFilter()) h += `<button class="btn quiet" type="button" data-act="reset" data-fk="reset">${te('reset')}</button>`;
  el.innerHTML = h;
}
const empty = (key, key0, total) => `<div class="empty"><p>${te(total ? key : key0)}</p>${total && anyFilter() ? `<button class="btn" type="button" data-act="reset" data-fk="reset2">${te('reset')}</button>` : ''}</div>`;

// ---- live table ----
const SORTS = {
  name: (a) => a.name.toLowerCase(), score: (a) => a.score, status: (a) => label('s_', a.status), warn: (a) => a.warnings.length, impact: (a) => a.recover,
};
AXES.forEach((k) => { SORTS[k] = (a) => a.axes[k] || 0; });
function liveRows() {
  const f = SORTS[S.sort] || SORTS.impact;
  return LIVE.filter((a) => passLive(a)).sort((a, b) => {
    const x = f(a), y = f(b);
    const c = typeof x === 'string' ? x.localeCompare(y, lang, { numeric: true }) : x - y;
    return (c * S.dir) || (a.score - b.score) || (a.i - b.i);
  });
}
function renderLive() {
  const rows = liveRows();
  if (!rows.length) return empty('empty_live', 'empty_live0', LIVE.length);
  const th = (key, txt, cls, title) => `<th scope="col" class="${cls}"${S.sort === key ? ` aria-sort="${S.dir > 0 ? 'ascending' : 'descending'}"` : ''}><button class="srt" type="button" data-act="sort" data-v="${key}" data-fk="sort-${key}" title="${esc(title || t('sort_by', { c: txt }))}">${esc(txt)}</button></th>`;
  return `<table class="live"><colgroup><col class="w-name"><col class="w-sc">${AXES.map(() => '<col class="w-ax col-ax">').join('')}<col class="w-st col-st"><col class="w-wn col-wn"><col class="w-rc col-rc"></colgroup>
    <thead><tr><th colspan="2"></th><th colspan="4" class="col-ax"><span class="grp">${te('design')} 80</span></th><th class="col-ax"><span class="grp">20</span></th><th class="col-st"></th><th class="col-wn"></th><th class="col-rc"></th></tr>
    <tr>${th('name', t('c_agent'), '')}${th('score', t('c_score'), 'r')}${AXES.map((k) => th(k, label('axs_', k), 'c col-ax', label('ax_', k))).join('')}${th('status', t('c_status'), 'col-st')}${th('warn', t('c_warn'), 'r col-wn')}${th('impact', t('c_rec'), 'r col-rc', t('c_rec_tip'))}</tr></thead>
    <tbody>${rows.map((a) => `<tr data-row="${a.i}" class="${S.sel === a.i ? 'on' : ''}"><td><button class="who" type="button" data-act="pick" data-v="${a.i}" data-fk="row-${a.i}" aria-pressed="${S.sel === a.i}">${mark(a.kind, a.warnings.length > 0)}<span style="min-width:0"><b>${esc(a.name)}</b><small>${esc(a.repo)} · ${esc(a.machine)}</small>${strip(a.axes)}</span></button></td>
      <td class="r"><span class="sct"><span class="n sc">${f1(a.score)}</span>${tierChip(a.tier)}</span></td>${AXES.map((k) => `<td class="col-ax">${heat(k, a.axes[k])}</td>`).join('')}
      <td class="col-st"><span style="padding-left:4px;font-size:13px">${esc(label('s_', a.status))}</span></td><td class="r col-wn">${a.warnings.length ? `<span class="wn">${stIcon('WARN')}${a.warnings.length}</span>` : '<span class="dim">0</span>'}</td><td class="r col-rc">${a.recover ? `<span class="n gain">+${f1(a.recover)}</span>` : '<span class="dim">0</span>'}</td></tr>`).join('')}</tbody></table>`;
}

// ---- inspector ----
// Each check is pinned to the part of the agent it examines, so the anatomy shows where a fault sits.
const PART = {
  trigger: ['live_running', 'log_freshness', 'spawn_proof', 'activity', 'file_commits'],
  engine: ['execution_bounds', 'bounds_budget', 'bounds_rules', 'implementation_depth', 'spec_depth', 'role_clarity', 'error_recovery', 'error_handling', 'observability', 'log_health', 'config_structure'],
  tools: ['sandbox_isolation', 'safety_guardrails', 'model_tools', 'secret_hygiene', 'anatomy_clarity'],
  contract: ['io_contract', 'schema_contract', 'verification', 'unit_test', 'repo_docs'],
};
function rxCard(x, withAgent) {
  const { a, r, id } = x;
  const key = `${withAgent ? 'p' : 'i'}:${id}`;
  return `<div class="rx${S.plan.has(id) ? ' on' : ''}"><div class="rx-h"><input type="checkbox" data-plan="${id}" data-fk="${key}" id="${key}"${S.plan.has(id) ? ' checked' : ''}><label class="ti" for="${key}">${esc(rxTitle(r))}</label><span class="ga n">+${f1(r.gain)}</span>
    <span class="de">${status(r.st)}<span>${esc(label('ax_', r.axis))}</span><span>${esc(fact(r.detail))}</span></span></div>
    <details data-open="${key}"${S.open.has(key) ? ' open' : ''}><summary class="tw">${te('rx_patch')}</summary><div class="bd">${action(r.c) ? `<p>${esc(action(r.c)[1])}</p>` : ''}<pre tabindex="0">${esc(snippet(r))}</pre><div class="acts"><button class="btn" type="button" data-act="cp-patch" data-v="${id}" data-fk="cpa-${key}">${te('copy_patch')}</button><button class="btn" type="button" data-act="cp-prompt" data-v="${id}" data-fk="cpr-${key}">${te('copy_prompt')}</button></div></div></details></div>`;
}
function inspector(a) {
  const an = a.anatomy;
  const val = { trigger: esc(fact(an.trigger) || '-'), engine: esc(fact(an.engine) || '-'), tools: an.tools.length ? an.tools.map((x) => esc(fact(x))).join(', ') : te('an_notools'), contract: esc(fact(an.contract) || '-') };
  const flow = Object.keys(PART).map((p) => {
    const cs = a.checks.filter((c) => PART[p].includes(c.id) && c.st !== 'N/A');
    const bad = cs.filter((c) => c.st !== 'PASS').sort((m, n) => (m.st === 'FAIL' ? 0 : 1) - (n.st === 'FAIL' ? 0 : 1));
    const worst = bad.length ? bad[0].st : 'PASS';
    return `<li><span class="nd ${worst}">${stIcon(worst)}</span><div><div class="fl">${te(`an_${p}`)}</div><div class="fv">${val[p]}</div><div class="fx">${bad.map((c) => `<span class="${c.st}">${stIcon(c.st)}<span>${esc(fact(c.label))} <span class="dim">${esc(fact(c.detail))}</span></span></span>`).join('') || (cs.length ? `<span class="ok">${te('an_ok', { n: cs.length })}</span>` : '')}</div></div></li>`;
  }).join('');
  const rx = rxOf(a);
  return `<div class="ins-h"><div class="row">${mark(a.kind, a.warnings.length > 0, 16)}<h3 id="ins-title">${esc(a.name)}</h3><span class="n">${f1(a.score)}</span>${tierChip(a.tier)}<button class="x" type="button" data-act="close" aria-label="${te('close')}"><svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M2 2l10 10M12 2L2 12" stroke="currentColor" stroke-width="2"/></svg></button></div>
    <p class="ins-meta">${esc(label('k_', a.kind))} · ${esc(label('a_', a.arch))} · ${esc(label('s_', a.status))}<br>${esc(a.repo)} · ${esc(a.machine)}${a.path ? `<br><span class="mono">${esc(a.path)}</span>` : ''}</p></div>
    <div class="ins-b">
    ${a.role ? `<p class="role">${esc(fact(a.role))}</p>` : ''}
    <section><h4>${te('ins_axes')}<span class="dim">${a.top === null ? '' : te('ins_rank', { p: pct(a.top) })}</span></h4><div class="ins-ax">${radar(a.axes, D.avg)}${axisRows(a.axes, (k) => { const d = Math.round(((a.axes[k] || 0) - (D.avg[k] || 0)) * 10) / 10; return `<span class="df${d < 0 ? ' neg' : ''}">${d > 0 ? '+' : d < 0 ? '−' : '±'}${f1(Math.abs(d))}</span>`; })}</div><p class="dim" style="font-size:12.5px;margin-top:8px">${te('vs_fleet')}</p></section>
    <section><h4>${te('ins_anatomy')}</h4><ol class="flow">${flow}</ol></section>
    <section><h4>${te('ins_warn')}<span class="dim">${a.warnings.length || ''}</span></h4>${a.warnings.length ? `<ul class="warns">${a.warnings.map((w) => `<li>${stIcon('WARN')}<span>${esc(fact(w))}</span></li>`).join('')}</ul>` : `<p class="dim">${te('ins_warn0')}</p>`}</section>
    <section><h4>${te('ins_rx')}<span class="dim">${rx.length || ''}</span></h4>${rx.length ? `<p style="font-size:13px;margin-bottom:9px;color:var(--ink2)">${te('ins_proj', { a: f1(a.score), b: f1(a.projected), t: a.ptier })}</p>${rx.map((x) => rxCard(x)).join('')}` : `<p class="dim">${te('ins_rx0')}</p>`}</section>
    <section><h4>${te('ins_checks')}</h4>${AXES.map((k) => { const cs = a.checks.filter((c) => c.axis === k); return cs.length ? `<div class="ck-g"><p><span>${esc(label('ax_', k))}</span><span class="n">${f1(a.axes[k])} / 20</span></p>${cs.map((c) => `<div class="ck ${c.st === 'N/A' ? '' : c.st}">${stIcon(c.st)}<span><span class="sr">${esc(label('st_', c.st))}: </span>${esc(fact(c.label))}<small>${esc(fact(c.detail))}</small></span><span class="pt n">${f1(c.got)} / ${f1(c.max)}</span></div>`).join('')}</div>` : ''; }).join('')}</section>
    <section><h4>${te('ins_facts')}</h4><dl class="facts"><div><dt>${te('ev_lines')}</dt><dd>${a.lines}</dd></div><div><dt>${te('ev_commits')}</dt><dd>${a.commits}</dd></div><div><dt>${te('ev_commits30')}</dt><dd>${a.commits30}</dd></div><div><dt>${te('ev_spawns')}</dt><dd>${a.spawns}</dd></div><div><dt>${te('ev_test')}</dt><dd>${te(a.test ? 'yes' : 'no')}</dd></div></dl></section></div>`;
}

// ---- repairs ----
function patterns(list, scope) {
  const m = new Map();
  list.forEach((a) => rxOf(a).forEach((x) => {
    if ((scope === 'proof') !== x.proof) return;
    const k = `${x.r.c}|${x.r.axis}`;
    if (!m.has(k)) m.set(k, { c: x.r.c, axis: x.r.axis, items: [], impact: 0 });
    const p = m.get(k);
    p.items.push(x);
    p.impact += x.impact;
  }));
  const out = [...m.values()].sort((a, b) => b.impact - a.impact || a.c.localeCompare(b.c));
  out.forEach((p) => p.items.sort((a, b) => b.impact - a.impact || a.a.i - b.a.i));
  return out;
}
const triState = (ids) => { const n = ids.filter((i) => S.plan.has(i)).length; return n === 0 ? '' : n === ids.length ? 'all' : 'some'; };
function patRow(key, ids, title, meta, impact, max, body) {
  const st = triState(ids);
  return `<div class="pat"><div class="ph"><input type="checkbox" data-bulk="${esc(key)}" data-fk="b-${esc(key)}" aria-label="${te('rx_select', { x: title })}"${st === 'all' ? ' checked' : ''}${st === 'some' ? ' data-some' : ''}><details data-open="${esc(key)}"${S.open.has(key) ? ' open' : ''}><summary data-fk="s-${esc(key)}"><span class="ti">${esc(title)}</span><span class="de">${meta}</span><span class="br"><i style="width:${max ? (impact / max) * 100 : 0}%"></i></span><span class="ga n">+${impact.toFixed(2)}</span></summary>${S.open.has(key) ? `<div class="in">${body()}</div>` : ''}</details></div></div>`;
}
let bulk = new Map();
function renderRepair() {
  const list = LIVE.filter((a) => passLive(a));
  const count = (scope) => list.reduce((n, a) => n + rxOf(a).filter((x) => (scope === 'proof') === x.proof).length, 0);
  bulk = new Map();
  let rows = '';
  if (S.group === 'check') {
    const ps = patterns(list, S.scope);
    const max = ps.length ? ps[0].impact : 0;
    rows = ps.map((p) => {
      const key = `c:${p.c}:${p.axis}`;
      const ids = p.items.map((x) => x.id);
      bulk.set(key, ids);
      const fails = p.items.filter((x) => x.r.st === 'FAIL').length;
      return patRow(key, ids, rxTitle(p.items[0].r), `${esc(label('ax_', p.axis))} · ${te('agents_n', { n: p.items.length })} · ${te('rx_counts', { f: fails, w: p.items.length - fails })}`, p.impact, max, () => {
        const snips = new Map();
        p.items.forEach((x) => { if (!snips.has(x.r.snip)) snips.set(x.r.snip, x); });
        return `${action(p.c) ? `<p>${esc(action(p.c)[1])}</p>` : ''}${[...snips.values()].map((x) => `<div><p class="legend" style="margin-bottom:5px"><span>${mark(x.a.kind)}${esc(label('ks_', x.a.kind))}</span></p><pre tabindex="0">${esc(snippet(x.r))}</pre><div class="acts" style="margin-top:7px"><button class="btn" type="button" data-act="cp-patch" data-v="${x.id}" data-fk="cpp-${x.id}">${te('copy_patch')}</button></div></div>`).join('')}
          <div><p style="font-weight:650;margin-bottom:4px">${te('affected')}</p><ul class="aff">${p.items.map((x) => `<li><input type="checkbox" data-plan="${x.id}" data-fk="a-${x.id}" aria-label="${te('rx_select', { x: x.a.name })}"${S.plan.has(x.id) ? ' checked' : ''}><button type="button" data-act="open-agent" data-v="${x.a.i}" data-fk="o-${x.id}" aria-label="${te('open_agent', { x: x.a.name })}">${mark(x.a.kind)}<span>${esc(x.a.name)}</span></button>${status(x.r.st)}<span class="n gain">+${f1(x.r.gain)}</span></li>`).join('')}</ul></div>`;
      });
    }).join('');
  } else {
    const ags = list.map((a) => ({ a, xs: rxOf(a).filter((x) => (S.scope === 'proof') === x.proof) })).filter((o) => o.xs.length);
    ags.forEach((o) => { o.impact = o.xs.reduce((n, x) => n + x.impact, 0); });
    ags.sort((m, n) => n.impact - m.impact || m.a.i - n.a.i);
    const max = ags.length ? ags[0].impact : 0;
    rows = ags.map((o) => {
      const key = `g:${o.a.i}`;
      const ids = o.xs.map((x) => x.id);
      const after = Math.min(100, o.a.score + o.xs.reduce((n, x) => n + x.r.gain, 0));
      bulk.set(key, ids);
      return patRow(key, ids, o.a.name, `${esc(label('ks_', o.a.kind))} · ${esc(o.a.repo)} · ${te('items_n', { n: o.xs.length })} · ${f1(o.a.score)} ${esc(o.a.tier)} → ${f1(after)} ${tierOf(after)}`, o.impact, max, () => `<div>${o.xs.map((x) => rxCard(x, true)).join('')}</div><div class="acts"><button class="btn" type="button" data-act="open-agent" data-v="${o.a.i}" data-fk="oa-${o.a.i}">${te('open_agent', { x: o.a.name })}</button></div>`);
    }).join('');
  }
  return `<div class="sub">${segHtml('scope', S.scope, [['design', t('rx_scope_design'), count('design')], ['proof', t('rx_scope_proof'), count('proof')]], t('rx_scope_aria'))}${segHtml('group', S.group, [['check', t('rx_by_check')], ['agent', t('rx_by_agent')]], t('rx_group_aria'))}<p>${te(S.scope === 'proof' ? 'rx_lead_proof' : 'rx_lead_design')}</p></div>${rows || empty('empty_rx', 'empty_rx0', RX.size)}`;
}
function planPanel() {
  const p = project(S.plan);
  const nt = nextTier(p.score);
  const items = [...S.plan].map((id) => RX.get(id)).filter(Boolean).sort((a, b) => b.impact - a.impact);
  const agents = new Set(items.map((x) => x.a.i)).size;
  return `<div class="plan"><h2>${te('plan_h')}</h2>
    <div class="pv"><div><small>${te('plan_now')}</small><span class="n">${f1(D.score)}</span></div><span class="ar" aria-hidden="true"></span><div><small>${te('plan_after')}</small><span style="display:flex;align-items:center;gap:9px"><span class="n${S.plan.size ? ' up' : ''}" id="plan-score">${f1(p.score)}</span>${tierChip(tierOf(p.score))}</span></div></div>
    <div class="tt" aria-hidden="true"><div class="b"><i style="width:${D.score}%"></i><u style="left:${D.score}%;width:${Math.max(0, p.score - D.score)}%"></u></div>${TIERS.slice(0, 4).map(([g, v]) => `<span class="th" style="left:${v}%"><span>${g}</span></span>`).join('')}</div>
    <p style="font-size:13px;color:var(--ink2)" aria-live="polite">${S.plan.size ? te('plan_n', { n: items.length, a: agents }) : te('plan_empty')}<br>${nt ? te('plan_next', { x: f1(nt[1] - p.score), t: nt[0] }) : te('plan_top')}${S.minTo ? `<br>${esc(S.minTo)}` : ''}</p>
    <div class="stack">${nextTier(D.score) ? `<button class="btn" type="button" data-act="plan-min" data-fk="plan-min">${te('plan_min', { t: nextTier(D.score)[0] })}</button>` : ''}<button class="btn" type="button" data-act="plan-fail" data-fk="plan-fail">${te('plan_fail')}</button></div>
    ${items.length ? `<div><h2 style="font-size:13.5px;margin-bottom:6px">${te('plan_axes')}</h2><dl class="axes">${AXES.filter((k) => p.add[k]).map((k) => `<div style="display:flex;justify-content:space-between;font-size:13px"><dt>${esc(label('ax_', k))}</dt><dd><span class="n">${f1(D.axes[k])} → ${f1(Math.min(20, D.axes[k] + p.add[k]))}</span></dd></div>`).join('')}</dl></div>
    <ul class="pl">${items.map((x) => `<li><span>${esc(rxTitle(x.r))}<small>${esc(x.a.name)}</small></span><span class="n gain">+${x.impact.toFixed(2)}</span><button type="button" data-act="unplan" data-v="${x.id}" data-fk="u-${x.id}" aria-label="${te('plan_clear')}: ${esc(x.a.name)}">${stIcon('FAIL')}</button></li>`).join('')}</ul>
    <div class="acts"><button class="btn pri" type="button" data-act="plan-copy" data-fk="plan-copy">${te('plan_copy')}</button><button class="btn" type="button" data-act="plan-dl" data-fk="plan-dl">${te('plan_dl')}</button><button class="btn quiet" type="button" data-act="plan-clear" data-fk="plan-clear">${te('plan_clear')}</button></div><p class="dim" style="font-size:12.5px">${te('plan_note')}</p>` : ''}</div>`;
}
function planMarkdown() {
  const p = project(S.plan);
  const items = [...S.plan].map((id) => RX.get(id)).sort((a, b) => b.impact - a.impact);
  return [`# ${t('plan_h')} · agent-doctor v5.0 · ${D.date}`, '', `${t('plan_now')}: ${f1(D.score)} (${D.tier}) → ${t('plan_after')}: ${f1(p.score)} (${tierOf(p.score)})`, '', t('plan_note'), '',
    ...items.flatMap((x, i) => [`## ${i + 1}. ${rxTitle(x.r)} · ${x.a.name}`, '', `- ${t('c_project')}: ${x.a.repo}${x.a.path ? ` (${x.a.path})` : ''}`, `- ${label('ax_', x.r.axis)} · ${label('st_', x.r.st)} · +${f1(x.r.gain)} (${t('fleet_pts', { x: x.impact.toFixed(2) })})`, `- ${fact(x.r.detail)}`, '', action(x.r.c) ? action(x.r.c)[1] : '', '', '````text', snippet(x.r), '````', '', prompt(x.a, x.r), ''])].join('\n');
}

// ---- drafts, infra, distribution ----
const CAP = 8;
function renderDrafts() {
  const list = D.drafts.filter((d) => passDraft(d));
  if (!list.length) return empty('empty_drafts', 'empty_drafts0', D.drafts.length);
  const by = new Map();
  list.forEach((d) => { if (!by.has(d.repo)) by.set(d.repo, []); by.get(d.repo).push(d); });
  const groups = [...by.entries()].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0], undefined, { numeric: true }));
  const isOpen = (r) => S.q || S.open.has(`d:${r}`);
  const allOpen = groups.every(([r]) => isOpen(r));
  return `<div class="sub"><p>${te('dr_lead')}</p>${S.q ? '' : `<button class="btn" type="button" data-act="drafts-all" data-v="${allOpen ? 0 : 1}" data-fk="drafts-all">${te(allOpen ? 'collapse' : 'expand')}</button>`}</div>${groups.map(([r, ds]) => `<details class="grpx" data-open="d:${esc(r)}"${isOpen(r) ? ' open' : ''}><summary class="tw"><span class="nw">${esc(r)}</span><span class="prev">${ds.slice(0, CAP).map((d) => esc(d.name)).join(', ')}${ds.length > CAP ? ' …' : ''}</span><span class="n">${ds.length}</span></summary>
    <table class="in-t"><thead><tr><th scope="col">${te('c_name')}</th><th scope="col">${te('c_reason')}</th><th scope="col" class="xc">${te('f_kind')}</th><th scope="col" class="r xc">${te('c_spawns')}</th><th scope="col" class="xc">${te('f_machine')}</th></tr></thead><tbody>${ds.map((d) => `<tr><td><span class="nm">${mark(d.kind, true)}${esc(d.name)}</span>${d.path ? `<span class="mono">${esc(d.path)}</span>` : ''}</td><td>${esc(fact(d.reason))}</td><td class="xc">${esc(label('k_', d.kind))}</td><td class="r n xc">${d.spawns}</td><td class="xc">${esc(d.machine)}</td></tr>`).join('')}</tbody></table></details>`).join('')}`;
}
function renderInfra() {
  const list = D.infra.filter((x) => passInfra(x));
  if (!list.length) return empty('empty_infra', 'empty_infra0', D.infra.length);
  const withRole = list.some((x) => x.role);
  return `<div class="sub"><p>${te('in_lead')}</p></div><table class="in-t"><thead><tr><th scope="col">${te('c_name')}</th><th scope="col">${te('f_kind')}</th>${withRole ? `<th scope="col" class="xc">${te('c_role')}</th>` : ''}<th scope="col">${te('c_project')}</th><th scope="col" class="xc">${te('c_status')}</th><th scope="col" class="r xc">${te('ev_lines')}</th><th scope="col" class="xc">${te('f_machine')}</th></tr></thead><tbody>${list.map((x) => `<tr><td><span class="nm">${mark(x.kind)}${esc(x.name)}</span>${x.path ? `<span class="mono">${esc(x.path)}</span>` : ''}</td><td class="nw">${esc(label('k_', x.kind))}</td>${withRole ? `<td class="xc" style="max-width:420px">${esc(fact(x.role))}</td>` : ''}<td>${esc(x.repo)}</td><td class="xc nw">${esc(label('s_', x.status))}</td><td class="r n xc">${x.lines}</td><td class="xc">${esc(x.machine)}</td></tr>`).join('')}</tbody></table>`;
}
function histogram(el) {
  const W = Math.max(280, el.clientWidth), H = 196, b = 24, tp = 18;
  const bins = Array.from({ length: 20 }, () => ({}));
  LIVE.forEach((a) => { const i = Math.min(19, Math.floor(a.score / 5)); bins[i][a.kind] = (bins[i][a.kind] || 0) + 1; });
  const tot = bins.map((x) => KINDS.reduce((n, k) => n + (x[k] || 0), 0));
  const max = Math.max(1, ...tot);
  const bw = W / 20;
  let s = `<path class="g1" d="M0 ${H - b}H${W}"/>`;
  TIERS.slice(0, 4).forEach(([g, v]) => { const x = (v / 100) * W; s += `<path class="iso" d="M${x} 14V${H - b}"/><text class="zone" x="${x + 4}" y="12" style="font-size:13px">${g} ${v}</text>`; });
  bins.forEach((bin, i) => {
    let y = H - b;
    KINDS.forEach((k) => { if (!bin[k]) return; const h = (bin[k] / max) * (H - b - tp - 16); y -= h; s += `<rect class="k-${k}" x="${i * bw + 1.5}" y="${y + 0.5}" width="${bw - 3}" height="${Math.max(1, h - 1)}" style="fill:var(--mk)"/>`; });
    if (tot[i]) s += `<text x="${i * bw + bw / 2}" y="${y - 4}" text-anchor="middle" class="halo" style="fill:var(--ink2);font-weight:600">${tot[i]}</text>`;
  });
  for (let v = 0; v <= 100; v += 20) s += `<text x="${(v / 100) * W}" y="${H - 7}" text-anchor="${v === 0 ? 'start' : v === 100 ? 'end' : 'middle'}">${v}</text>`;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" aria-label="${te('d_hist')}: ${esc(tot.map((n, i) => (n ? `${i * 5}-${i * 5 + 5}: ${n}` : '')).filter(Boolean).join(', '))}">${s}</svg>`;
}
function renderDist() {
  if (!LIVE.length) return empty('empty_live0', 'empty_live0', 0);
  const arch = D.archetypes.map((a) => `<div class="rng"><span>${esc(label('a_', a.archetype))}<small>${te('agents_n', { n: a.count })}</small></span><span class="tk" role="img" aria-label="${f1(a.min_score)}, ${f1(a.avg_score)}, ${f1(a.max_score)}"><i class="sp1" style="left:${a.min_score}%;width:${a.max_score - a.min_score}%"></i><i class="en" style="left:${a.min_score}%"></i><i class="en" style="left:${a.max_score}%"></i><i class="dt" style="left:${a.avg_score}%"></i></span><span class="n">${f1(a.avg_score)}<small style="font-family:var(--sans);font-weight:400">${f1(a.min_score)}–${f1(a.max_score)}</small></span></div>`).join('');
  const mach = D.machines.map((m) => {
    const ags = LIVE.filter((a) => a.machine === m.machine);
    const mean = (k) => (ags.length ? ags.reduce((n, a) => n + (a.axes[k] || 0), 0) / ags.length : 0);
    const mix = [['daemon-agent', m.daemon_count], ['loop-agent', m.loop_count], ['active-subagent', m.subagent_count]].filter((x) => x[1]);
    return `<tr><td style="min-width:150px"><b>${esc(m.machine)}</b><span class="mix" style="margin-top:5px" aria-hidden="true">${mix.map(([k, n]) => `<i class="k-${k}" style="flex:${n}"></i>`).join('')}</span><span class="dim" style="font-size:12.5px">${mix.map(([k, n]) => `${esc(label('ks_', k))} ${n}`).join(' · ')}</span></td><td class="c n" style="font-size:18px">${f1(m.avg_score)}</td>${AXES.map((k) => `<td>${heat(k, mean(k))}</td>`).join('')}</tr>`;
  }).join('');
  const ck = new Map();
  LIVE.forEach((a) => a.checks.forEach((c) => { if (c.st === 'N/A') return; const k = c.label; if (!ck.has(k)) ck.set(k, { label: c.label, axis: c.axis, PASS: 0, WARN: 0, FAIL: 0 }); ck.get(k)[c.st] += 1; }));
  const cks = [...ck.values()].map((c) => ({ ...c, n: c.PASS + c.WARN + c.FAIL })).sort((a, b) => (b.FAIL + b.WARN / 2) - (a.FAIL + a.WARN / 2) || b.n - a.n);
  const mx = Math.max(...cks.map((c) => c.n));
  const e = D.home, c = D.counts;
  const ctx = [[te('e_mach'), D.env.map((m) => `${esc(m.label)}${m.os && m.os !== 'unknown' ? ` <span class="dim">(${esc(m.os)} ${esc(m.arch)})</span>` : ''}`).join(', ')], [te('e_repos'), c.repos], [te('e_excl'), c.excluded], ...(e ? [[te('e_eco'), esc(e.eco.join(', ') || '-')], [te('e_skills'), e.skills], [te('e_hooks'), e.hooks], [te('e_mcp'), e.mcp], [te('e_logs'), e.logs]] : [])];
  return `<div class="dist"><section><h3>${te('d_hist')}</h3><p>${te('d_hist_sub')}</p><div class="plot" id="hist"></div><p class="legend" style="margin-top:10px">${KINDS.filter((k) => LIVE.some((a) => a.kind === k)).map((k) => `<span>${mark(k)}${esc(label('ks_', k))}</span>`).join('')}</p></section>
    <section><h3>${te('d_arch')}</h3><p>${te('d_arch_sub')}</p>${arch}</section>
    <section><h3>${te('d_mach')}</h3><p>${te('d_mach_sub')}</p><div class="scroll"><table class="mt"><thead><tr><th scope="col"></th><th scope="col" class="c">${te('c_score')}</th>${AXES.map((k) => `<th scope="col" class="c" title="${esc(label('ax_', k))}">${esc(label('axs_', k))}</th>`).join('')}</tr></thead><tbody>${mach}</tbody></table></div></section>
    <section><h3>${te('d_env')}</h3><p></p><dl class="facts">${ctx.map(([k, v]) => `<div><dt>${k}</dt><dd style="font-family:${typeof v === 'number' ? 'var(--num)' : 'var(--sans);font-size:14px;font-weight:600'}">${v}</dd></div>`).join('')}</dl>${e ? '' : `<p class="dim" style="margin-top:12px;font-size:13px">${te(D.env.length > 1 ? 'e_nohome_merged' : 'e_nohome')}</p>`}</section>
    <section class="full"><h3>${te('d_checks')}</h3><p>${te('d_checks_sub')}</p><p class="legend" style="margin-bottom:8px">${['FAIL', 'WARN', 'PASS'].map((s) => `<span><span class="pwf" style="width:14px;height:12px"><i class="${s}" style="flex:1"></i></span>${esc(label('st_', s))}</span>`).join('')}</p>${cks.map((k) => `<div class="ckr"><span>${esc(fact(k.label))}<small>${esc(label('ax_', k.axis))}</small></span><span class="pwf" style="width:${(k.n / mx) * 100}%" aria-hidden="true">${['FAIL', 'WARN', 'PASS'].map((s) => (k[s] ? `<i class="${s}" style="flex:${k[s]}"></i>` : '')).join('')}</span><span class="nums">${['FAIL', 'WARN', 'PASS'].map((s) => `<span class="st ${s}" title="${esc(label('st_', s))}">${stIcon(s)}<span class="sr">${esc(label('st_', s))}</span>${k[s]}</span>`).join('')}</span></div>`).join('')}</section></div>`;
}

// ---- render loop ----
function renderSide() {
  const side = $('#side');
  const split = $('#split');
  const show = S.tab === 'live' || S.tab === 'repair';
  split.classList.toggle('solo', !show);
  side.hidden = !show;
  if (!show) return;
  side.className = `side${S.tab === 'live' ? ' ins' : ''}`;
  const a = S.sel === null ? null : LIVE[S.sel];
  const inner = $('#side-in');
  const y = inner.scrollTop;
  if (S.tab === 'repair') { side.setAttribute('aria-label', t('plan_h')); inner.innerHTML = planPanel(); } else {
    side.setAttribute('aria-label', t('ins_aria'));
    inner.innerHTML = a && wide.matches ? inspector(a) : `<p class="ins-empty">${te('ins_empty')}</p>`;
  }
  inner.scrollTop = inner.dataset.for === `${S.tab}:${S.sel}` ? y : 0;
  inner.dataset.for = `${S.tab}:${S.sel}`;
}
function renderSheet() {
  const dlg = $('#sheet');
  if (!dlg.open) return;
  if (wide.matches || S.sel === null) { dlg.close(); return; }
  const y = dlg.scrollTop;
  dlg.innerHTML = inspector(LIVE[S.sel]);
  dlg.scrollTop = y;
}
function renderStage() {
  const el = $('#stage');
  el.setAttribute('aria-labelledby', `tab-${S.tab}`);
  el.innerHTML = { live: renderLive, repair: renderRepair, drafts: renderDrafts, infra: renderInfra, dist: renderDist }[S.tab]();
  $$('[data-some]', el).forEach((c) => { c.indeterminate = true; });
  if (S.tab === 'dist' && $('#hist')) histogram($('#hist'));
}
function render() {
  keepFocus(() => { renderTabs(); renderFilters(); renderStage(); renderSide(); renderSheet(); });
  renderMap();
  saveHash();
}
function saveHash() {
  const p = new URLSearchParams();
  if (S.tab !== 'live') p.set('tab', S.tab);
  if (S.sel !== null && S.picked) p.set('agent', linkKey(LIVE[S.sel]));
  if (S.q) p.set('q', S.q);
  const h = p.toString();
  try { history.replaceState(null, '', `${location.pathname}${location.search}${h ? `#${h}` : ''}`); } catch (_) { /* file:// restrictions */ }
}
function loadHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  S.tab = TABS.includes(p.get('tab')) ? p.get('tab') : 'live';
  S.q = p.get('q') || '';
  $('#q').value = S.q;
  const a = LIVE.find((x) => linkKey(x) === p.get('agent'));
  S.picked = !!a;
  S.sel = a ? a.i : (S.sel !== null ? S.sel : (liveRows()[0] || { i: null }).i);
}
function pick(i, opts = {}) {
  S.sel = i;
  S.picked = true;
  render();
  if (!wide.matches) {
    const dlg = $('#sheet');
    dlg.innerHTML = inspector(LIVE[i]);
    if (!dlg.open) dlg.showModal();
    dlg.scrollTop = 0;
    dlg.setAttribute('aria-labelledby', 'ins-title');
  } else if (opts.scroll) {
    const row = $(`[data-row="${i}"]`);
    if (row) row.scrollIntoView({ block: 'center' });
  }
}
function setLang(l) {
  commitLang(l);
  paintTheme();
  S.minTo = '';
  renderOverview();
  render();
}
const clearFilters = () => { Object.assign(S, { q: '', kind: '', infra: '', tier: '', machine: '', arch: '', status: '', warn: false }); $('#q').value = ''; };
const planText = () => [...S.plan].map((id) => RX.get(id)).sort((a, b) => b.impact - a.impact).map((x) => `${prompt(x.a, x.r)}\n\n${snippet(x.r)}`).join('\n\n---\n\n');

const ACT = {
  lang: (b) => setLang(b.dataset.lang),
  theme: () => toggleTheme(),
  tab: (b) => { S.tab = b.dataset.v; render(); if (b.dataset.fk === 'chip') $(`#tab-${S.tab}`).focus(); },
  kind: (b) => { S.kind = b.dataset.v; render(); },
  infra: (b) => { S.infra = b.dataset.v; render(); },
  warn: () => { S.warn = !S.warn; render(); },
  reset: () => { clearFilters(); render(); $('#q').focus({ preventScroll: true }); },
  sort: (b) => { const k = b.dataset.v; if (S.sort === k) S.dir *= -1; else { S.sort = k; S.dir = k === 'name' || k === 'status' || AXES.includes(k) ? 1 : -1; } render(); },
  pick: (b) => pick(Number(b.dataset.v)),
  close: () => $('#sheet').close(),
  scope: (b) => { S.scope = b.dataset.v; render(); },
  group: (b) => { S.group = b.dataset.v; render(); },
  'goto-rx': (b) => { clearFilters(); S.tab = 'repair'; S.scope = 'design'; S.group = 'check'; const p = patterns(LIVE, 'design').find((x) => x.c === b.dataset.c); S.open.add(`c:${p.c}:${p.axis}`); render(); const row = $(`[data-fk="s-c:${p.c}:${p.axis}"]`); row.focus({ preventScroll: true }); row.closest('.pat').scrollIntoView({ block: 'center', behavior: 'smooth' }); },
  'open-agent': (b) => { const i = Number(b.dataset.v); if (!passLive(LIVE[i])) clearFilters(); S.tab = 'live'; pick(i, { scroll: true }); const r = $(`[data-fk="row-${i}"]`); if (r && wide.matches) r.focus({ preventScroll: true }); },
  'cp-patch': (b) => copyText(snippet(RX.get(b.dataset.v).r)),
  'cp-prompt': (b) => { const x = RX.get(b.dataset.v); copyText(prompt(x.a, x.r)); },
  'cp-opt': () => copyText($('#opt-json').textContent),
  unplan: (b) => { S.plan.delete(b.dataset.v); S.minTo = ''; render(); },
  'plan-clear': () => { S.plan.clear(); S.minTo = ''; render(); $('[data-fk="plan-fail"]').focus({ preventScroll: true }); },
  'plan-fail': () => { S.minTo = ''; RX.forEach((x) => { if (!x.proof && x.r.st === 'FAIL') S.plan.add(x.id); }); render(); },
  'plan-min': () => {
    const goal = nextTier(D.score);
    S.plan.clear();
    S.minTo = '';
    for (const x of [...RX.values()].filter((y) => !y.proof).sort((a, b) => b.impact - a.impact)) {
      if (project(S.plan).score >= goal[1]) break;
      S.plan.add(x.id);
    }
    const got = project(S.plan).score;
    if (got < goal[1]) S.minTo = t('plan_unreach', { x: f1(got), t: goal[0] });
    render();
  },
  'plan-copy': () => copyText(planText()),
  'plan-dl': () => {
    const u = URL.createObjectURL(new Blob([planMarkdown()], { type: 'text/markdown' }));
    const a = document.createElement('a');
    a.href = u;
    a.download = `agent-doctor-plan-${D.date}.md`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(u), 1000);
  },
  'drafts-all': (b) => { const on = b.dataset.v === '1'; new Set(D.drafts.map((d) => d.repo)).forEach((r) => (on ? S.open.add(`d:${r}`) : S.open.delete(`d:${r}`))); render(); },
};
document.addEventListener('click', (e) => {
  const b = e.target.closest('[data-act]');
  if (b) { ACT[b.dataset.act](b); return; }
  const pt = e.target.closest('[data-pt]');
  if (pt) { const i = Number(pt.dataset.pt); tip(''); S.tab = 'live'; pick(i, { scroll: false }); return; }
  const row = e.target.closest('[data-row]');
  if (row && !getSelection().toString()) pick(Number(row.dataset.row));
  if (e.target === $('#sheet')) $('#sheet').close();
});
document.addEventListener('change', (e) => {
  const el = e.target;
  if (el.dataset.sel) { S[el.dataset.sel] = el.value; render(); }
  if (el.dataset.plan) { if (el.checked) S.plan.add(el.dataset.plan); else S.plan.delete(el.dataset.plan); S.minTo = ''; render(); }
  if (el.dataset.bulk) { (bulk.get(el.dataset.bulk) || []).forEach((id) => (el.checked ? S.plan.add(id) : S.plan.delete(id))); S.minTo = ''; render(); }
});
// Remember which sections are open so a re-render does not fold them. Repair rows also fill in their body on first open.
document.addEventListener('toggle', (e) => {
  const k = e.target.dataset && e.target.dataset.open;
  if (!k || !e.target.isConnected) return;
  const was = S.open.has(k);
  if (e.target.open) S.open.add(k); else S.open.delete(k);
  if (was !== e.target.open && e.target.closest('#stage')) keepFocus(renderStage);
}, true);
$('#q').addEventListener('input', (e) => { S.q = e.target.value.trim(); render(); });
document.addEventListener('keydown', (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName) && document.activeElement.type !== 'checkbox';
  if (e.key === '/' && !typing && !$('#sheet').open && S.tab !== 'dist') { e.preventDefault(); $('#q').focus(); return; }
  if (e.key === 'Escape' && document.activeElement === $('#q') && S.q) { S.q = ''; $('#q').value = ''; render(); return; }
  const tab = document.activeElement.closest && document.activeElement.closest('.tab');
  if (tab && ['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) {
    e.preventDefault();
    const n = TABS.length, i = TABS.indexOf(S.tab);
    S.tab = TABS[e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : (i + (e.key === 'ArrowRight' ? 1 : n - 1)) % n];
    render();
    $(`#tab-${S.tab}`).focus();
    return;
  }
  const row = document.activeElement.classList && document.activeElement.classList.contains('who');
  if (row && ['ArrowDown', 'ArrowUp', 'j', 'k'].includes(e.key)) {
    e.preventDefault();
    const all = $$('.who');
    const nx = all[all.indexOf(document.activeElement) + (e.key === 'ArrowDown' || e.key === 'j' ? 1 : -1)];
    if (!nx) return;
    nx.focus();
    if (wide.matches) pick(Number(nx.dataset.v));
  }
});
$('#map').addEventListener('mousemove', (e) => { const p = e.target.closest('[data-pt]'); tip(p ? agentTip(LIVE[Number(p.dataset.pt)]) : '', e); });
$('#map').addEventListener('mouseleave', () => tip(''));
addEventListener('hashchange', () => { loadHash(); render(); });
wide.addEventListener('change', () => { renderSide(); renderSheet(); });
let rw = innerWidth;
addEventListener('resize', () => { if (innerWidth === rw) return; rw = innerWidth; renderMap(); if ($('#hist')) histogram($('#hist')); });
addEventListener('storage', (e) => { if (e.key === 'fd_lang' && LANGS.includes(e.newValue) && e.newValue !== lang) setLang(e.newValue); if (e.key === 'fd_theme' && e.newValue) { document.documentElement.dataset.theme = e.newValue; paintTheme(); } });

loadHash();
setLang(pickLang());"""

_PAGE = r"""<!doctype html>
<html lang="ko" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="generator" content="agent-doctor v5.0">
<title>agent-doctor v5.0</title>
<script>
(() => {
  let saved = null;
  try { saved = localStorage.getItem('fd_theme'); } catch (_) { /* storage can be blocked */ }
  document.documentElement.dataset.theme = saved === 'dark' || saved === 'light' ? saved : (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
})();
</script>
<style>
@@CSS@@</style>
</head>
<body>
<a class="skip" href="#bench" data-i18n="skip"></a>
<header class="bar"><div class="bar-in">
  <span class="word">@@LOGO@@agent-doctor</span>
  <span class="bar-meta" id="meta"></span>
  <span class="tagx@@MODE_CLASS@@" data-i18n="@@MODE_KEY@@" data-i18n-title="@@MODE_KEY@@_tip"></span>
  <span class="sp"></span>
  @@BACK@@
  <div class="seg" role="group" data-i18n-aria="lang_aria">@@LANG_BUTTONS@@</div>
  <button class="btn" id="theme" type="button" data-act="theme"></button>
</div></header>
<noscript><p style="padding:24px">agent-doctor v5.0 · @@SCORE@@ / 100 · Tier @@TIER@@. This console needs JavaScript. 이 콘솔은 JavaScript가 필요합니다. このコンソールには JavaScript が必要です。此控制台需要 JavaScript。</p></noscript>
<main class="wrap">
  <h1 class="sr" data-i18n="title"></h1>
  <div class="ov">
    <section id="score"></section>
    <section><div class="map-h"><h2 data-i18n="h_map"></h2><div class="legend" id="legend"></div></div><div class="plot" id="map"></div><p class="map-foot"><span data-i18n="map_stack"></span><span data-i18n="map_hollow"></span></p></section>
    <section><div><h2 data-i18n="h_note"></h2><div class="note" id="note"></div></div><div class="top" id="top"></div></section>
  </div>
  <div class="bench" id="bench" tabindex="-1">
    <div class="tabs"><div class="tl" id="tabs" role="tablist" data-i18n-aria="tabs_aria"></div><span id="chip"></span></div>
    <div class="filters" id="filters">
      <div class="search" role="search"><input id="q" type="search" autocomplete="off" spellcheck="false" data-i18n-ph="search_ph" data-i18n-aria="search_aria"><svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><circle cx="6" cy="6" r="4.4" fill="none" stroke="currentColor" stroke-width="1.7"/><path d="M9.4 9.4L13 13" stroke="currentColor" stroke-width="1.7"/></svg><kbd aria-hidden="true">/</kbd></div>
      <div class="fs" id="facets"></div>
    </div>
    <div class="split" id="split"><div id="stage" role="tabpanel"></div><aside class="side" id="side"><div class="side-in" id="side-in"></div></aside></div>
  </div>
  <details class="opt"><summary class="tw opt-s" data-i18n="opt_h"></summary><div class="bd"><p data-i18n="opt_d"></p><pre id="opt-json" tabindex="0">@@OPT_IN@@</pre><button class="btn" type="button" data-act="cp-opt" data-i18n="opt_b"></button></div></details>
  <footer><span id="meta2"></span> · <span data-i18n="foot"></span></footer>
</main>
<dialog id="sheet"></dialog>
<div class="toast" id="toast" role="status" hidden></div>
<script type="application/json" id="fd-ui">@@UI@@</script>
<script type="application/json" id="fd-facts">@@FACTS@@</script>
<script type="application/json" id="audit-data">@@DATA@@</script>
<script>
(() => {
'use strict';
@@JS@@
})();
</script>
</body>
</html>
"""

_LOGO = '<svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 1.5L22.5 9.1L18.5 21.4H5.5L1.5 9.1Z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M12 5.2L18.6 9.9L15.6 17L7.6 18.2L7.8 10.6Z" fill="var(--acc)"/></svg>'
_LANG_BUTTONS = "".join(
    f'<button type="button" data-act="lang" data-lang="{code}" lang="{"zh-CN" if code == "zh" else code}" aria-pressed="false">{name}</button>'
    for code, name in (("en", "EN"), ("ko", "한국어"), ("ja", "日本語"), ("zh", "简体中文"))
)


def _json_script(data: Any) -> str:
    """Serialise for a <script> block. Escaping "<" means no value can close the tag or open a comment.

    The payload sits in a one-item array, which is valid JSON and also a valid JS expression, so a checker that
    runs `node --check` on every <script> block accepts the data blocks too.
    """
    return json.dumps([data], ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def _num(value: Any) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return 0.0
    return out if math.isfinite(out) else 0.0


def _axes(raw: Any) -> dict[str, float]:
    src = raw if isinstance(raw, dict) else {}
    return {key: _num(src.get(key)) for key, _ in AXIS_LABELS}


def _design(axes: dict[str, float]) -> float:
    return round(sum(v for k, v in axes.items() if k != "maturity_usage"), 1)


def _live(audit: dict[str, Any]) -> list[dict[str, Any]]:
    return list(audit.get("live_agents", audit.get("agents", [])) or [])


def _check_rows(agent: dict[str, Any]) -> list[dict[str, Any]]:
    """Attach the axis and earned/maximum points to each check, using the scorer's own weighting."""
    kind = str(agent.get("kind", "loop-agent"))
    checks = agent["score"].get("checks", []) or []
    totals: dict[str, float] = {}
    for c in checks:
        if c.get("status") != "N/A":
            axis = _axis_for(str(c.get("id", "")), kind)
            totals[axis] = totals.get(axis, 0.0) + _num(c.get("weight"))
    rows = []
    for c in checks:
        axis = _axis_for(str(c.get("id", "")), kind)
        status = str(c.get("status", "N/A"))
        top = _num(c.get("weight")) / totals[axis] * 20.0 if status != "N/A" and totals.get(axis) else 0.0
        rows.append(
            {
                "id": str(c.get("id", "")),
                "axis": axis,
                "label": str(c.get("label", "")),
                "st": status,
                "detail": str(c.get("detail", "")),
                "max": round(top, 2),
                "got": round(top * {"PASS": 1.0, "WARN": 0.5}.get(status, 0.0), 2),
            }
        )
    return rows


def _view_model(audit: dict[str, Any], is_nda: bool) -> dict[str, Any]:
    """Reduce an audit to what the console draws. Every number is copied or derived from the audit itself."""
    s = audit["summary"]
    rel = s.get("relative", {})
    axes = _axes(s.get("overall_axes"))
    snips: dict[str, int] = {}
    live: list[dict[str, Any]] = []
    for i, ag in enumerate(_live(audit)):
        sc = ag["score"]
        ag_axes = _axes(sc.get("axes"))
        repo, name = str(ag.get("repo_name", "")), str(ag.get("agent_name", ""))
        # agent_name/rel_path are already aliases in an NDA audit; blank the path anyway so it is never displayed.
        path = "" if is_nda else str(ag.get("rel_path", ""))
        role = str(ag.get("role_summary", ""))
        if is_nda or role == f"{repo}의 {name}":  # placeholder text that only repeats other fields
            role = ""
        rx = prescribe_agent(ag, include_warn=True)
        git = ag.get("file_git") or {}
        an = ag.get("anatomy") or {}
        live.append(
            {
                "i": i,
                "name": name,
                "repo": repo,
                "path": path,
                "kind": str(ag.get("kind", "loop-agent")),
                "arch": str(ag.get("archetype", "")),
                "role": role,
                "status": str(ag.get("usage_status", "")),
                "machine": str(ag.get("source_machine", "")),
                "spawns": int(_num(ag.get("spawn_count"))),
                "lines": int(_num(ag.get("lines"))),
                "commits": int(_num(git.get("commits"))),
                "commits30": int(_num(git.get("commits_30d"))),
                "test": bool(ag.get("has_unit_test")),
                "w": KIND_WEIGHTS.get(str(ag.get("kind")), 1.0),
                "score": _num(sc.get("total")),
                "tier": str(sc.get("tier", "D")),
                "top": sc.get("archetype_top_percent"),
                "axes": ag_axes,
                "design": _design(ag_axes),
                "maturity": ag_axes["maturity_usage"],
                "anatomy": {
                    "trigger": str(an.get("trigger", "")),
                    "engine": str(an.get("engine", "")),
                    "contract": str(an.get("contract", "")),
                    "tools": [str(x) for x in an.get("tools_mcps", []) or []],
                },
                "warnings": [str(w) for w in ag.get("doctor_warnings", []) or []],
                "checks": _check_rows(ag),
                "recover": rx["total_recoverable_points"],
                "projected": rx["projected_score"],
                "ptier": rx["projected_tier"],
                "rx": [
                    {
                        "c": p["check_id"],
                        "axis": p["axis"],
                        "label": p["label"],
                        "st": p["status"],
                        "detail": p["detail"],
                        "gain": p["estimated_gain_points"],
                        "title": p["action_title"],
                        "path": "" if is_nda else str(ag.get("rel_path", "")),
                        "snip": snips.setdefault(p["patch_snippet"], len(snips)),
                        "prompt": p["repair_prompt"],
                    }
                    for p in rx["prescriptions"]
                ],
            }
        )

    def bucket(rows: Any, name_key: str) -> list[dict[str, Any]]:
        return [
            {
                "i": i,
                "name": str(r.get(name_key, "")),
                "repo": str(r.get("repo_name", "")),
                "path": "" if is_nda else str(r.get("rel_path", "")),
                "kind": str(r.get("kind", "")),
                "reason": str(r.get("reason", "")),
                "role": "" if is_nda or r.get("role_summary") == f"{r.get('repo_name')}의 {r.get(name_key)}" else str(r.get("role_summary", "")),
                "status": str(r.get("usage_status", "")),
                "spawns": int(_num(r.get("spawn_count"))),
                "lines": int(_num(r.get("lines"))),
                "machine": str(r.get("source_machine", "")),
            }
            for i, r in enumerate(rows or [])
        ]

    weight = sum(a["w"] for a in live) or 1.0
    he = audit.get("home_ecosystem")
    return {
        "nda": is_nda,
        "date": str(audit.get("scanned_at", ""))[:10],
        "score": _num(s.get("overall_score")),
        "tier": str(s.get("overall_tier", "D")),
        "bonus": _num(s.get("home_ecosystem_bonus")),
        "axes": axes,
        "avg": {k: round(sum(a["axes"][k] * a["w"] for a in live) / weight, 2) for k, _ in AXIS_LABELS},
        "design": _design(axes),
        "maturity": axes["maturity_usage"],
        "primary": str(s.get("primary_archetype", "")),
        "rel": {
            "overall": _num(rel.get("overall_top_percent")),
            "arch": _num(rel.get("archetype_top_percent")),
            "version": str(rel.get("benchmark_version", "-")),
            "seed": bool(rel.get("benchmark_is_seed", True)),
            "n": int(_num(rel.get("sample_size"))),
        },
        "counts": {
            "live": len(live),
            "daemon": sum(a["kind"] == "daemon-agent" for a in live),
            "loop": sum(a["kind"] == "loop-agent" for a in live),
            "sub": sum(a["kind"] == "active-subagent" for a in live),
            "drafts": len(audit.get("archived_drafts", []) or []),
            "infra": len(audit.get("supporting_infra", []) or []),
            "excluded": int(_num(s.get("excluded_candidates_count"))),
            "repos": len({a["repo"] for a in live}),
        },
        "home": {
            "eco": [str(e) for e in he.get("present_ecosystems", [])],
            "skills": int(_num(he.get("skills_count"))),
            "hooks": int(_num(he.get("hooks_count"))),
            "mcp": int(_num(he.get("mcp_configs"))),
            "logs": int(_num(he.get("session_logs_count"))),
        }
        if he
        else None,
        "env": [
            {"label": str(m.get("label", "unknown")), "os": str(m.get("os", "unknown")), "arch": str(m.get("arch", ""))}
            for m in audit.get("machines", [audit.get("machine", {})])
        ],
        "machines": s.get("machines", []),
        "archetypes": s.get("archetypes", []),
        "live": live,
        "drafts": bucket(audit.get("archived_drafts"), "agent_name"),
        "infra": bucket(audit.get("supporting_infra"), "name"),
        "snips": list(snips),
    }


def _facts_payload() -> dict[str, Any]:
    ko_of_nda = {  # NDA anatomy enums are English at the source; give Korean readers Korean too
        "Scheduled Daemon": "스케줄 데몬",
        "KeepAlive Daemon": "KeepAlive 상시 데몬",
        "Subagent Spawn": "서브에이전트 스폰",
        "CLI / Code Invocation": "CLI / 코드 호출",
        "Typed Schema / State Contract": "타입 스키마 / 상태 계약",
        "Read-Only / Dry-Run Contract": "Read-only / Dry-run 계약",
        "Bounded Gateway Contract": "상한이 있는 게이트웨이 계약",
        "Contract Unverified": "계약 미확인",
        "LLM Runtime (Codex/OpenAI)": "LLM 런타임 (Codex/OpenAI)",
        "LLM Runtime (Claude)": "LLM 런타임 (Claude)",
        "LLM Runtime (Gemini)": "LLM 런타임 (Gemini)",
        "Tool-Adapter": "도구 어댑터",
        "Messaging/Webhook": "메시징/Webhook",
    }
    return {
        "exact": _FACTS,
        "ko": ko_of_nda,
        "patterns": _FACT_PATTERNS,
        "actions": {cid: [tr[0], CHECK_ACTIONS[cid], tr[1], tr[2]] for cid, tr in _ACTIONS_TR.items()},
        "titles": {CHECK_ACTIONS[cid][0]: cid for cid in _ACTIONS_TR},
        "snips": _SNIPPET_TR,
        "lint": [_SNIPPET_LINT_SUFFIX, *_SNIPPET_LINT_TR],
        "prompt": _PROMPT_TR,
    }


def render_dashboard_html(audit: dict[str, Any], is_nda: bool = False) -> str:
    """Render the self-contained diagnosis console (no network requests, four languages, light and dark)."""
    s = audit["summary"]
    view = _view_model(audit, is_nda)
    opt_in = {
        key: s.get(key)
        for key in (
            "overall_score",
            "overall_tier",
            "primary_archetype",
            "live_agents_count",
            "daemon_agents_count",
            "loop_agents_count",
            "active_subagents_count",
            "overall_axes",
        )
    }
    parts = {
        "CSS": _CSS,
        "JS": _JS,
        "LOGO": _LOGO,
        "LANG_BUTTONS": _LANG_BUTTONS,
        "MODE_CLASS": "" if is_nda else " loc",
        "MODE_KEY": "mode_nda" if is_nda else "mode_local",
        "BACK": '<a class="btn" id="back" href="./index.html" data-i18n="back"></a>' if is_nda else "",
        "SCORE": html.escape(str(s.get("overall_score", 0))),
        "TIER": html.escape(str(s.get("overall_tier", "D"))),
        "OPT_IN": html.escape(json.dumps(opt_in, ensure_ascii=False, indent=2)),
        "UI": _json_script(_UI),
        "FACTS": _json_script(_facts_payload()),
        "DATA": _json_script(view),
    }
    # One pass over the template: text inside a substituted value is never treated as a placeholder.
    return re.sub(r"@@([A-Z_]+)@@", lambda m: parts[m.group(1)], _PAGE)


def _md(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def render_report_md(audit: dict[str, Any]) -> str:
    s = audit["summary"]
    rel = s["relative"]
    live = _live(audit)
    axes = _axes(s.get("overall_axes"))
    lines = [
        "# agent-doctor v5.0 실전 에이전트 심층 진단 리포트",
        "",
        f"- 스캔 장비: {', '.join(m.get('label', 'unknown') for m in audit.get('machines', [audit.get('machine', {})]))}",
        f"- 실전 에이전트: **{s['live_agents_count']}개** (상시 데몬 **{s['daemon_agents_count']}** · 코드 루프 **{s['loop_agents_count']}** · 실전 서브에이전트 **{s['active_subagents_count']}**)",
        f"- 분리 보관: 정리 후보(일회용·비활성) **{s['archived_drafts_count']}개** · 하네스/도구 인프라(MCP·훅) **{s['supporting_infra_count']}개**",
        f"- 종합 절대점수: **{s['overall_score']} / 100 (Tier {s['overall_tier']})** = 설계 {_design(axes)}/80 + 성숙도 {axes['maturity_usage']}/20 + 홈 하네스 보너스 {s['home_ecosystem_bonus']}",
        f"- 상대점수: 전체 **상위 {rel['overall_top_percent']}%** / 주력 유형({s['primary_archetype_label']}) 내 **상위 {rel['archetype_top_percent']}%**"
        + (f" (시드 벤치마크 {rel.get('benchmark_version', '-')} 기준, 실측 모집단 아님)" if rel.get("benchmark_is_seed", True) else ""),
        "",
        "## 1. 5축 점수 (실전 에이전트 가중 평균)",
        "",
        "| 구분 | 축 | 점수 (20점 만점) |",
        "| --- | --- | ---: |",
    ]
    for k, label in AXIS_LABELS:
        lines.append(f"| {'성숙도' if k == 'maturity_usage' else '설계'} | {label} | {axes[k]} |")

    lines.extend(["", "## 2. 상시 · 스케줄 데몬 에이전트 심층 진단", "", "| 데몬 | 장비 | 점수 | 상태 | 트리거 | 엔진 | 연결 도구·MCP | 처방 경고 |", "| --- | --- | ---: | --- | --- | --- | --- | --- |"])
    for ag in live:
        if ag["kind"] != "daemon-agent":
            continue
        an = ag.get("anatomy", {})
        tools = ", ".join(an.get("tools_mcps", [])) or "-"
        warns = " / ".join(ag.get("doctor_warnings", [])) or "양호"
        lines.append(
            f"| `{_md(ag['agent_name'])}` | {_md(ag['source_machine'])} | {ag['score']['total']} | {ag['usage_status']} | {_md(an.get('trigger', '-'))} | {_md(an.get('engine', '-'))} | {_md(tools)} | {_md(warns)} |"
        )

    lines.extend(["", "## 3. 코드 루프 & 실전 서브에이전트", "", "| 에이전트 | 프로젝트 | 구분 | 설계 /80 | 성숙도 /20 | 합계 | 등급 | 상태 | 스폰 | 처방 경고 |", "| --- | --- | --- | ---: | ---: | ---: | :---: | --- | ---: | --- |"])
    for ag in live:
        if ag["kind"] == "daemon-agent":
            continue
        warns = " / ".join(ag.get("doctor_warnings", [])[:2]) or "양호"
        ax = _axes(ag["score"].get("axes"))
        lines.append(
            f"| `{_md(ag['agent_name'])}` | {_md(ag['repo_name'])} | {ag['kind_label']} | {_design(ax)} | {ax['maturity_usage']} | {ag['score']['total']} | {ag['score']['tier']} | {ag['usage_status']} | {ag['spawn_count']}회 | {_md(warns)} |"
        )

    rx = [a for a in prescribe_audit(audit, include_warn=True, top_n=15)["agent_prescriptions"] if a["prescriptions"]]
    lines.extend(["", "## 4. 수리 우선순위 (회복 가능 점수 상위 15)", ""])
    if rx:
        lines.extend(["| 에이전트 | 현재 | 수리 후 | 회복 | 가장 큰 처방 |", "| --- | ---: | ---: | ---: | --- |"])
        for a in rx:
            top = a["prescriptions"][0]
            lines.append(
                f"| `{_md(a['agent_name'])}` | {a['current_score']} ({a['current_tier']}) | {a['projected_score']} ({a['projected_tier']}) | +{a['total_recoverable_points']} | {_md(top['action_title'])} (+{top['estimated_gain_points']}) |"
            )
    else:
        lines.append("수리할 항목이 없습니다.")

    lines.extend(["", f"## 5. 정리 후보 · 일회용 초안 ({s['archived_drafts_count']}개)", ""])
    by_repo_d: dict[str, list[str]] = {}
    for d in audit.get("archived_drafts", []):
        by_repo_d.setdefault(d["repo_name"], []).append(d["agent_name"])
    for r, names in sorted(by_repo_d.items(), key=lambda x: (-len(x[1]), x[0])):
        lines.append(f"- **{r}** ({len(names)}개): {', '.join(names[:8])}{' 외' if len(names) > 8 else ''}")

    lines.extend(["", f"## 6. 하네스 · 도구 인프라 ({s['supporting_infra_count']}개, 에이전트 점수 제외)", ""])
    mcp_cnt = sum(1 for x in audit.get("supporting_infra", []) if x["kind"] == "mcp-server")
    hook_cnt = sum(1 for x in audit.get("supporting_infra", []) if x["kind"] == "hook-mod")
    lines.append(f"- MCP 서버: {mcp_cnt}개 · 실행형 훅/모드: {hook_cnt}개")

    return "\n".join(lines) + "\n"


def render_share_card_svg(nda_audit: dict[str, Any]) -> str:
    """Render a 1200x630 card: score, five axes split 80/20, and every live agent plotted by design and maturity."""
    s = nda_audit["summary"]
    rel = s["relative"]
    axes = _axes(s.get("overall_axes"))
    sans = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
    num = "'DIN Alternate',Bahnschrift,'Roboto Condensed','Helvetica Neue',Arial,sans-serif"
    ink, ink2, ink3, acc, track = "#11181b", "#3e4a50", "#59666c", "#0a5963", "#dbe1e3"
    marks = {"daemon-agent": "#7b3b96", "loop-agent": "#0c6c78", "active-subagent": "#3554bd"}
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" role="img" '
        f'aria-label="agent-doctor fleet score {s["overall_score"]} of 100, tier {html.escape(str(s["overall_tier"]))}">',
        f'<rect width="1200" height="630" fill="#fafbfb"/><rect x=".5" y=".5" width="1199" height="629" fill="none" stroke="#a9b4b8"/><g font-family="{sans}">',
        f'<g transform="translate(56 46) scale(1.5)"><path d="M12 1.5L22.5 9.1L18.5 21.4H5.5L1.5 9.1Z" fill="none" stroke="{ink}" stroke-width="1.6" stroke-linejoin="round"/><path d="M12 5.2L18.6 9.9L15.6 17L7.6 18.2L7.8 10.6Z" fill="{acc}"/></g>',
        f'<text x="104" y="72" font-size="25" font-weight="700" fill="{ink}">agent-doctor</text>',
        f'<text x="1144" y="72" font-size="18" text-anchor="end" fill="{ink3}">NDA verified · {html.escape(str(nda_audit.get("scanned_at", ""))[:10])}</text>',
        f'<path d="M56 100H1144" stroke="{track}" stroke-width="1.5"/>',
        f'<text x="52" y="236" font-family="{num}" font-size="148" font-weight="700" letter-spacing="-3" fill="{ink}" textLength="{66 * len(str(s["overall_score"])) - 34}" lengthAdjust="spacingAndGlyphs">{s["overall_score"]}</text>',
        f'<rect x="440" y="130" width="92" height="106" rx="8" fill="{acc}"/><text x="486" y="208" font-family="{num}" font-size="76" font-weight="700" text-anchor="middle" fill="#fff">{html.escape(str(s["overall_tier"]))}</text>',
        f'<text x="56" y="276" font-size="19" fill="{ink2}">Fleet score out of 100 · top {rel["overall_top_percent"]}% of {"seed" if rel.get("benchmark_is_seed", True) else "live"} benchmark</text>',
    ]
    names = {"contract_determinism": "I/O contract", "control_safety": "Bounds and safety", "observability_recovery": "Observability", "harness_modularity": "Architecture", "maturity_usage": "Real-world usage"}
    y = 326
    for key, _ in AXIS_LABELS:
        mature = key == "maturity_usage"
        if mature:
            y += 12
            out.append(f'<path d="M56 {y - 27}H532" stroke="{track}" stroke-width="1.5"/>')
        out.append(
            f'<text x="56" y="{y}" font-size="18" fill="{ink2}">{names[key]}</text><rect x="236" y="{y - 12}" width="230" height="12" fill="{track}"/>'
            f'<rect x="236" y="{y - 12}" width="{max(0.0, min(20.0, axes[key])) * 11.5:.1f}" height="12" fill="{ink3 if mature else acc}"/>'
            f'<text x="532" y="{y + 1}" font-family="{num}" font-size="22" font-weight="700" text-anchor="end" fill="{ink}">{axes[key]:.1f}</text>'
        )
        y += 35
    out.append(
        f'<text x="56" y="552" font-size="18" fill="{ink2}">Design <tspan font-weight="700" fill="{ink}">{_design(axes):.1f}</tspan> / 80 · Maturity <tspan font-weight="700" fill="{ink}">{axes["maturity_usage"]:.1f}</tspan> / 20'
        f' · Harness bonus <tspan font-weight="700" fill="{ink}">+{_num(s.get("home_ecosystem_bonus")):.1f}</tspan></text>'
    )

    left, right, top, bottom = 640.0, 1120.0, 168.0, 500.0

    def px(v: float) -> float:
        return left + v / 80.0 * (right - left)

    def py(v: float) -> float:
        return bottom - v / 20.0 * (bottom - top)

    out.append(f'<text x="{left:.0f}" y="134" font-size="18" font-weight="700" fill="{ink}">Every live agent, design against maturity</text>')
    out.append('<g stroke="#f3e3e1">' + "".join(f'<path d="M{px(v):.1f} {top}V{bottom}"/>' for v in range(0, 81, 2)) + "".join(f'<path d="M{left} {py(v):.1f}H{right}"/>' for v in range(0, 21)) + "</g>")
    out.append('<g stroke="#e4bdb8">' + "".join(f'<path d="M{px(v):.1f} {top}V{bottom}"/>' for v in range(0, 81, 10)) + "".join(f'<path d="M{left} {py(v):.1f}H{right}"/>' for v in range(0, 21, 5)) + "</g>")
    for cut in (46, 62, 76, 88):
        low = max(0, cut - 80)
        out.append(f'<path d="M{px(cut - 20):.1f} {top}L{px(cut - low):.1f} {py(low):.1f}" stroke="{ink3}" stroke-dasharray="3 4"/>')
    for tier, at in (("D", 13), ("C", 34), ("B", 49), ("A", 62), ("S", 74)):
        out.append(f'<text x="{px(at):.1f}" y="{top - 8}" font-family="{num}" font-size="19" font-weight="700" text-anchor="middle" fill="{ink2}">{tier}</text>')
    for v in (0, 20, 40, 60, 80):
        out.append(f'<text x="{px(v):.1f}" y="{bottom + 22}" font-size="15" text-anchor="middle" fill="{ink3}">{v}</text>')
    for v in (0, 10, 20):
        out.append(f'<text x="{left - 10}" y="{py(v) + 5:.1f}" font-size="15" text-anchor="end" fill="{ink3}">{v}</text>')

    # Scores are coarse, so many agents share a position. Each one takes the free spot nearest its true score.
    gap = 13.0
    placed: list[tuple[float, float]] = []

    def spot(x: float, y: float) -> tuple[float, float]:
        for ring in range(14):
            n = ring * 6 or 1
            for j in range(n):
                ang = 2 * math.pi * j / n
                qx, qy = x + ring * gap * math.cos(ang), y + ring * gap * math.sin(ang)
                if not (left - 4 <= qx <= right + 24 and top - 2 <= qy <= bottom + 6):
                    continue
                if all((a - qx) ** 2 + (b - qy) ** 2 >= (gap - 0.5) ** 2 for a, b in placed):
                    return qx, qy
        return x, y

    dots = []
    for ag in _live(nda_audit):
        ax = _axes(ag["score"].get("axes"))
        dots.append((_design(ax), ax["maturity_usage"], str(ag.get("kind"))))
    for design, maturity, kind in sorted(dots):
        x, yy = spot(px(design), py(maturity))
        placed.append((x, yy))
        out.append(f'<g transform="translate({x:.1f} {yy:.1f})" fill="{marks.get(kind, ink3)}" stroke="#fafbfb" stroke-width="1.2">{_card_mark(kind)}</g>')

    counts = (("daemon-agent", "daemon", s["daemon_agents_count"]), ("loop-agent", "code loop", s["loop_agents_count"]), ("active-subagent", "subagent", s["active_subagents_count"]))
    x = left
    for kind, word, n in counts:
        text = f"{n} {word}{'' if n == 1 else 's'}"
        out.append(f'<g transform="translate({x + 6:.0f} 546)" fill="{marks[kind]}">{_card_mark(kind)}</g><text x="{x + 20:.0f}" y="552" font-size="18" fill="{ink2}">{text}</text>')
        x += 44 + len(text) * 9.6
    out.append(f'<path d="M56 578H1144" stroke="{track}" stroke-width="1.5"/>')
    out.append(f'<text x="56" y="606" font-size="16" fill="{ink3}">Primary archetype: {html.escape(str(s["primary_archetype_label"]))}</text>')
    out.append(f'<text x="1144" y="606" font-size="16" text-anchor="end" fill="{ink3}">Scored locally and offline. No code uploaded.</text></g></svg>\n')
    return "\n".join(out)


def _card_mark(kind: str) -> str:
    if kind == "daemon-agent":
        return '<path d="M0 -7L7 0L0 7L-7 0Z"/>'
    if kind == "active-subagent":
        return '<path d="M0 -6.5L6.5 5H-6.5Z"/>'
    return '<circle r="5.5"/>'
