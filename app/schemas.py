"""API 응답과 AI 결과 JSON의 형식. 노션 「API 명세」와 같은 이름을 쓴다."""

import datetime as dt
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

ALL_CATEGORIES = "전체"
# 후기가 이보다 적으면 한두 사람의 의견일 수 있어 판정과 키워드를 넣지 않는다.
MIN_REVIEWS = 10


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


class NearbyVerdict(StrEnum):
    up = "늘었다"
    down = "줄었다"
    unclear = "구분 안 됨"


class ReviewVerdict(StrEnum):
    good = "긍정 우세"
    mixed = "엇갈림"
    bad = "부정 우세"


class ReviewSentiment(StrEnum):
    good = "좋았던 점"
    bad = "아쉬웠던 점"


class ReviewArea(StrEnum):
    traffic = "교통·주차"
    crowd = "혼잡·안전"
    operation = "운영·안내"
    food = "먹거리·물가"
    facility = "시설·위생"
    content = "콘텐츠·만족"
    weather = "날씨"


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
    p_value: float | None = Field(description="공간 위약 검증 p값")


# 매출액(원)을 비율 자리에 잘못 넣으면 적재할 때 막는다. 사이트가 로그인 없이 열리기 때문이다.
Ratio = Annotated[float, Field(le=100)]


class DailyItem(Schema):
    """매출액 대신 비율로 쓴 날짜별 매출. 이 축제에 넣은 모든 날짜의 `predicted` 평균이 1.0이다."""

    date: dt.date
    actual: Ratio = Field(description="실제 매출. 1.2 = 예측 평균의 120%")
    predicted: Ratio = Field(description="축제가 없었을 때의 예측 매출")
    low: Ratio = Field(description="예측 90% 범위의 아래쪽")
    high: Ratio = Field(description="예측 90% 범위의 위쪽")


class CompositionItem(Schema):
    kind: CompositionKind
    label: str = Field(examples=["18~21시"])
    before: float = Field(description="축제 전 같은 요일의 구성비")
    during: float = Field(description="축제 기간의 구성비. 전후 차이이며 축제 효과 추정치가 아니다")


class Nearby(Schema):
    """같은 시 인접 동을 모두 합친 매출의 변화. 축제가 없었을 때의 예측과 비교한 값이다."""

    change_pct: float = Field(description="인접 동 합계의 변화율")
    change_low: float = Field(description="변화율 90% 구간의 아래쪽")
    change_high: float = Field(description="변화율 90% 구간의 위쪽")
    verdict: NearbyVerdict = Field(
        description="인접 동 합계의 판정. `구분 안 됨`은 이동이 없다는 뜻이 아니다"
    )
    combined_pct: float = Field(description="개최 동과 인접 동을 합친 순증률")
    combined_low: float = Field(description="합친 순증률 90% 구간의 아래쪽")
    combined_high: float = Field(description="합친 순증률 90% 구간의 위쪽")


class OverlapItem(Schema):
    kind: str = Field(examples=["지역화폐 혜택"])
    start: dt.date | None = None
    end: dt.date | None = None
    note: str
    source_url: str | None = None


class ReviewKeyword(Schema):
    area: ReviewArea
    sentiment: ReviewSentiment
    keyword: str = Field(examples=["주차가 어려움"])
    count: int = Field(ge=1, description="그 말이 나온 글 수. 글 하나는 키워드마다 한 번만 센다")


class Reviews(Schema):
    """직접 다녀온 후기를 집계한 숫자. 후기 원문, 글 주소, 작성자는 받지 않는다."""

    model_version: str = Field(description="후기 모델 버전. 매출 모델과 다르다")
    count: int = Field(ge=1, description="직접 다녀온 후기의 글 수")
    positive_count: int = Field(ge=0, description="긍정이 많은 글")
    tie_count: int = Field(ge=0, description="긍정과 부정 키워드 수가 같은 글")
    negative_count: int = Field(ge=0, description="부정이 많은 글")
    no_opinion_count: int = Field(ge=0, description="평가가 없는 글")
    verdict: ReviewVerdict | None = Field(
        description="AI가 보낸 판정 그대로. 글 수 네 개만으로 다시 계산하지 않는다. "
        f"후기가 {MIN_REVIEWS}건보다 적으면 null"
    )
    keywords: list[ReviewKeyword] = Field(description=f"후기가 {MIN_REVIEWS}건보다 적으면 빈 목록")

    @model_validator(mode="after")
    def check_counts(self):
        parts = self.positive_count + self.tie_count + self.negative_count + self.no_opinion_count
        if parts != self.count:
            raise ValueError(f"글 수 네 개의 합({parts})이 count({self.count})와 다릅니다")
        if self.count < MIN_REVIEWS and (self.verdict is not None or self.keywords):
            raise ValueError(f"후기가 {MIN_REVIEWS}건보다 적으면 verdict와 keywords를 비워야 합니다")
        if self.count >= MIN_REVIEWS and self.verdict is None:
            raise ValueError(f"후기가 {MIN_REVIEWS}건 이상이면 verdict가 있어야 합니다")
        if any(k.count > self.count for k in self.keywords):
            raise ValueError("키워드의 글 수가 전체 후기 수보다 많습니다")
        if len({(k.sentiment, k.keyword) for k in self.keywords}) != len(self.keywords):
            raise ValueError("같은 키워드가 두 번 있습니다")
        return self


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


# ---- 응답 ----


class SummaryBody(Meta):
    """summary.json의 내용."""

    headline: str | None = Field(
        description="전후 비교 결과를 한 문장으로 쓴 첫 화면 문구. 분석에서 정한 그대로 보여 준다",
        examples=["전후 비교는 축제마다 다른 방향으로 빗나갑니다"],
    )
    inflation_median: float | None = Field(
        description="전후 비교에서 모델이 추정한 효과를 뺀 값의 중앙값. 화면에서는 %p. "
        "양수면 전후 비교가 효과를 크게, 음수면 작게 본 것이다"
    )
    inflation_min: float | None
    inflation_max: float | None
    placebo_median: float | None = Field(
        description="축제가 없던 동(가짜 축제)에서 전후 비교가 빗나간 폭의 중앙값. 화면에서는 %p"
    )
    placebo_low: float | None = Field(description="빗나간 폭 90% 범위의 아래쪽")
    placebo_high: float | None = Field(description="빗나간 폭 90% 범위의 위쪽")
    status_counts: dict[Status, int]
    expected_false_positive: float = Field(
        description="효과가 없어도 우연히 증가나 감소로 판정될 수 있는 최대 건수. 분석 축제 수 × 0.10"
    )
    featured_event_id: str | None = Field(description="첫 화면에 보여 줄 대표 축제")


class SummaryResponse(SummaryBody):
    types: list[TypeEffect]


class FestivalListResponse(Meta):
    items: list[FestivalItem]


class FestivalDetailBody(Schema):
    """festival_<event_id>.json에서 기본 정보를 뺀 내용."""

    results: list[ResultItem] = Field(description="업종별 결과. `전체`를 포함한다")
    daily: list[DailyItem] = Field(description="전체 업종의 날짜별 매출 비율")
    composition: list[CompositionItem]
    nearby: Nearby | None = Field(description="인접 동 합계. 계산하지 못한 축제는 null")
    overlaps: list[OverlapItem]
    reviews: Reviews | None = Field(default=None, description="다녀온 후기 집계. 모은 후기가 없으면 null")


class FestivalDetailResponse(Meta, FestivalDetailBody):
    festival: FestivalItem


class SimilarResponse(Meta):
    count: int = Field(description="조건이 비슷한 축제 수")
    analyzed_count: int = Field(description="그중 순증률이 나온 축제 수")
    budget_median_mwon: float | None = Field(description="결산이 있는 축제의 가운데 값(백만 원)")
    lift_min: float | None
    lift_max: float | None
    items: list[FestivalItem]


# ---- 모델 비교 ----


class ModelInfo(Schema):
    key: str = Field(examples=["team"])
    name: str = Field(examples=["우리 팀 모델"])
    description: str = Field(description="어떤 모델이고 무엇을 배웠는지 한두 문장")
    is_official: bool = Field(description="사이트의 매출 효과를 계산한 모델이면 true")


class ModelScore(Schema):
    """축제가 없던 동네의 매출을 예측했을 때 실제와 달랐던 정도. 실제 축제의 효과가 아니다."""

    model: str = Field(description="ModelInfo의 key")
    low: float = Field(
        gt=-1, description="실제 매출이 예측보다 많거나 적었던 90% 범위의 아래쪽. -0.1 = 10% 적음"
    )
    high: float = Field(description="90% 범위의 위쪽")
    width: float = Field(ge=0, description="로그로 잰 90% 오차 폭. 좁을수록 정확하다")
    daily_error: float = Field(ge=0, description="하루 매출이 빗나간 비율(WAPE). 0.06 = 6%")

    @model_validator(mode="after")
    def check_range(self):
        if self.low > self.high:
            raise ValueError("low가 high보다 큽니다")
        return self


class ModelEventBody(Schema):
    event_id: str
    test_count: int = Field(ge=1, description="같은 날짜에 축제가 없던 동네의 수")
    scores: list[ModelScore] = Field(description="models와 같은 순서")


class ModelComparisonBody(Schema):
    """models.json의 내용. 없어도 나머지 결과는 넣을 수 있다."""

    models: list[ModelInfo] = Field(min_length=2)
    events: list[ModelEventBody] = Field(min_length=1)

    @model_validator(mode="after")
    def check_models(self):
        keys = [m.key for m in self.models]
        if len(set(keys)) != len(keys):
            raise ValueError("models에 같은 key가 두 번 있습니다")
        if sum(m.is_official for m in self.models) != 1:
            raise ValueError("is_official인 모델은 하나여야 합니다")
        if len({e.event_id for e in self.events}) != len(self.events):
            raise ValueError("events에 같은 event_id가 두 번 있습니다")
        for event in self.events:
            if [x.model for x in event.scores] != keys:
                raise ValueError(f"모델의 종류나 순서가 다릅니다: {event.event_id}")
        return self


class ModelAverage(ModelInfo):
    low: float = Field(description="회차별 90% 범위 아래쪽의 평균")
    high: float = Field(description="회차별 90% 범위 위쪽의 평균")
    width: float = Field(description="회차별 오차 폭의 평균")
    daily_error: float = Field(description="회차별 하루 오차의 평균")
    best_count: int = Field(description="비교한 모델 가운데 오차 폭이 가장 좁은 회차 수")


class ModelEvent(ModelEventBody):
    name: str
    city: str
    year: int
    start: dt.date


class ModelComparisonResponse(Schema):
    test_count: int = Field(description="시험한 동네의 수. 회차마다 센 것을 더한 값")
    models: list[ModelAverage]
    events: list[ModelEvent] = Field(description="최근 축제부터")


class ErrorResponse(BaseModel):
    detail: str


# ---- 적재 파일 ----


class DetailFile(FestivalDetailBody):
    event_id: str
