from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.api import router

DESCRIPTION = """
경기도 지역축제의 카드 매출 **순증 추정** 결과를 조회하는 API입니다.

- 값은 AI가 미리 계산한 것이고, 서버에서 모델을 돌리지 않습니다.
- 비율은 소수입니다(`0.05` = 5%). 금액은 원이고 `budget_mwon`만 백만 원입니다.
- 모르는 값은 `null`입니다. 0이 아닙니다.
"""

app = FastAPI(
    title="축제가 없었다면? API",
    version="0.1.0",
    description=DESCRIPTION,
    openapi_tags=[
        {"name": "요약", "description": "첫 화면"},
        {"name": "축제", "description": "축제 고르기, 예산 검토서, 축제 돌아보기"},
        {"name": "새 축제 계획", "description": "조건이 비슷한 지난 축제 찾기"},
        {"name": "모델 비교", "description": "예측이 얼마나 맞는지"},
    ],
)
# 로그인이 없고 조회만 하는 공개 API라 모든 주소에서 부를 수 있게 둔다.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"])
app.include_router(router)


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/docs")
