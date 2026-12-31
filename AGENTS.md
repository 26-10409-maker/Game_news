# AGENTS.md

## 개발 작업 원칙

이 파일은 AI 코딩 에이전트가 이 저장소에서 작업할 때 참고하는 프로젝트 지침입니다.

1. **요구사항부터 확인**: 수정 전 현재 구현과 관련 문서를 확인하고 목표, 가정, 제약을 파악한다. 중요한 요구사항이 모호하거나 선택에 따라 결과가 달라진다면 차이점을 설명하고 확인한다.
2. **가장 간단한 해결책 선택**: 요청을 해결하는 데 필요한 구현만 추가한다. 요청하지 않은 기능, 의존성, 설정, 추상화는 도입하지 않는다.
3. **변경 범위 제한**: 기존 코드 스타일, UI, 기능 및 데이터 형식을 유지한다. 관련 없는 코드나 주석은 정리하지 않으며, 이번 수정이 만든 불필요한 코드만 제거한다. 커밋 전 변경 내역을 확인한다.
4. **검증 가능한 목표 설정**: 복잡한 작업은 단계별 계획과 성공 조건을 정한다. 버그는 가능하면 재현 테스트부터 작성하고, 수정 후 관련 테스트 및 회귀 검증을 수행한다. 실행하지 못한 테스트는 이유와 함께 명시한다. 간단한 변경에는 필요한 만큼만 검증한다.

## 출처 및 라이선스 참고

- 참고: [multica-ai/andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills), Andrej Karpathy의 코딩 에이전트 관련 관찰을 바탕으로 만든 프로젝트.
- 원본 프로젝트의 [README](https://github.com/multica-ai/andrej-karpathy-skills/blob/main/README.md) 및 [스킬 메타데이터](https://github.com/multica-ai/andrej-karpathy-skills/blob/main/skills/karpathy-guidelines/SKILL.md)는 MIT 라이선스를 표시하며, 플러그인 메타데이터는 제작자를 forrestchang으로 표시한다. 검토 당시 별도 LICENSE 파일은 확인되지 않았다.
- 이 문서는 원본 파일을 복제하지 않고 원칙을 독립적으로 정리한 프로젝트별 지침이다. 이 출처 표시는 기존 저장소 전체의 라이선스를 변경하지 않는다.

## 게임 뉴스 작업 시
- `index.html`의 장르 → 게임 → 뉴스 탐색, 주요 뉴스 및 주목도 표시를 유지한다.
- `scripts/fetch_news.py`의 게임별 공식 출처, 번역 실패 처리, 기존 뉴스 보존 및 JSON 형식을 유지한다. 주목도를 실제 조회수라고 표시하지 않는다.
- 수집기 변경 시 `python -m py_compile scripts/fetch_news.py` 및 `python -m unittest discover -s tests -v`를 실행한다. HTML 변경 시 인라인 JavaScript 구문과 관련 화면을 점검한다.
- `news.json`, `translation_cache.json`은 자동 갱신 데이터이므로 관계없는 수동 수정은 피한다. 실제 외부 사이트 수집은 모의 테스트와 구분해 보고한다. 기존 갱신 워크플로우 설정을 보존한다.
