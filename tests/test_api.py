import json
import os
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import get_session, make_engine
from app.main import app
from app.models import Base, ModelComparison
from scripts.load_results import current, load, main, read_folder

SAMPLE = Path(__file__).parent.parent / "sample"
AUTUMN = "수원-예시가을축제-2025"
KEYWORD = {"area": "혼잡·안전", "sentiment": "아쉬웠던 점", "keyword": "사람 많음·긴 줄", "count": 5}


def new_engine():
    # TEST_DATABASE_URL을 주면 같은 테스트를 PostgreSQL에서 돌린다. 그 DB의 표는 지워진다.
    if url := os.getenv("TEST_DATABASE_URL"):
        return make_engine(url)
    return create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})


@pytest.fixture
def engine():
    engine = new_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def empty_client(engine):
    def session():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[get_session] = session
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def client(empty_client, engine):
    load(SAMPLE, engine)
    return empty_client


def ids(response):
    assert response.status_code == 200, response.text
    return {item["event_id"] for item in response.json()["items"]}


def test_summary(client):
    body = client.get("/api/summary").json()
    assert body["model_version"] == "sample-0"
    assert body["featured_event_id"] == AUTUMN
    assert body["headline"] == "전후 비교는 효과를 부풀립니다"
    assert (body["placebo_low"], body["placebo_median"], body["placebo_high"]) == (-0.12, 0.04, 0.21)
    assert [t["type"] for t in body["types"]] == ["주말 단발형", "연휴·주간형", "전체"]


def test_not_loaded_is_503(empty_client):
    for path in ("/api/summary", "/api/festivals", "/api/similar-festivals"):
        assert empty_client.get(path).status_code == 503


def test_list_filters(client):
    assert len(ids(client.get("/api/festivals"))) == 6
    assert ids(client.get("/api/festivals", params={"city": "수원", "type": "주말 단발형"})) == {AUTUMN}
    assert ids(client.get("/api/festivals", params={"year": 2023})) == {"화성-예시바다축제-2023"}
    assert ids(client.get("/api/festivals", params={"status": "공개"})) == {AUTUMN}
    assert client.get("/api/festivals", params={"status": "없는상태"}).status_code == 422


def test_category_uses_its_own_result_and_status(client):
    items = client.get("/api/festivals", params={"category": "음식"}).json()["items"]
    by_id = {i["event_id"]: i for i in items}
    assert by_id["안산-예시음식축제-2024"]["status"] == "공개"
    assert by_id["안산-예시음식축제-2024"]["lift_pct"] == 0.15
    # 음식 결과가 없는 축제에 전체 판정이 붙지 않는다.
    assert by_id["화성-예시바다축제-2023"]["status"] is None
    assert by_id["화성-예시바다축제-2023"]["lift_pct"] is None
    assert by_id["수원-예시빛축제-2025"]["status"] == "장기"


def test_unknown_values_stay_null(client):
    festival = client.get("/api/festivals/용인-예시새축제-2025").json()["festival"]
    for key in ("status", "budget_mwon", "lift_pct", "lat", "main_dong_name"):
        assert festival[key] is None


def test_detail(client):
    body = client.get(f"/api/festivals/{AUTUMN}").json()
    assert [r["category"] for r in body["results"]] == ["전체", "음식", "소매"]
    assert len(body["daily"]) == 17
    # 매출액이 아니라 예측 평균을 1로 둔 비율이다.
    assert sum(d["predicted"] for d in body["daily"]) / 17 == pytest.approx(1, abs=0.001)
    assert body["overlaps"] and body["composition"]
    assert body["nearby"]["verdict"] == "구분 안 됨"
    # 인접 동을 계산하지 못한 축제와 분석 전 축제는 null
    for event_id in ("화성-예시바다축제-2023", "용인-예시새축제-2025"):
        assert client.get(f"/api/festivals/{event_id}").json()["nearby"] is None
    assert client.get("/api/festivals/없는축제").status_code == 404


def test_reviews(client):
    reviews = lambda event_id: client.get(f"/api/festivals/{event_id}").json()["reviews"]  # noqa: E731
    full = reviews(AUTUMN)
    assert (full["count"], full["verdict"]) == (20, "엇갈림")
    assert full["keywords"][0] == {
        "area": "콘텐츠·만족",
        "sentiment": "좋았던 점",
        "keyword": "체험이 다양하고 재미있음",
        "count": 8,
    }
    few = reviews("안산-예시음식축제-2024")
    assert (few["count"], few["verdict"], few["keywords"]) == (6, None, [])
    # 모은 후기가 없는 축제와 분석 전 축제는 null
    assert reviews("화성-예시바다축제-2023") is None
    assert reviews("용인-예시새축제-2025") is None


def test_results_without_reviews_still_load(empty_client, engine, tmp_path):
    folder = tmp_path / "results"
    shutil.copytree(SAMPLE, folder)
    path = folder / f"festival_{AUTUMN}.json"
    body = json.loads(path.read_text("utf-8"))
    del body["reviews"]
    path.write_text(json.dumps(body), "utf-8")
    load(folder, engine)
    assert empty_client.get(f"/api/festivals/{AUTUMN}").json()["reviews"] is None


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"count": 21}, "합"),
        ({"verdict": None}, "verdict"),
        ({"count": 9, "positive_count": 0, "tie_count": 2}, "10건보다 적으면"),
        ({"keywords": [KEYWORD | {"count": 21}]}, "전체 후기 수"),
        ({"keywords": [KEYWORD, KEYWORD]}, "두 번"),
        ({"keywords": [KEYWORD | {"url": "https://example.com"}]}, "url"),
    ],
)
def test_bad_reviews_are_rejected(tmp_path, change, message):
    folder = tmp_path / "results"
    shutil.copytree(SAMPLE, folder)
    path = folder / f"festival_{AUTUMN}.json"
    body = json.loads(path.read_text("utf-8"))
    body["reviews"] |= change
    path.write_text(json.dumps(body), "utf-8")
    with pytest.raises(ValueError, match=message):
        read_folder(folder)


def test_similar(client):
    everything = client.get("/api/similar-festivals").json()
    assert everything["count"] == 5  # 장기 제외
    assert everything["analyzed_count"] == 3
    assert (everything["lift_min"], everything["lift_max"]) == (-0.02, 0.1)
    assert everything["budget_median_mwon"] == 1500

    get = lambda **params: ids(client.get("/api/similar-festivals", params=params))  # noqa: E731
    assert get(length="week") == {"안산-예시음식축제-2024"}
    assert get(season="summer") == {"화성-예시바다축제-2023"}
    assert get(place="eupmyeon") == {"화성-예시바다축제-2023"}
    assert get(holiday=True) == {"안산-예시음식축제-2024"}

    none = client.get("/api/similar-festivals", params={"season": "winter"}).json()
    assert none["count"] == 0
    assert none["lift_min"] is None and none["budget_median_mwon"] is None


@pytest.mark.parametrize("broken", ["unknown_field", "missing_detail", "won_in_daily", "not_normalized"])
def test_bad_files_keep_old_results(client, engine, tmp_path, broken):
    folder = tmp_path / "results"
    shutil.copytree(SAMPLE, folder)
    if broken == "unknown_field":
        path = folder / "summary.json"
        path.write_text(json.dumps(json.loads(path.read_text("utf-8")) | {"new_field": 1}), "utf-8")
    elif broken == "won_in_daily":
        path = folder / f"festival_{AUTUMN}.json"
        body = json.loads(path.read_text("utf-8"))
        body["daily"][0]["actual"] = 1_010_000_000
        path.write_text(json.dumps(body), "utf-8")
    elif broken == "not_normalized":
        path = folder / f"festival_{AUTUMN}.json"
        body = json.loads(path.read_text("utf-8"))
        for day in body["daily"]:
            day["predicted"] *= 10
        path.write_text(json.dumps(body), "utf-8")
    else:
        (folder / f"festival_{AUTUMN}.json").unlink()
    with pytest.raises(ValueError):
        load(folder, engine)
    assert len(ids(client.get("/api/festivals"))) == 6


def test_check_only_does_not_touch_db(monkeypatch, capsys):
    monkeypatch.setattr("scripts.load_results.make_engine", lambda: pytest.fail("DB에 연결했다"))
    main([str(SAMPLE), "--check"])
    assert "축제 6건" in capsys.readouterr().out


def test_broken_file_is_named(tmp_path):
    folder = tmp_path / "results"
    shutil.copytree(SAMPLE, folder)
    (folder / "summary.json").write_text("{}", "utf-8")
    with pytest.raises(SystemExit, match="summary.json"):
        main([str(folder)])


class Remote:
    """배포 DB처럼 주소가 있는 연결. 나머지는 테스트 DB를 그대로 쓴다."""

    class url:
        host = "db.example"
        database = "test"


@pytest.mark.parametrize(("answer", "loaded"), [("n", False), ("", False), ("y", True)])
def test_remote_db_asks_first(monkeypatch, answer, loaded):
    calls = []
    monkeypatch.setattr("scripts.load_results.make_engine", lambda: Remote)
    monkeypatch.setattr("scripts.load_results.current", lambda engine: "sample-0, 축제 6건")
    monkeypatch.setattr("scripts.load_results.load", lambda folder, engine: calls.append(folder))
    monkeypatch.setattr("builtins.input", lambda _: answer)
    if loaded:
        main([str(SAMPLE)])
    else:
        with pytest.raises(SystemExit):
            main([str(SAMPLE)])
    assert bool(calls) is loaded


def test_current(engine):
    assert current(engine) == "없음"
    load(SAMPLE, engine)
    assert current(engine) == "sample-0, 축제 6건"


def test_model_comparison(client):
    body = client.get("/api/model-comparison").json()
    assert body["test_count"] == 330
    team, chronos, _ = body["models"]
    assert team["is_official"] and team["best_count"] == 2 and chronos["best_count"] == 1
    assert team["daily_error"] == pytest.approx(0.16 / 3)
    assert [e["year"] for e in body["events"]] == [2025, 2024, 2023]
    assert body["events"][0]["name"] == "예시가을축제"


def test_model_comparison_is_optional(empty_client, engine, tmp_path):
    folder = tmp_path / "results"
    shutil.copytree(SAMPLE, folder)
    (folder / "models.json").unlink()
    load(folder, engine)
    assert empty_client.get("/api/summary").status_code == 200
    assert empty_client.get("/api/model-comparison").status_code == 503


def test_model_comparison_without_table_is_503(client, engine):
    """이 표가 생기기 전에 적재한 배포 DB에서도 나머지 화면은 그대로 열린다."""
    ModelComparison.__table__.drop(engine)
    assert client.get("/api/model-comparison").status_code == 503
    assert client.get("/api/festivals").status_code == 200


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d["events"][0].update(event_id="없는-축제-2025"), "목록에 없습니다"),
        (lambda d: d["events"][0]["scores"].reverse(), "순서가 다릅니다"),
        (lambda d: d["models"][1].update(is_official=True), "하나여야"),
    ],
)
def test_bad_models_are_rejected(client, engine, tmp_path, change, message):
    folder = tmp_path / "results"
    shutil.copytree(SAMPLE, folder)
    data = json.loads((folder / "models.json").read_text(encoding="utf-8"))
    change(data)
    (folder / "models.json").write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load(folder, engine)
    assert client.get("/api/model-comparison").json()["test_count"] == 330


def test_swagger(client):
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths) == {
        "/api/summary",
        "/api/festivals",
        "/api/festivals/{event_id}",
        "/api/similar-festivals",
        "/api/model-comparison",
    }
