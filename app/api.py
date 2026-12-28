"""조회 API 5개. 값은 AI가 미리 계산한 것이고, 여기서는 고르고 묶기만 한다."""

from statistics import fmean, median
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import extract, or_, select
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session, selectinload

from app import schemas as s
from app.db import get_session
from app.models import Festival, ModelComparison, Result, Summary

SessionDep = Annotated[Session, Depends(get_session)]

NOT_LOADED = {503: {"model": s.ErrorResponse, "description": "분석 결과가 아직 적재되지 않음"}}
NOT_FOUND = {404: {"model": s.ErrorResponse, "description": "없는 축제"}}

SEASON_MONTHS = {
    s.Season.spring: (3, 4, 5),
    s.Season.summer: (6, 7, 8),
    s.Season.autumn: (9, 10, 11),
    s.Season.winter: (12, 1, 2),
}

router = APIRouter(prefix="/api", responses=NOT_LOADED)


def load_summary(session: SessionDep) -> dict:
    row = session.scalar(select(Summary))
    if row is None:
        raise HTTPException(503, "분석 결과가 아직 적재되지 않았습니다.")
    return row.body


SummaryDep = Annotated[dict, Depends(load_summary)]


def meta(summary: dict) -> dict:
    return {key: summary[key] for key in s.Meta.model_fields}


def find_result(festival: Festival, category: str) -> Result | None:
    return next((r for r in festival.results if r.category == category), None)


def status_for(festival: Festival, category: str) -> str | None:
    """업종을 고르면 그 업종의 판정을 준다. 결과가 없는 업종에 전체 판정을 빌려 주지 않는다."""
    if category == s.ALL_CATEGORIES or festival.status in (s.Status.long, s.Status.unverified):
        return festival.status
    result = find_result(festival, category)
    return result.status if result else None


def to_item(festival: Festival, category: str = s.ALL_CATEGORIES) -> s.FestivalItem:
    info = s.FestivalInfo.model_validate(festival).model_dump()
    info["status"] = status_for(festival, category)
    result = find_result(festival, category)
    return s.FestivalItem(
        **info,
        category=category,
        lift_pct=result.lift_pct if result else None,
        lift_low=result.lift_low if result else None,
        lift_high=result.lift_high if result else None,
    )


def festival_query():
    return (
        select(Festival)
        .options(selectinload(Festival.results))
        .order_by(Festival.start.desc(), Festival.event_id)
    )


@router.get("/summary", tags=["요약"], summary="A-01 전체 요약")
def get_summary(summary: SummaryDep) -> s.SummaryResponse:
    """첫 화면(S-01)에 쓰는 전후 비교 문구와 차이, 가짜 축제 비교, 상태별 축제 수, 유형별 평균 효과입니다."""
    return s.SummaryResponse.model_validate(summary)


@router.get("/festivals", tags=["축제"], summary="A-02 축제 목록과 지도 좌표")
def list_festivals(
    session: SessionDep,
    summary: SummaryDep,
    city: Annotated[str | None, Query(description="시", examples=["수원"])] = None,
    year: Annotated[int | None, Query(description="개최 연도", examples=[2025])] = None,
    category: Annotated[
        str, Query(description="업종. 고르면 순증률과 판정이 그 업종 값으로 바뀝니다")
    ] = s.ALL_CATEGORIES,
    type: Annotated[s.FestivalType | None, Query(description="축제 유형")] = None,
    status: Annotated[s.Status | None, Query(description="판정 상태")] = None,
) -> s.FestivalListResponse:
    """조건은 모두 선택입니다. 비우면 전체를 최근 축제부터 돌려줍니다."""
    query = festival_query()
    if city:
        query = query.where(Festival.city == city)
    if year:
        query = query.where(Festival.year == year)
    if type:
        query = query.where(Festival.type == type)
    items = [to_item(f, category) for f in session.scalars(query)]
    if status:
        items = [item for item in items if item.status == status]
    return s.FestivalListResponse(**meta(summary), items=items)


@router.get("/festivals/{event_id}", tags=["축제"], summary="A-03 축제 상세", responses=NOT_FOUND)
def get_festival(
    session: SessionDep,
    summary: SummaryDep,
    event_id: Annotated[str, Path(description="축제 ID", examples=["수원-수원화성문화제-2025"])],
) -> s.FestivalDetailResponse:
    """예산 검토서(S-03)와 축제 돌아보기(S-04)에 쓰는 값입니다. 분석 전인 축제는 목록이 비어 있습니다."""
    festival = session.get(Festival, event_id)
    if festival is None:
        raise HTTPException(404, "없는 축제입니다.")
    body = s.FestivalDetailBody.model_validate(festival, extra="ignore")
    return s.FestivalDetailResponse(**meta(summary), festival=to_item(festival), **body.model_dump())


@router.get("/similar-festivals", tags=["새 축제 계획"], summary="A-04 비슷한 지난 축제")
def find_similar(
    session: SessionDep,
    summary: SummaryDep,
    length: Annotated[s.Length | None, Query(description="short = 1~3일, week = 4~10일")] = None,
    season: Annotated[s.Season | None, Query(description="시작일 기준 계절")] = None,
    place: Annotated[s.Place | None, Query(description="dong = 동, eupmyeon = 읍·면")] = None,
    holiday: Annotated[bool | None, Query(description="공휴일과 겹치는지")] = None,
) -> s.SimilarResponse:
    """새 축제의 매출을 예측하지 않습니다. 조건이 같은 지난 축제의 결과를 모아서 보여 줍니다.

    장기 축제(11일 이상)는 빼고, 순증률 범위에는 `공개`와 `효과 불분명` 축제만 넣습니다.
    """
    query = festival_query().where(Festival.type != s.FestivalType.long)
    if length:
        wanted = s.FestivalType.weekend if length == s.Length.short else s.FestivalType.week
        query = query.where(Festival.type == wanted)
    if season:
        query = query.where(extract("month", Festival.start).in_(SEASON_MONTHS[season]))
    if place == s.Place.dong:
        query = query.where(Festival.main_dong_name.endswith("동"))
    elif place == s.Place.eupmyeon:
        query = query.where(
            or_(Festival.main_dong_name.endswith("읍"), Festival.main_dong_name.endswith("면"))
        )
    items = [to_item(f) for f in session.scalars(query)]
    if holiday is not None:
        items = [item for item in items if bool(item.holiday_overlap) == holiday]

    lifts = [
        i.lift_pct
        for i in items
        if i.lift_pct is not None and i.status in (s.Status.published, s.Status.unclear)
    ]
    budgets = [i.budget_mwon for i in items if i.budget_mwon is not None]
    return s.SimilarResponse(
        **meta(summary),
        count=len(items),
        analyzed_count=len(lifts),
        budget_median_mwon=median(budgets) if budgets else None,
        lift_min=min(lifts, default=None),
        lift_max=max(lifts, default=None),
        items=items,
    )


@router.get("/model-comparison", tags=["모델 비교"], summary="A-05 모델 비교")
def compare_models(session: SessionDep) -> s.ModelComparisonResponse:
    """축제가 없던 동네의 매출을 여러 모델로 예측하고, 실제 매출과 얼마나 달랐는지 비교한 값입니다.

    모델 비교 결과를 넣지 않았으면 503입니다.
    """
    try:
        body = session.scalar(select(ModelComparison.body))
    except (OperationalError, ProgrammingError):  # 이 표가 생기기 전에 적재한 DB
        body = None
    if body is None:
        raise HTTPException(503, "모델 비교 결과가 아직 적재되지 않았습니다.")
    data = s.ModelComparisonBody.model_validate(body)
    narrowest = [min(event.scores, key=lambda x: x.width).model for event in data.events]
    models = [
        s.ModelAverage(
            **model.model_dump(),
            **{
                field: fmean(getattr(event.scores[i], field) for event in data.events)
                for field in ("low", "high", "width", "daily_error")
            },
            best_count=narrowest.count(model.key),
        )
        for i, model in enumerate(data.models)
    ]
    by_id = {event.event_id: event for event in data.events}
    festivals = session.scalars(
        select(Festival)
        .where(Festival.event_id.in_(by_id))
        .order_by(Festival.start.desc(), Festival.event_id)
    )
    events = [
        s.ModelEvent(**by_id[f.event_id].model_dump(), name=f.name, city=f.city, year=f.year, start=f.start)
        for f in festivals
    ]
    return s.ModelComparisonResponse(
        test_count=sum(event.test_count for event in data.events), models=models, events=events
    )
