"""AI 결과 JSON을 DB에 넣는다.

    uv run python -m scripts.load_results sample                       # 내 컴퓨터의 local.db
    uv run python -m scripts.load_results data --check                 # 파일 검사만
    uv run --env-file .env python -m scripts.load_results data         # 배포 DB

폴더 안의 summary.json, festivals.json, festival_types.json, festival_<event_id>.json을 읽는다.
models.json(모델 비교)은 있을 때만 읽는다.
기존 결과는 모두 지우고 새로 넣는다. 형식이 틀리면 DB를 건드리기 전에 멈춘다.
배포 DB에 넣을 때는 지금 든 결과를 보여 주고 한 번 묻는다. --yes를 붙이면 묻지 않는다.
"""

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import Engine, func, inspect, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import models as m
from app import schemas as s
from app.db import make_engine

# 날짜별 비율은 예측 평균이 1.0이어야 한다. 반올림 때문에 생기는 차이만 허용한다.
DAILY_MEAN_TOLERANCE = 0.005


def read(path: Path, kind: Any):
    """JSON 파일을 읽어 형식을 검사한다. 틀리면 어느 파일인지 알려 준다."""
    try:
        return TypeAdapter(kind).validate_python(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        raise ValueError(f"파일이 없습니다: {path}") from None
    except ValidationError as error:
        lines = [f"  {'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors()[:10]]
        if error.error_count() > 10:
            lines.append(f"  외 {error.error_count() - 10}개")
        raise ValueError("\n".join([f"{path.name}의 형식이 다릅니다.", *lines])) from None
    except ValueError as error:
        raise ValueError(f"{path.name}을 읽지 못했습니다: {error}") from None


def read_models(folder: Path, festivals: list[s.FestivalInfo]) -> s.ModelComparisonBody | None:
    path = folder / "models.json"
    if not path.exists():
        return None
    models = read(path, s.ModelComparisonBody)
    if lost := {e.event_id for e in models.events} - {f.event_id for f in festivals}:
        raise ValueError(f"models.json의 축제가 목록에 없습니다: {', '.join(sorted(lost))}")
    return models


def read_folder(folder: Path) -> tuple[s.SummaryResponse, list[s.FestivalInfo], list[s.DetailFile]]:
    summary = read(folder / "summary.json", s.SummaryBody)
    types = read(folder / "festival_types.json", list[s.TypeEffect])
    festivals = read(folder / "festivals.json", list[s.FestivalInfo])
    details = [
        read(path, s.DetailFile)
        for path in sorted(folder.glob("festival_*.json"))
        if path.name != "festival_types.json"
    ]
    check(summary, festivals, details)
    return s.SummaryResponse(**summary.model_dump(), types=types), festivals, details


def check(summary: s.SummaryBody, festivals: list[s.FestivalInfo], details: list[s.DetailFile]) -> None:
    status = {f.event_id: f.status for f in festivals}
    problems = []
    if len(status) != len(festivals):
        problems.append("festivals.json에 같은 event_id가 두 번 있습니다.")
    if summary.featured_event_id is not None and summary.featured_event_id not in status:
        problems.append(f"대표 축제가 목록에 없습니다: {summary.featured_event_id}")
    for detail in details:
        if detail.event_id not in status:
            problems.append(f"상세 파일의 축제가 목록에 없습니다: {detail.event_id}")
            continue
        total = next((r for r in detail.results if r.category == s.ALL_CATEGORIES), None)
        if total and total.status != status[detail.event_id]:
            problems.append(f"목록과 상세의 판정이 다릅니다: {detail.event_id}")
        if detail.daily:
            mean = sum(d.predicted for d in detail.daily) / len(detail.daily)
            if abs(mean - 1) > DAILY_MEAN_TOLERANCE:
                problems.append(f"날짜별 predicted의 평균이 1.0이 아닙니다({mean:.3f}): {detail.event_id}")
    with_total = {d.event_id for d in details if any(r.category == s.ALL_CATEGORIES for r in d.results)}
    for event_id, value in status.items():
        if value in (s.Status.published, s.Status.unclear) and event_id not in with_total:
            problems.append(f"판정은 있는데 전체 업종 결과가 없습니다: {event_id}")
    if problems:
        raise ValueError("\n".join(problems))


def load(folder: Path, engine: Engine) -> int:
    summary, festivals, details = read_folder(folder)
    comparison = read_models(folder, festivals)
    by_id = {d.event_id: d for d in details}
    with engine.begin() as connection:
        m.Base.metadata.drop_all(connection)
        m.Base.metadata.create_all(connection)
        with Session(connection) as session:
            session.add(m.Summary(model_version=summary.model_version, body=summary.model_dump(mode="json")))
            for info in festivals:
                festival = m.Festival(**info.model_dump())
                if detail := by_id.get(info.event_id):
                    festival.results = [m.Result(**x.model_dump()) for x in detail.results]
                    festival.daily = [m.Daily(**x.model_dump()) for x in detail.daily]
                    festival.composition = [m.Composition(**x.model_dump()) for x in detail.composition]
                    festival.nearby = m.Nearby(**detail.nearby.model_dump()) if detail.nearby else None
                    festival.overlaps = [m.Overlap(**x.model_dump()) for x in detail.overlaps]
                    festival.reviews = (
                        m.Reviews(**detail.reviews.model_dump(mode="json")) if detail.reviews else None
                    )
                session.add(festival)
            if comparison:
                session.add(m.ModelComparison(body=comparison.model_dump(mode="json")))
            session.flush()
    return len(festivals)


def current(engine: Engine) -> str:
    """지금 DB에 든 결과를 한 줄로 쓴다."""
    tables = inspect(engine).get_table_names()
    if m.Summary.__tablename__ not in tables or m.Festival.__tablename__ not in tables:
        return "없음"
    with engine.connect() as connection:
        version = connection.scalar(select(m.Summary.model_version))
        count = connection.scalar(select(func.count(m.Festival.event_id)))
    return f"{version}, 축제 {count}건" if version else "없음"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="AI 결과 JSON을 DB에 넣는다. 기존 결과는 지운다.")
    parser.add_argument("folder", type=Path, help="결과 JSON이 든 폴더")
    parser.add_argument("--check", action="store_true", help="파일만 검사하고 DB에는 넣지 않는다")
    parser.add_argument("--yes", action="store_true", help="묻지 않고 넣는다")
    args = parser.parse_args(argv)

    try:
        summary, festivals, _ = read_folder(args.folder)
        comparison = read_models(args.folder, festivals)
    except ValueError as error:
        raise SystemExit(f"{error}\n\nDB는 바꾸지 않았습니다.") from None
    counts = Counter(f.status.value if f.status else "분석 전" for f in festivals)
    print(f"새 결과: {summary.model_version}, 축제 {len(festivals)}건")
    print("  " + ", ".join(f"{name} {count}" for name, count in counts.most_common()))
    print(f"  모델 비교 {len(comparison.events)}건" if comparison else "  모델 비교 없음")
    if args.check:
        print("파일에 문제가 없습니다. DB에는 넣지 않았습니다.")
        return

    target = make_engine()
    try:
        print(f"넣을 DB: {target.url.host or target.url.database}")
        print(f"지금 든 결과: {current(target)}")
        if target.url.host and not args.yes:
            try:
                answer = input("지금 든 결과를 지우고 새로 넣습니다. 계속하려면 y를 누르세요: ")
            except EOFError:
                answer = ""
            if answer.strip().lower() != "y":
                raise SystemExit("넣지 않았습니다.")
        load(args.folder, target)
    except OperationalError as error:
        raise SystemExit(
            f"DB에 연결하지 못했습니다. .env의 DATABASE_URL을 확인하세요.\n{error.orig}"
        ) from None
    print("넣었습니다.")


if __name__ == "__main__":
    main()
