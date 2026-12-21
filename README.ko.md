<p align="center">
  <img src="./assets/banner.svg" alt="foundry-doctor v0.2.0 배너" width="100%" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-0.2.0-10B981?style=flat-square" alt="Version 0.2.0" />
  <img src="https://img.shields.io/badge/python-3.9%2B%20zero--dep-38BDF8?style=flat-square" alt="Python 3.9+ Zero Dependencies" />
  <img src="https://img.shields.io/badge/license-MIT-64748B?style=flat-square" alt="MIT License" />
  <img src="https://img.shields.io/badge/runtimes-Claude%20%C2%B7%20Codex%20%C2%B7%20Antigravity%20%C2%B7%20Gemini-A78BFA?style=flat-square" alt="4 Runtimes" />
</p>

<p align="center">
  <a href="./README.md">English</a> ·
  <strong>한국어</strong> ·
  <a href="./README.ja.md">日本語</a> ·
  <a href="./README.zh-CN.md">简体中文</a> ·
  <a href="https://dominic-dk.github.io/foundry-doctor/">라이브 NDA 데모</a>
</p>

---

**`foundry-doctor`**는 **[agent-foundry](https://github.com/Dominic-DK/agent-foundry)**(자연어 의도 기반 멀티에이전트 팀 분해·모듈 스캐폴딩·사전 불변식 검문·교차 패밀리 비평 실행)와 **[agent-doctor](https://github.com/Dominic-DK/agent-doctor)**(결정론 5축 정적·런타임 진단·NDA 익명 HTML 대시보드·가중치 기반 수리 처방)를 하나의 **외부 의존성 없는 폴리글랏 플러그인**으로 통합한 도구입니다.

단일 저장소 안에 **Claude Code**, **OpenAI Codex**, **Google Antigravity(`agy`)**, **Gemini CLI** 네 가지 런타임 매니페스트를 모두 담았으며, Python 3.9+ 표준 라이브러리 엔진과 공용 스킬·프로토콜 인식 라이프사이클 훅을 그대로 공유합니다.

## 왜 하나의 닫힌 파이프라인인가

| 따로 쓸 때의 실전 병목 | `foundry-doctor`의 해결 방식 |
| --- | --- |
| 방금 생성한 서브에이전트가 스폰 이력 0회 때문에 `archived_drafts`(`0.0점 / D`)로 빠져 채점되지 않음 | `forge`와 `audit`이 초안을 즉시 채점(`--include-drafts`)하고 **설계 완성도(80점)**와 **실사용 성숙도(20점)**를 정직하게 분리 보고 |
| 스캐폴딩 직후 단위 계약 테스트와 위생 파일이 없어 바로 경고가 발생함 | `forge`가 결정론 `unittest` 계약 테스트, `.env.example`, 누락된 `README.md`를 함께 생성해 초기 설계 점수 **80.0 / 80.0**을 바로 검증 |
| 멀티단계 스폰 도중 OAuth 토큰 만료(`401`)가 나면 전체 실행이 멈춰 블루프린트를 수동 수정해야 함 | `preflight`로 사전 점검하고, `runner.py`가 교차 패밀리 불변식을 유지하는 건강한 대체 백엔드로 **1회 자동 페일오버** |
| 읽기 전용 샌드박스 크리틱이 `TMPDIR` 제한으로 테스트를 못 돌리거나 GPU `SIGSEGV(-11)`에 3연속 헛스폰 | 빌더 완료 직후 **호스트 사전 검증 스냅샷**(`host_verification.md`)을 첨부하고, **서킷 브레이커**로 환경 크래시·무진전 루프를 즉시 차단 |
| 집 맥북과 회사 맥북처럼 여러 장비의 에이전트를 합쳐 보려면 수동 병합이 필요함 | `foundry-doctor merge`가 루트 커밋 기준으로 공용 저장소 중복을 제거하고 장비별 `LaunchAgents` 데몬은 보존해 통합 대시보드 생성 |

## 아키텍처

```mermaid
flowchart LR
    A["자연어 목표 또는 블루프린트"] --> B["01. FORGE (분해 + 사전 검문 + 스캐폴딩 + 테스트)"]
    B --> C["02. AUDIT (5축 80+20 채점 + NDA 대시보드 + 처방)"]
    C --> D{"설계 >= 76/80?"}
    D -- "미달" --> E["03. CURE (비파괴 스캐폴드 또는 수리 블루프린트)"]
    E --> C
    D -- "통과" --> F["04. SPAWN & MERGE (교차 페일오버 + 호스트 검증 + 서킷 브레이커)"]
```

## 4종 런타임 설치

| 런타임 | 네이티브 매니페스트 | 원라인 설치 |
| --- | --- | --- |
| **Claude Code** | `.claude-plugin/plugin.json` + `marketplace.json` | `/plugin install foundry-doctor --marketplace Dominic-DK/foundry-doctor` |
| **OpenAI Codex** | `.codex-plugin/plugin.json` + `.agents/plugins/marketplace.json` | `foundry-doctor install --runtime codex` |
| **Google Antigravity (`agy`)** | `plugin.json` + 루트 `hooks.json` + `rules/AGENTS.md` | `foundry-doctor install --runtime agy` |
| **Gemini CLI** | `gemini-extension.json` + `GEMINI.md` | `gemini extensions install https://github.com/Dominic-DK/foundry-doctor` |

### 로컬 올인원 설치 (4종 런타임 + CLI 심볼릭 링크)

```bash
git clone https://github.com/Dominic-DK/foundry-doctor.git
cd foundry-doctor
python3 -m foundry_doctor install --all
python3 -m foundry_doctor install --status
```

Claude Code 2.1.275 이상에서는 마켓플레이스 원클릭 설치 명령도 지원합니다.

```text
/plugin install foundry-doctor --marketplace Dominic-DK/foundry-doctor
```

설치 후 슬래시 커맨드 `/foundry-doctor:forge`, `/foundry-doctor:audit`, `/foundry-doctor:cure`와 `PostToolUse` 정적 가드 훅이 자동으로 활성화됩니다.

## 빠른 시작

```bash
# 0. 로컬 Claude · Codex · Antigravity CLI 및 인증 상태 사전 점검
foundry-doctor preflight

# 1. 원큐 제작: 팀 분해 -> 사전 검문 -> 모듈·계약 테스트 생성 -> 5축 검증
foundry-doctor forge "PR 코드 리뷰와 보안 감사를 분리해 교차 검증하는 팀 구성" --workspace ./my-project --offline

# 2. 기존 프로젝트 진단 (다수 저장소 플릿은 --fleet --include-home 추가)
foundry-doctor audit --root ./my-project --out ./_workspace/audit

# 3. 비파괴 자동 수리 및 Before -> After 점수 변화 검증
foundry-doctor cure --workspace ./my-project --mode scaffold

# 4. 다중 머신 플릿 병합 (예: 집 맥북 + 회사 맥북)
foundry-doctor merge home-candidates.json work-candidates.json --out ./_workspace/merged-audit

# 5. 선택적 제로 의존성 JSON-RPC 2.0 stdio MCP 서버
foundry-doctor mcp
```

기존 하위 CLI도 `foundry-doctor foundry <인자>`와 `foundry-doctor doctor <인자>`로 그대로 호출할 수 있습니다.

## 5축 결정론 채점 체계와 산출물

모든 에이전트는 외부 API 호출 없이 로컬 오프라인에서 **5개 축(각 20점, 총 100점)**으로 채점됩니다.

| 구분 | 평가 축 | 배점 | 주요 검증 항목 |
| --- | --- | --- | --- |
| **설계 완성도** | 계약·결정성, 제어·안전, 관측·복구, 하네스 모듈성 | **80.0** | 입출력 스키마, 단위·계약 테스트, timeout·max_steps·예산 상한, 시크릿 위생, 구조화 로그·trace_id, 예외 복구, 지침 길이(45줄 이상), 문서화 |
| **실사용 성숙도** | 성숙도·운영 이력 | **20.0** | 실제 세션 스폰 횟수, 지속적 Git 커밋 이력, 최근 활동성(신규 생성 직후에는 0.0으로 정직하게 표기) |

| 생성 산출물 | 용도 | 외부 공유 |
| --- | --- | --- |
| `dashboard.html` | 실제 저장소명·점수·처방을 담은 개인용 인터랙티브 대시보드 | 로컬 전용 |
| `dashboard-nda.html` | 경로·저장소명·시크릿 누출 0건 검증을 통과한 익명 NDA 대시보드 | 공유 가능 |
| `audit-nda.json` | 정적 웹 뷰어용 익명 JSON 페이로드 | 공유 가능 |
| `share-card.svg` | 리포트·SNS 공유용 NDA 검증 벡터 요약 카드 | 공유 가능 |
| `prescriptions.md` | 회복 가능 점수 순으로 정렬된 수리 항목과 바로 쓸 수 있는 수리 프롬프트 | 로컬 전용 |
| `cure_report.md` | 에이전트별 `Before -> After` 결정론 점수 변화 리포트 | 로컬 전용 |

## 실전 안정화 기능 (v0.2.0)

- **크로스 패밀리 인증 페일오버**: 멀티모델 스폰 중 `401 OAuth` 만료나 할당량 초과가 발생하면 빌더·크리틱 간 타 모델 패밀리 불변식을 유지하는 건강한 백엔드로 1회 자동 전환합니다.
- **호스트 사전 검증 스냅샷**: 쓰기 빌더 완료 직후 쓰기 가능한 `TMPDIR`을 가진 호스트 워크스페이스에서 안전한 테스트 명령을 실행해 `host_verification.md`를 읽기 전용 크리틱에 자동 전달합니다.
- **샌드박스 크래시 및 무진전 서킷 브레이커**: GPU Metal `SIGSEGV(-11)` 같은 환경 크래시나 변경 파일 없는 동일 블로킹 결함 반복을 감지하면 즉시 재시도 루프를 차단합니다.
- **폴리글랏 라이프사이클 가드 훅(150ms 미만)**: 에이전트 명세·스킬·블루프린트·루프 에이전트 수정 시 즉시 정적 결함을 감지하며 파일 SHA-256 해시로 중복 알림을 방지합니다. `FOUNDRY_DOCTOR_HOOK=0` 환경변수 또는 `~/.foundry-doctor/OFF` 파일 생성으로 언제든 끌 수 있습니다.

## 테스트 및 검증

```bash
python3 -m unittest discover -s tests -v
claude plugin validate --profile directory --strict .
```

## Dominic Harness Suite (HSO v2.0)

`foundry-doctor`는 [Harness Standard Ontology (HSO v2.0)](https://github.com/Dominic-DK/harness-ontology) 기반 **Dominic Harness Suite**의 **Stage 4 (멀티모델 주조·5축 품질 감리/수리)**입니다.

| 단계 | 저장소 | 역할 |
| --- | --- | --- |
| Stage 0 | [harness-ontology](https://github.com/Dominic-DK/harness-ontology) | HSO v2.0 표준 어휘 (`V1`-`V5` · `C1`-`C7` · `S1`-`S4` · `O1`-`O7`) · 로컬 엑스레이 아틀라스 |
| Stage 1 | [harness-map](https://github.com/Dominic-DK/harness-map) | 시작 폴더(`--cwd`)·스폰 전달 지도(`P1`-`P4`) · 멀티런타임 드리프트 · 6분야 성숙도 |
| Stage 2 | [harnist](https://github.com/Dominic-DK/harnist) | 실사용 기반 전역 스킬 감량 · `base`/`domain`/`project` 모듈 · `roles:` 슬리밍 |
| Stage 3 | [harnel](https://github.com/Dominic-DK/harnel) | 사내 멀티머신 7계층 에이전트 배치 아키텍처 |
| **Stage 4** | **foundry-doctor** *(현재 저장소)* | 멀티모델 팀 주조(`--owned-path` + 교차 비평) · 5축(80+20) 감리·수리 |

## 라이선스

MIT License — 자세한 내용은 [LICENSE](./LICENSE)를 참고하세요. Copyright (c) 2026 Dongkyu Lee (Dominic-DK).
