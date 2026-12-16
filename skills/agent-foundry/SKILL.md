---
name: agent-foundry
description: >
  자연어 의도를 배타적 소유 경로를 가진 역할(Who)과 재사용 스킬(How)로 분해하고,
  스폰 전 경로 충돌·자가 비평·계약 누락을 검문한 뒤 llm-assemble 기반 멀티모델 격리 스폰과 교차 비평을 실행한다.
  "에이전트 분리해서 스폰해줘", "멀티모델 팀 짜서 돌려줘" 요청 시 사용한다.
---

# agent-foundry

`foundry-doctor foundry <subcommand>` 또는 `python3 -m agent_foundry <subcommand>`로 실행한다.

1. `plan "<의도>" --workspace <폴더> --out <plan.json>`: 기존 `.claude/`와 `modules/` 자산을 먼저 탐색해 재사용하며 팀 구성안을 설계한다.
2. `check <plan.json>`: 병렬 쓰기 경로 충돌, 동일 패밀리 자가 비평, 입출력 계약·실행 상한 누락을 스폰 전에 차단한다.
3. `materialize <plan.json> --workspace <폴더>`: 재사용할 팀을 `.claude/agents`, `.claude/skills`, `harness.module.json`으로 설치한다.
4. `run <의도 또는 plan.json> --workspace <폴더>`: `llm-assemble`로 격리 스폰·교차 비평·자동 재수정 루프를 실행한다.
5. `evolve <run_dir>`: 반복 비평 결함을 회고 원칙으로 추출해 블루프린트에 반영한다.
