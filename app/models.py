"""DB 표. AI 결과 JSON을 그대로 옮긴 것이라 언제든 다시 적재할 수 있다."""

import datetime as dt

from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Festival(Base):
    __tablename__ = "festival"

    event_id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    city: Mapped[str] = mapped_column(index=True)
    year: Mapped[int] = mapped_column(index=True)
    start: Mapped[dt.date]
    end: Mapped[dt.date]
    days: Mapped[int]
    type: Mapped[str]
    main_dong_name: Mapped[str | None]
    lat: Mapped[float | None]
    lon: Mapped[float | None]
    holiday_overlap: Mapped[list[str]] = mapped_column(JSON)
    long_event_overlap: Mapped[list[str]] = mapped_column(JSON)
    budget_mwon: Mapped[float | None]
    status: Mapped[str | None]
    status_reason: Mapped[str | None]
    data_start: Mapped[dt.date]
    data_end: Mapped[dt.date]

    results: Mapped[list["Result"]] = relationship(order_by="Result.id")
    daily: Mapped[list["Daily"]] = relationship(order_by="Daily.date")
    composition: Mapped[list["Composition"]] = relationship(order_by="Composition.id")
    nearby: Mapped["Nearby | None"] = relationship()
    overlaps: Mapped[list["Overlap"]] = relationship(order_by="Overlap.id")
    reviews: Mapped["Reviews | None"] = relationship()


class Result(Base):
    __tablename__ = "result"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("festival.event_id"), index=True)
    category: Mapped[str]
    status: Mapped[str]
    naive_pct: Mapped[float]
    lift_pct: Mapped[float]
    lift_low: Mapped[float]
    lift_high: Mapped[float]
    p_value: Mapped[float | None]


class Daily(Base):
    __tablename__ = "daily"

    event_id: Mapped[str] = mapped_column(ForeignKey("festival.event_id"), primary_key=True)
    date: Mapped[dt.date] = mapped_column(primary_key=True)
    actual: Mapped[float]
    predicted: Mapped[float]
    low: Mapped[float]
    high: Mapped[float]


class Composition(Base):
    __tablename__ = "composition"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("festival.event_id"), index=True)
    kind: Mapped[str]
    label: Mapped[str]
    before: Mapped[float]
    during: Mapped[float]


class Nearby(Base):
    __tablename__ = "nearby"

    event_id: Mapped[str] = mapped_column(ForeignKey("festival.event_id"), primary_key=True)
    change_pct: Mapped[float]
    change_low: Mapped[float]
    change_high: Mapped[float]
    verdict: Mapped[str]
    combined_pct: Mapped[float]
    combined_low: Mapped[float]
    combined_high: Mapped[float]


class Overlap(Base):
    __tablename__ = "overlap"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey("festival.event_id"), index=True)
    kind: Mapped[str]
    start: Mapped[dt.date | None]
    end: Mapped[dt.date | None]
    note: Mapped[str]
    source_url: Mapped[str | None]


class Reviews(Base):
    __tablename__ = "reviews"

    event_id: Mapped[str] = mapped_column(ForeignKey("festival.event_id"), primary_key=True)
    model_version: Mapped[str]
    count: Mapped[int]
    positive_count: Mapped[int]
    tie_count: Mapped[int]
    negative_count: Mapped[int]
    no_opinion_count: Mapped[int]
    verdict: Mapped[str | None]
    keywords: Mapped[list[dict]] = mapped_column(JSON)


class Summary(Base):
    __tablename__ = "summary"

    model_version: Mapped[str] = mapped_column(primary_key=True)
    body: Mapped[dict] = mapped_column(JSON)


class ModelComparison(Base):
    __tablename__ = "model_comparison"

    id: Mapped[int] = mapped_column(primary_key=True)
    body: Mapped[dict] = mapped_column(JSON)
