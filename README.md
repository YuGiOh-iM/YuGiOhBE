# YuGiOhBE — 축제가 없었다면? (BE)

경기도 지역축제의 실제 카드 매출을 "축제가 없었다면 나왔을 매출"과 비교해 순증을 추정하는 서비스입니다.
iM Digital Banker Academy 유희왕 팀 프로젝트이며 기간은 2026-12-21 ~ 2027-01-04입니다. 전체 소개는 [조직 첫 화면](https://github.com/YuGiOh-iM)에 있습니다.

이 저장소는 **AI가 미리 계산한 결과를 저장하고 API로 제공하는 서버**를 맡습니다. 서버에서 모델을 돌리지 않습니다.

**배포 주소**: https://yugiohbe.vercel.app/docs (Swagger) · 화면은 https://yugiohfe.vercel.app

> 상태 (2026-12-30): 실제 분석 결과 96건(모델 `adaptive-cbbf2962-2026-12-28`, 분석 대상 80건 + 장기 16건)이 배포 DB에 들어 있고, API 5개(A-01~A-05)가 화면에 보내고 있습니다. 음식업 결과, 후기 집계, 모델 비교 점수도 들어 있습니다. 저장소의 `sample/`은 지어낸 예시입니다.

## 실행

FastAPI, PostgreSQL(Neon), Vercel을 씁니다. [uv](https://docs.astral.sh/uv/getting-started/installation/)가 있으면 Python까지 알아서 받습니다.

```bash
uv sync
uv run python -m scripts.load_results sample   # 예시 데이터 넣기
uv run uvicorn app.main:app --reload
```

- Swagger: http://localhost:8000/docs
- 테스트: `uv run pytest` · 코드 검사: `uv run ruff check .`
- `DATABASE_URL`이 없으면 이 폴더의 `local.db`(SQLite)를 씁니다. Neon을 쓰려면 환경 변수로 연결 문자열을 넣습니다. `.env`에 적었다면 `uv run --env-file .env ...`로 실행합니다.
- `load_results`는 연결된 DB의 **기존 결과를 지우고** 새로 넣습니다. `sample/`의 축제와 숫자는 모두 지어낸 값입니다.
- 실제 결과 JSON은 이 저장소에 올리지 않습니다. 넣는 방법은 아래 「실제 결과를 배포 DB에 넣기」에 있습니다.

| 위치 | 하는 일 |
|---|---|
| `app/api.py` | API 5개 |
| `app/schemas.py` | 응답과 결과 JSON의 형식. Swagger가 여기서 만들어진다 |
| `app/models.py` | DB 표 |
| `scripts/load_results.py` | 결과 JSON을 검사하고 DB에 넣기 |

## 실제 결과를 배포 DB에 넣기

내 컴퓨터에서 Neon에 바로 넣습니다. 결과 파일도 연결 문자열도 저장소에 올라가지 않습니다.

1. 결과 JSON을 이 폴더의 `data/`에 둡니다(커밋 제외).
2. `.env.example`을 복사해 `.env`를 만들고, Neon 화면의 Connect에서 복사한 연결 문자열을 `DATABASE_URL=` 뒤에 붙입니다. 채팅이나 슬랙에 적지 않습니다.
3. 파일부터 검사합니다. 틀린 파일과 필드를 알려 줍니다.

   ```bash
   uv run python -m scripts.load_results data --check
   ```

4. 넣습니다. 지금 든 결과를 보여 주고 한 번 묻습니다. `y`를 누르면 지우고 새로 넣습니다.

   ```bash
   uv run --env-file .env python -m scripts.load_results data
   ```

도중에 실패하면 기존 결과가 그대로 남습니다. 결과 형식을 바꾼 PR은 병합한 뒤 바로 다시 넣어야 API가 오류를 내지 않습니다.

## 제공하는 API

| ID | 주소 | 내용 |
|---|---|---|
| A-01 | `/api/summary` | 첫 화면 문구, 전후 비교와 모델 추정의 차이, 가짜 축제에서 전후 비교가 빗나간 폭, 유형별 평균 |
| A-02 | `/api/festivals` | 축제 목록과 지도 좌표, 순증률, 구간, 판정. 시 · 연도 · 업종 · 유형 · 상태 필터 |
| A-03 | `/api/festivals/{event_id}` | 일별 실제 · 예측 매출, 업종별 결과, 구성 변화, 인접 동 합계의 변화와 판정, 겹친 일, 다녀온 후기 집계 |
| A-04 | `/api/similar-festivals` | 조건이 비슷한 지난 축제 |
| A-05 | `/api/model-comparison` | 축제가 없던 동네로 잰 모델별 예측 오차 |

필드 설명은 Swagger와 노션 [API 명세](https://app.notion.com/p/43d248efae2081a39a7fdcc397156844)에 있습니다. 응답에는 모델 버전과 데이터 기준 기간을 함께 담습니다.

## 입력 파일

[YuGiOhAI](https://github.com/YuGiOh-iM/YuGiOhAI)가 만드는 파일을 적재합니다.

- `summary.json`
- `festivals.json`
- `festival_<event_id>.json`
- `festival_types.json`
- `models.json` (모델 비교. 없어도 나머지는 적재됨)

형식의 예는 `sample/`에 있습니다. 필드 이름이 다르면 적재할 때 오류로 알려 줍니다.

## 데이터 약속

- 비율은 소수로 주고받습니다(`0.05` = 5%). 전후 비교와 모델 추정의 차이 `inflation_*`와 가짜 축제에서 빗나간 폭 `placebo_*`는 화면에서 `%p`로 표시합니다. `inflation_*`는 양수면 전후 비교가 효과를 크게, 음수면 작게 본 것입니다.
- 사이트가 로그인 없이 열리므로 카드 매출액(원)은 넣지 않습니다. 날짜별 매출은 예측 평균을 1.0으로 둔 비율이고, 원 단위 값이 들어오면 적재가 멈춥니다. 순증액이나 예산 1억 원당 순증액도 순증률과 함께 두면 매출액을 거꾸로 계산할 수 있어 뺐습니다.
- 금액은 공시된 축제 예산 `budget_mwon`(백만 원)뿐입니다.
- 예산이 확인되지 않으면 `null`입니다. 0으로 바꾸지 않습니다.
- 판정 상태는 `공개` · `효과 불분명` · `검증 부족` · `장기` 네 가지입니다. 화면에서는 `공개`를 "매출 증가"나 "매출 감소", `효과 불분명`을 "판단 보류"라고 씁니다.
- 후기 `reviews`는 집계한 글 수만 받습니다. 원문, 글 주소, 작성자는 넣지 않습니다. 후기가 10건보다 적으면 `verdict`는 `null`, `keywords`는 빈 목록이고, 모은 후기가 없으면 `reviews`가 `null`입니다. 매출 효과 계산에는 쓰지 않습니다.
- 자세한 필드와 필수값은 `app/schemas.py`에 있습니다. 바꿀 때는 `sample/`과 노션 API 명세를 함께 고치고 FE에 알립니다.

## 작업 방식

1. `main`에서 브랜치를 딴다: `feat/기능`, `fix/버그`, `docs/문서`
2. PR 제목은 말머리로 시작한다: `feat: 무엇을 했는지` (feat · fix · docs · refactor · test · chore). 없으면 병합이 막힌다.
3. PR을 올리고 제목 검사와 `be-test`(코드 검사, 테스트)를 통과하면 병합한다. `main`에 직접 push하지 않는다.
4. 병합하면 작업 브랜치는 자동으로 지워진다.
5. `main`에 병합하면 Vercel이 자동으로 배포한다: https://yugiohbe.vercel.app/docs

자세한 규칙: [팀 컨벤션](https://github.com/YuGiOh-iM/.github/blob/main/CONTRIBUTING.md)

## 주의

- 원본 카드 데이터와 집계 파일은 **절대 커밋하지 않는다.** `.gitignore`가 막지만 `git status`로 한 번 더 본다.
- API 키 · 비밀번호는 `.env`에만 둔다. `.env.example`에 이름만 적는다.
