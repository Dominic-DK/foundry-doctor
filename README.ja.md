<p align="center">
  <img src="./assets/banner.svg" alt="foundry-doctor v0.2.0 バナー" width="100%" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-0.2.0-10B981?style=flat-square" alt="Version 0.2.0" />
  <img src="https://img.shields.io/badge/python-3.9%2B%20zero--dep-38BDF8?style=flat-square" alt="Python 3.9+ Zero Dependencies" />
  <img src="https://img.shields.io/badge/license-MIT-64748B?style=flat-square" alt="MIT License" />
  <img src="https://img.shields.io/badge/runtimes-Claude%20%C2%B7%20Codex%20%C2%B7%20Antigravity%20%C2%B7%20Gemini-A78BFA?style=flat-square" alt="4 Runtimes" />
</p>

<p align="center">
  <a href="./README.md">English</a> ·
  <a href="./README.ko.md">한국어</a> ·
  <strong>日本語</strong> ·
  <a href="./README.zh-CN.md">简体中文</a> ·
  <a href="https://dominic-dk.github.io/foundry-doctor/">ライブNDAデモ</a>
</p>

---

**`foundry-doctor`** は、**[agent-foundry](https://github.com/Dominic-DK/agent-foundry)**（自然言語の意図からのマルチエージェントチーム分解・再利用可能モジュール生成・事前不変条件ゲート・異種モデル間クロスレビュー実行）と **[agent-doctor](https://github.com/Dominic-DK/agent-doctor)**（決定論的5軸監査・NDA対応HTMLダッシュボード・重み付け修復処方）を統合した、**外部依存ゼロのマルチランタイム・プラグイン**です。

1つのリポジトリに **Claude Code**、**OpenAI Codex**、**Google Antigravity（`agy`）**、**Gemini CLI** の4つのネイティブ・マニフェストを同梱し、Python 3.9+ 標準ライブラリ製の共通エンジンとプロトコル自動判別フックを共有します。

## なぜワンショットの閉ループにするのか

| 個別ツール運用時の課題 | `foundry-doctor` による解決 |
| --- | --- |
| 新規生成直後のサブエージェントは実行回数0回のため `archived_drafts`（`0.0 / D`）に除外されていた | `forge` / `audit` がドラフトを即座に採点（`--include-drafts`）し、**設計品質（80点）**と**運用成熟度（20点）**を明確に分離して報告 |
| スキャフォールド直後は契約テストや衛生ファイルが不足し、即座に警告が出ていた | `forge` が決定論的 `unittest` 契約テスト・`.env.example`・不足 `README.md` を同時生成し、初期状態で **80.0 / 80.0** を検証 |
| マルチステージ実行中の OAuth 期限切れ（`401`）でパイプライン全体が停止し、手動修正が必要だった | `preflight` で事前確認し、`runner.py` が異種モデル不変条件を保ったまま健全な代替バックエンドへ **1回自動フェイルオーバー** |
| 読み取り専用サンドボックスのレビュー側で `TMPDIR` 制約によりテストが落ちたり、GPU `SIGSEGV（-11）` で3回無駄に再試行していた | ビルド直後に **ホスト事前検証スナップショット**（`host_verification.md`）を添付し、**サーキットブレーカー**で環境クラッシュや進捗ゼロのループを即停止 |
| 自宅・職場など複数マシンのエージェント監査結果を統合するのに手間がかかっていた | `foundry-doctor merge` がルートコミット基準で共通リポジトリを重複排除しつつ、各マシンの `LaunchAgents` デーモンを保持して統合 |

## アーキテクチャ

```mermaid
flowchart LR
    A["自然言語の目標またはブループリント"] --> B["01. FORGE (分解 + 事前ゲート + 生成 + テスト)"]
    B --> C["02. AUDIT (5軸 80+20 採点 + NDAダッシュボード + 処方)"]
    C --> D{"設計 >= 76/80?"}
    D -- "未達" --> E["03. CURE (非破壊スキャフォールドまたは修復ブループリント)"]
    E --> C
    D -- "合格" --> F["04. SPAWN & MERGE (異種フェイルオーバー + ホスト検証 + ブレーカー)"]
```

## 4ランタイム対応インストール

| ランタイム | ネイティブ・マニフェスト | ワンライン導入 |
| --- | --- | --- |
| **Claude Code** | `.claude-plugin/plugin.json` + `marketplace.json` | `/plugin install foundry-doctor --marketplace Dominic-DK/foundry-doctor` |
| **OpenAI Codex** | `.codex-plugin/plugin.json` + `.agents/plugins/marketplace.json` | `foundry-doctor install --runtime codex` |
| **Google Antigravity（`agy`）** | `plugin.json` + ルート `hooks.json` + `rules/AGENTS.md` | `foundry-doctor install --runtime agy` |
| **Gemini CLI** | `gemini-extension.json` + `GEMINI.md` | `gemini extensions install https://github.com/Dominic-DK/foundry-doctor` |

### ローカル一括セットアップ（4ランタイム + CLIシム）

```bash
git clone https://github.com/Dominic-DK/foundry-doctor.git
cd foundry-doctor
python3 -m foundry_doctor install --all
python3 -m foundry_doctor install --status
```

Claude Code 2.1.275 以降ではマーケットプレイスから1コマンドで導入できます。

```text
/plugin install foundry-doctor --marketplace Dominic-DK/foundry-doctor
```

導入後はスラッシュコマンド `/foundry-doctor:forge`・`/foundry-doctor:audit`・`/foundry-doctor:cure` および `PostToolUse` 静的ガードフックが自動で有効になります。

## クイックスタート

```bash
# 0. ローカルの Claude・Codex・Antigravity CLI と認証準備状態を確認
foundry-doctor preflight

# 1. ワンショット構築: 分解 -> ゲート -> モジュール・契約テスト生成 -> 5軸検証
foundry-doctor forge "PRレビューとセキュリティ監査を分離し異種モデルで交差検証するチームを構築" --workspace ./my-project --offline

# 2. 既存プロジェクトを5軸監査（複数リポジトリは --fleet --include-home）
foundry-doctor audit --root ./my-project --out ./_workspace/audit

# 3. 非破壊修復と Before -> After スコア差分の検証
foundry-doctor cure --workspace ./my-project --mode scaffold

# 4. 複数マシンの監査スナップショットを統合（例: 自宅Mac + 職場Mac）
foundry-doctor merge home-candidates.json work-candidates.json --out ./_workspace/merged-audit

# 5. オプションのゼロ依存 JSON-RPC 2.0 stdio MCP サーバー
foundry-doctor mcp
```

個別のサブCLIも `foundry-doctor foundry <引数>`・`foundry-doctor doctor <引数>` でそのまま利用できます。

## 5軸決定論スコアと生成成果物

外部APIを呼ばず完全オフラインで **5軸（各20点、合計100点）** を決定論的に採点します。

| 区分 | 評価軸 | 配点 | 主な検査項目 |
| --- | --- | --- | --- |
| **設計品質** | 契約・決定性、制御・安全性、観測・復旧、ハーネス構造 | **80.0** | 入出力スキーマ、契約・単体テスト、timeout・max_steps・予算上限、シークレット衛生、構造化ログ・trace_id、例外復旧、仕様行数（45行以上）、ドキュメント |
| **運用成熟度** | 成熟度・実運用履歴 | **20.0** | 実セッション起動回数、継続的な Git コミット履歴、直近の稼働実績（新規生成直後は正直に `0.0` と表示） |

| 生成ファイル | 用途 | 外部共有 |
| --- | --- | --- |
| `dashboard.html` | 実リポジトリ名・スコア・処方を含むローカル用ダッシュボード | ローカル限定 |
| `dashboard-nda.html` | パス・リポジトリ名・シークレット漏洩ゼロ検証済みの匿名NDAダッシュボード | 共有可能 |
| `audit-nda.json` | 静的Webビューア向け匿名JSONペイロード | 共有可能 |
| `share-card.svg` | レポート・SNS共有用のNDA検証済みベクターカード | 共有可能 |
| `prescriptions.md` | 回復可能スコア順に並べた修復アクションと修復プロンプト | ローカル限定 |
| `cure_report.md` | エージェント別の `Before -> After` 決定論スコア差分レポート | ローカル限定 |

## 実運用ハードニング（v0.2.0）

- **異種モデル間認証フェイルオーバー**: 実行中に `401 OAuth` 期限切れやクォータ上限が発生した場合、ビルダーとレビュアーの異種モデル原則を維持したまま健全な別バックエンドへ1回自動切替します。
- **ホスト事前検証スナップショット**: 書き込みビルダー完了直後にホスト側の書き込み可能な `TMPDIR` で安全な検証コマンドを実行し、`host_verification.md` を読み取り専用レビュアーへ自動添付します。
- **サンドボックスクラッシュ・停滞サーキットブレーカー**: GPU Metal の `SIGSEGV（-11）` や変更ファイルゼロで同一指摘が繰り返される状態を検知すると即座に再試行を打ち切ります。
- **マルチランタイム・ガードフック（150ms未満）**: エージェント仕様・スキル・ブループリント・ループコードの編集時に静的欠陥を検知し、SHA-256 ハッシュで重複通知を抑制します。`FOUNDRY_DOCTOR_HOOK=0` または `~/.foundry-doctor/OFF` の作成でいつでも無効化できます。

## テストと検証

```bash
python3 -m unittest discover -s tests -v
claude plugin validate --profile directory --strict .
```

## Dominic Harness Suite (HSO v2.0)

`foundry-doctor` は [Harness Standard Ontology (HSO v2.0)](https://github.com/Dominic-DK/harness-ontology) に基づく **Dominic Harness Suite** の **Stage 4（マルチモデル生成・5軸監査/修復）** です。

| ステージ | リポジトリ | 役割 |
| --- | --- | --- |
| Stage 0 | [harness-ontology](https://github.com/Dominic-DK/harness-ontology) | HSO v2.0 標準語彙 (`V1`-`V5` · `C1`-`C7` · `S1`-`S4` · `O1`-`O7`) ・ローカル X-Ray アトラス |
| Stage 1 | [harness-map](https://github.com/Dominic-DK/harness-map) | 起動フォルダ(`--cwd`)・スポーン伝播マップ(`P1`-`P4`)・ドリフト診断・6分野スコアカード |
| Stage 2 | [harnist](https://github.com/Dominic-DK/harnist) | 実使用ログに基づくスキル軽量化・`base`/`domain`/`project` モジュール・`roles:` 最適化 |
| Stage 3 | [harnel](https://github.com/Dominic-DK/harnel) | 社内マルチマシン 7層エージェント配置アーキテクチャ |
| **Stage 4** | **foundry-doctor** *(本リポジトリ)* | マルチモデルチーム生成（`--owned-path` + 異種モデル相互批評）・5軸(80+20) 監査・修復 |

## ライセンス

MIT License — 詳細は [LICENSE](./LICENSE) をご覧ください。Copyright (c) 2026 Dongkyu Lee (Dominic-DK).
