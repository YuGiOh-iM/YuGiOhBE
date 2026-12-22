"""API 응답과 AI 결과 JSON의 형식. 노션 「API 명세」와 같은 이름을 쓴다."""

import datetime as dt
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

ALL_CATEGORIES = "전체"


class Status(StrEnum):
    published = "공개"
    unclear = "효과 불분명"
    unverified = "검증 부족"
    long = "장기"


class FestivalType(StrEnum):
    weekend = "주말 단발형"
    week = "연휴·주간형"
    long = "장기"


class CompositionKind(StrEnum):
    hour = "시간대"
    category = "업종"
    age = "연령"
    sex = "성별"


class Length(StrEnum):
    short = "short"
    week = "week"


class Season(StrEnum):
    spring = "spring"
    summer = "summer"
    autumn = "autumn"
    winter = "winter"


class Place(StrEnum):
    dong = "dong"
    eupmyeon = "eupmyeon"


class Schema(BaseModel):
    # 모르는 필드가 오면 적재할 때 바로 알 수 있게 막는다.
    model_config = ConfigDict(from_attributes=True, extra="forbid")


# ---- 공통 조각 ----


class Meta(Schema):
    model_version: str = Field(description="결과를 만든 모델 버전")
    data_start: dt.date = Field(description="전체 데이터 시작일")
    data_end: dt.date = Field(description="전체 데이터 종료일")


class ResultItem(Schema):
    category: str = Field(description="업종. 전체 업종은 `전체`", examples=["전체", "음식"])
    status: Status = Field(description="이 업종 결과의 판정")
    naive_pct: float = Field(description="단순 전후 비교 증가율. 0.05 = 5%")
    lift_pct: float = Field(description="축제가 없었을 때와 비교한 순증률 추정")
    lift_low: float = Field(description="순증률 90% 구간의 아래쪽")
    lift_high: float = Field(description="순증률 90% 구간의 위쪽")
    lift_won: int = Field(description="순증액 추정(원)")
    p_value: float | None = Field(description="공간 위약 검증 p값")


class DailyItem(Schema):
    date: dt.date
    actual: int = Field(description="실제 매출(원)")
    predicted: int = Field(description="축제가 없었을 때의 예측 매출(원)")
    low: int = Field(description="예측 90% 범위의 아래쪽(원)")
    high: int = Field(description="예측 90% 범위의 위쪽(원)")


class CompositionItem(Schema):
    kind: CompositionKind
    label: str = Field(examples=["18~21시"])
    before: float = Field(description="축제 전 같은 요일의 구성비")
    during: float = Field(description="축제 기간의 구성비. 전후 차이이며 축제 효과 추정치가 아니다")


class NearbyItem(Schema):
    dong_name: str
    change_pct: float = Field(description="인접 동의 매출 변화율")
    change_won: int = Field(description="인접 동의 매출 변화액(원)")


class OverlapItem(Schema):
    kind: str = Field(examples=["지역화폐 혜택"])
    start: dt.date | None = None
    end: dt.date | None = None
    note: str
    source_url: str | None = None


class TypeEffect(Schema):
    type: str = Field(description="축제 유형. 둘을 합친 평균은 `전체`")
    count: int
    lift_pct: float
    lift_low: float
    lift_high: float


# ---- 축제 ----


class FestivalInfo(Schema):
    """축제 하나의 기본 정보. festivals.json의 한 줄."""

    event_id: str = Field(examples=["수원-수원화성문화제-2025"])
    name: str
    city: str
    year: int
    start: dt.date
    end: dt.date
    days: int
    type: FestivalType
    main_dong_name: str | None = Field(description="주 행사장의 행정동. 모르면 null")
    lat: float | None
    lon: float | None
    holiday_overlap: list[str]
    long_event_overlap: list[str] = Field(description="겹친 장기 축제의 event_id")
    budget_mwon: float | None = Field(description="결산 총비용(백만 원). 공시가 없으면 null")
    status: Status | None = Field(description="판정. 분석 전이면 null")
    status_reason: str | None = Field(default=None, description="`검증 부족`일 때 사유")
    data_start: dt.date = Field(description="이 시의 데이터 시작일")
    data_end: dt.date = Field(description="이 시의 데이터 종료일")


class FestivalItem(FestivalInfo):
    """기본 정보에 고른 업종의 순증 결과를 더한 것."""

    category: str = Field(description="순증 값의 업종")
    lift_pct: float | None
    lift_low: float | None
    lift_high: float | None
    lift_per_100m_won: int | None = Field(
        description="예산 1억 원당 순증액(원). 항상 전체 업종 기준이고, 예산이나 결과가 없으면 null"
    )


# ---- 응답 ----


class SummaryBody(Meta):
    """summary.json의 내용."""

    inflation_median: float | None = Field(description="전후 비교가 부풀린 폭의 중앙값. 화면에서는 %p")
    inflation_min: float | None
    inflation_max: float | None
    status_counts: dict[Status, int]
    expected_false_positive: float = Field(description="예상 오탐 건수. 분석 축제 수 × 0.05")
    featured_event_id: str | None = Field(description="첫 화면에 보여 줄 대표 축제")


class SummaryResponse(SummaryBody):
    types: list[TypeEffect]


class FestivalListResponse(Meta):
    items: list[FestivalItem]


class FestivalDetailBody(Schema):
    """festival_<event_id>.json에서 기본 정보를 뺀 내용."""

    results: list[ResultItem] = Field(description="업종별 결과. `전체`를 포함한다")
    daily: list[DailyItem] = Field(description="전체 업종의 날짜별 매출")
    composition: list[CompositionItem]
    nearby: list[NearbyItem]
    overlaps: list[OverlapItem]


class FestivalDetailResponse(Meta, FestivalDetailBody):
    festival: FestivalItem


class SimilarResponse(Meta):
    count: int = Field(description="조건이 비슷한 축제 수")
    analyzed_count: int = Field(description="그중 순증률이 나온 축제 수")
    budget_median_mwon: float | None = Field(description="결산이 있는 축제의 가운데 값(백만 원)")
    lift_min: float | None
    lift_max: float | None
    items: list[FestivalItem]


class ErrorResponse(BaseModel):
    detail: str


# ---- 적재 파일 ----


class DetailFile(FestivalDetailBody):
    event_id: str
