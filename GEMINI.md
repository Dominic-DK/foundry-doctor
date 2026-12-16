# foundry-doctor (Gemini CLI Extension Context)

`foundry-doctor`는 `agent-foundry`의 팀 분해·모듈 스캐폴딩·멀티모델 격리 스폰 기능과 `agent-doctor`의 결정론 5축 진단·NDA 대시보드·처방 생성 기능을 하나의 원큐 파이프라인으로 통합한 멀티 런타임 플러그인이다.

## 핵심 명령

- 사전 인증·런타임 점검: `foundry-doctor preflight`
- 원큐 제작·검증: `foundry-doctor forge "<작업 의도>" --workspace <폴더> --offline`
- 5축 진단·처방: `foundry-doctor audit --root <폴더> --out <결과폴더>`
- 다중 머신 플릿 병합: `foundry-doctor merge home.json work.json --out <결과폴더>`
- 비파괴 수리·전후 검증: `foundry-doctor cure --workspace <폴더> --mode scaffold`
- 선택적 MCP 서버 실행: `foundry-doctor mcp`

모든 명령은 파이썬 표준 라이브러리만으로 동작하며 외부 API 키 없이 오프라인으로 결정론 검증을 완료할 수 있다.
