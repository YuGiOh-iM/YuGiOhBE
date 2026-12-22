# AGENTS.md (YuGiOhBE)

답변 · 보고는 한국어로.

- 역할: BE. 팀 전체 맥락은 프로젝트 폴더의 AGENTS.md를 본다.
- `main` 직접 push 금지. 브랜치 → PR → 병합.
- PR 제목은 `feat|fix|docs|refactor|test|chore` 말머리로 시작한다 (예: `feat: 상권 지도 추가`). 규칙: https://github.com/YuGiOh-iM/.github/blob/main/CONTRIBUTING.md
- 데이터 파일(csv · xlsx · parquet 등)과 `.env`는 커밋하지 않는다.
- 스택: FastAPI, SQLAlchemy, PostgreSQL(Neon), Vercel. 패키지는 `uv add`로 넣는다.
- 실행: `uv sync` → `uv run python -m scripts.load_results sample` → `uv run uvicorn app.main:app --reload`. Swagger는 `/docs`.
- 고친 뒤 `uv run pytest`와 `uv run ruff check .`를 통과시킨다.
- API 필드를 바꾸면 `app/schemas.py`, `sample/`, 노션 「API 명세」를 같이 고치고 FE에 알린다.
- 실제 분석 결과 JSON은 커밋하지 않는다. `sample/`에는 지어낸 값만 둔다.
