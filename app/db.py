"""DB 연결. DATABASE_URL이 없으면 로컬 SQLite를 쓴다."""

import os
from collections.abc import Iterator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

LOCAL_URL = "sqlite:///local.db"


def make_engine(url: str | None = None) -> Engine:
    url = url or os.getenv("DATABASE_URL")
    if not url:
        if os.getenv("VERCEL"):
            raise RuntimeError("배포 환경에 DATABASE_URL이 없습니다.")
        url = LOCAL_URL
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url.removeprefix(prefix)
    # Neon은 쉬는 동안 연결을 끊고, 풀러를 거치면 prepared statement를 쓸 수 없다.
    return create_engine(url, pool_pre_ping=True, connect_args={"prepare_threshold": None})


engine = make_engine()


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
