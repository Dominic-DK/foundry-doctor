---
name: agent-doctor
description: >
  로컬 저장소와 홈 에이전트 생태계에서 코드 에이전트·선언형 서브에이전트·데몬·훅을 전수 채굴하고,
  결정론 5축 채점, 일반·NDA 대시보드 생성, 가중치 기반 수리 처방서 작성을 수행한다.
  "에이전트 진단해줘", "5축 점수 뽑아줘", "에이전트 처방서 만들어줘" 요청 시 사용한다.
---

# agent-doctor

`foundry-doctor doctor <subcommand>` 또는 `python3 -m agent_doctor <subcommand>`로 실행한다.

1. `scan --root <폴더> --out <출력폴더> [--include-drafts]`: 채굴과 5축 결정론 채점, 일반·NDA 대시보드 렌더링을 한 번에 수행한다.
2. `mine --root <폴더> --out candidates.json` + `build candidates.json --out <출력폴더>`: 다중 머신 병합이나 의미 판정(`--verdicts`) 단계를 분리해 실행한다.
3. `prescribe <출력폴더> --include-warn --top 5 --out prescriptions.md`: `FAIL`과 `WARN` 체크를 축별 가중치로 역산해 회복 가능 점수와 수리 프롬프트를 생성한다.
