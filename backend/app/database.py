from collections.abc import Generator
from contextlib import contextmanager
from functools import lru_cache
import json
import os
from uuid import UUID

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session, sessionmaker


class DatabaseNotConfigured(RuntimeError):
    pass


def apply_authenticated_database_context(
    session: Session,
    user_id: UUID,
    claims: dict[str, object],
) -> None:
    if session.bind is None or session.bind.dialect.name != "postgresql":
        return
    rls_claims = {**claims, "sub": str(user_id), "role": "authenticated"}
    session.execute(text("SET LOCAL ROLE authenticated"))
    _set_authenticated_claims(session, user_id, rls_claims)

    def apply_to_new_transaction(
        _session: Session, _transaction: object, connection: Connection
    ) -> None:
        connection.execute(text("SET LOCAL ROLE authenticated"))
        _set_authenticated_claims(connection, user_id, rls_claims)

    event.listen(session, "after_begin", apply_to_new_transaction)


def _set_authenticated_claims(
    executor: Session | Connection, user_id: UUID, claims: dict[str, object]
) -> None:
    executor.execute(
        text(
            "SELECT "
            "set_config('request.jwt.claim.sub', :user_id, true), "
            "set_config('request.jwt.claim.role', 'authenticated', true), "
            "set_config('request.jwt.claims', :claims, true), "
            "set_config('app.vinyasa_backend', 'true', true)"
        ),
        {"user_id": str(user_id), "claims": json.dumps(claims)},
    )


def _database_url() -> str:
    value = os.getenv("DATABASE_URL", "").strip()
    if not value:
        raise DatabaseNotConfigured("DATABASE_URL is not configured.")
    if value.startswith("postgres://"):
        value = "postgresql+psycopg://" + value[len("postgres://") :]
    elif value.startswith("postgresql://"):
        value = "postgresql+psycopg://" + value[len("postgresql://") :]
    return value


@lru_cache(maxsize=4)
def get_engine(database_url: str) -> Engine:
    options: dict[str, object] = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        options["connect_args"] = {"check_same_thread": False}
    else:
        options.update(
            pool_size=5,
            max_overflow=5,
            pool_timeout=10,
            connect_args={"connect_timeout": 10},
        )
    return create_engine(database_url, **options)


@lru_cache(maxsize=4)
def _session_factory(database_url: str) -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(database_url), expire_on_commit=False)


def create_session() -> Session:
    url = _database_url()
    return _session_factory(url)()


@contextmanager
def session_scope(
    user_id: UUID | None = None,
    claims: dict[str, object] | None = None,
) -> Generator[Session, None, None]:
    session = create_session()
    try:
        if user_id is not None:
            apply_authenticated_database_context(session, user_id, claims or {})
        yield session
    finally:
        session.close()


def get_database_session() -> Generator[Session, None, None]:
    session = create_session()
    try:
        yield session
    finally:
        session.close()
