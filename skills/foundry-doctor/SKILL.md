---
name: foundry-doctor
description: >
  agent-foundry(의도 기반 에이전트 팀 분해·모듈 스캐폴딩·교차 비평 스폰)와
  agent-doctor(결정론 5축 진단·NDA 대시보드·가중치 처방)를 하나로 묶은 원큐 제작·점검·수리 파이프라인 스킬.
  "에이전트 원큐로 만들고 점검해줘", "파운드리랑 닥터 같이 돌려줘", "에이전트 진단하고 수리해줘",
  "foundry-doctor" 요청 시 사용한다.
---

# foundry-doctor 원큐 파이프라인

플러그인 루트는 이 파일(`SKILL.md`)의 두 단계 상위 디렉토리다. `foundry-doctor`가 PATH에 있으면 바로 실행하고, 없으면 `PYTHONPATH="<plugin_root>" python3 -m foundry_doctor`로 실행한다.

## 1. 원큐 제작 및 5축 검증 (`forge`)

자연어 의도 또는 기존 블루프린트 JSON에서 팀 분해, 사전 검문, `.claude/` 모듈 및 계약 테스트 생성, 그리고 `agent-doctor` 5축 실측 검증까지 한 번에 수행한다.

```bash
foundry-doctor forge "<작업 의도 또는 blueprint.json>" --workspace <대상폴더> --offline
```

- 실제 멀티모델 격리 스폰까지 이어서 실행하려면 `--execute` 또는 패킷 검증용 `--dry-run-spawn`을 추가한다.
- 결과 보고 시 설계 4축(80점 만점)과 실사용 성숙도 축(20점 만점)을 분리해 보고하며, 신규 에이전트의 성숙도 0점은 정직하게 그대로 알린다.

## 2. 5축 정적·런타임 진단 및 처방 (`audit`)

기존 워크스페이스나 전체 저장소 묶음을 결정론 5축으로 채점하고 일반·NDA 대시보드와 처방서를 생성한다.

```bash
foundry-doctor audit --root <대상폴더> --out <출력폴더>
```

- 다수 저장소 플릿 점검 시 미사용 초안을 제외하려면 `--fleet` 옵션을 사용한다.

## 3. 비파괴 자동 수리 및 전후 점수 검증 (`cure`)

`Before` 진단 후 누락된 위생 파일, 계약 테스트, 선언형 에이전트 섹션을 비파괴 보강하고 `After` 재진단으로 정확한 점수 변화를 증명한다.

```bash
foundry-doctor cure --workspace <대상폴더> --mode scaffold
```

- 코드 루프 에이전트(`*.py`) 내부 로직 보강이 필요하면 자동 생성된 `blueprints/repair_*.json`을 검토한 뒤 `--mode spawn`으로 교차 비평 수리를 실행한다.

## 4. 사전 런타임 점검 (`preflight`) 및 다중 머신 병합 (`merge`)

```bash
foundry-doctor preflight
foundry-doctor merge home-candidates.json work-candidates.json --out ./_workspace/merged-audit
```

- 멀티모델 스폰 중 인증 만료(`401 OAuth`)가 발생하면 타 모델 패밀리 불변식을 유지하는 범위에서 자동 페일오버를 1회 시도하며, 샌드박스 하드웨어 크래시(`SIGSEGV`/`-11`)나 무진전 재시도는 서킷 브레이커로 조기 차단한다.
