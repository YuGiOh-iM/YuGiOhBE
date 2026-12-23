"""AI 결과 JSON을 DB에 넣는다.

    uv run python -m scripts.load_results sample

폴더 안의 summary.json, festivals.json, festival_types.json, festival_<event_id>.json을 읽는다.
기존 결과는 모두 지우고 새로 넣는다. 형식이 틀리면 DB를 건드리기 전에 멈춘다.
"""

import argparse
import json
from pathlib import Path

from pydantic import TypeAdapter
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app import models as m
from app import schemas as s
from app.db import make_engine


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_folder(folder: Path) -> tuple[s.SummaryResponse, list[s.FestivalInfo], list[s.DetailFile]]:
    summary = s.SummaryBody.model_validate(read_json(folder / "summary.json"))
    types = TypeAdapter(list[s.TypeEffect]).validate_python(read_json(folder / "festival_types.json"))
    festivals = TypeAdapter(list[s.FestivalInfo]).validate_python(read_json(folder / "festivals.json"))
    details = [
        s.DetailFile.model_validate(read_json(path))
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
    with_total = {d.event_id for d in details if any(r.category == s.ALL_CATEGORIES for r in d.results)}
    for event_id, value in status.items():
        if value in (s.Status.published, s.Status.unclear) and event_id not in with_total:
            problems.append(f"판정은 있는데 전체 업종 결과가 없습니다: {event_id}")
    if problems:
        raise ValueError("\n".join(problems))


def load(folder: Path, engine: Engine) -> int:
    summary, festivals, details = read_folder(folder)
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
                session.add(festival)
            session.flush()
    return len(festivals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI 결과 JSON을 DB에 넣는다. 기존 결과는 지운다.")
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    target = make_engine()
    count = load(args.folder, target)
    print(f"축제 {count}건을 {target.url.render_as_string(hide_password=True)}에 넣었습니다.")
