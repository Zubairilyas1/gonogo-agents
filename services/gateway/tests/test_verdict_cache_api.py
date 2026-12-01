from collections.abc import Iterator
from typing import Any

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from src.db import Base
from src.main import create_app

from .conftest import make_settings
from .verdict_helpers import add_idea, add_verdict

pytestmark = pytest.mark.db

PROFILE: dict[str, Any] = {
    "hours_per_week": 10,
    "weeks_available": 6,
    "team_size": 2,
    "compute": "laptop",
    "goal": "portfolio",
}


def _login(client: TestClient, email: str = "zubair@nu.edu.pk") -> tuple[dict[str, str], str]:
    creds = {"email": email, "password": "a-strong-password"}
    user_id = client.post("/auth/register", json=creds).json()["id"]
    token = client.post("/auth/login", json=creds).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, user_id


def _url(idea_id: object) -> str:
    return f"/ideas/{idea_id}/versions/1/verdict"


def test_miss_then_hit(client: TestClient, engine: Engine) -> None:
    h, uid = _login(client)
    client.put("/profile", json=PROFILE, headers=h)
    idea_id, version_id = add_idea(engine, uid)
    add_verdict(engine, version_id, profile_version=1)

    first = client.get(_url(idea_id), headers=h)
    assert first.status_code == 200
    assert first.headers["X-Cache"] == "MISS"
    assert first.json()["cache_hit"] is False
    assert first.json()["verdict"]["score"] == 70.5

    second = client.get(_url(idea_id), headers=h)
    assert second.headers["X-Cache"] == "HIT"
    assert second.json()["cache_hit"] is True
    assert second.json()["verdict"] == first.json()["verdict"]


def test_profile_change_causes_miss(client: TestClient, engine: Engine) -> None:
    h, uid = _login(client)
    client.put("/profile", json=PROFILE, headers=h)
    idea_id, version_id = add_idea(engine, uid)
    add_verdict(engine, version_id, profile_version=1)
    client.get(_url(idea_id), headers=h)  # warm the cache
    assert client.get(_url(idea_id), headers=h).headers["X-Cache"] == "HIT"

    client.put("/profile", json={**PROFILE, "goal": "startup"}, headers=h)  # version 2
    stale = client.get(_url(idea_id), headers=h)
    # The old verdict is not served: miss, and no verdict exists for profile v2 yet.
    assert stale.status_code == 404
    assert stale.headers["X-Cache"] == "MISS"

    add_verdict(engine, version_id, profile_version=2, score=73.5)  # re-validated
    fresh = client.get(_url(idea_id), headers=h)
    assert fresh.headers["X-Cache"] == "MISS"
    assert fresh.json()["verdict"]["score"] == 73.5
    assert client.get(_url(idea_id), headers=h).headers["X-Cache"] == "HIT"


@pytest.fixture
def client_r2(engine: Engine, fake_redis: "fakeredis.FakeRedis") -> Iterator[TestClient]:
    """Same database and Redis, but the rubric version in force is now r2."""
    Base.metadata.create_all(engine)
    app = create_app(make_settings(rubrics_version="r2"), redis_client=fake_redis)
    with TestClient(app) as c:
        yield c


def test_rubric_change_causes_miss(
    client: TestClient, client_r2: TestClient, engine: Engine
) -> None:
    h, uid = _login(client)
    client.put("/profile", json=PROFILE, headers=h)
    idea_id, version_id = add_idea(engine, uid)
    add_verdict(engine, version_id, profile_version=1, rubrics="r1")
    client.get(_url(idea_id), headers=h)
    assert client.get(_url(idea_id), headers=h).headers["X-Cache"] == "HIT"

    r = client_r2.get(_url(idea_id), headers=h)
    assert r.status_code == 404  # r1 verdict is stale under rubric r2
    assert r.headers["X-Cache"] == "MISS"

    add_verdict(engine, version_id, profile_version=1, rubrics="r2", score=68.0)
    assert client_r2.get(_url(idea_id), headers=h).headers["X-Cache"] == "MISS"
    hit = client_r2.get(_url(idea_id), headers=h)
    assert hit.headers["X-Cache"] == "HIT"
    assert hit.json()["verdict"]["versions"]["rubrics"] == "r2"


def test_other_users_idea_is_404(client: TestClient, engine: Engine) -> None:
    _, owner = _login(client)
    h_other, _ = _login(client, "sami@nu.edu.pk")
    client.put("/profile", json=PROFILE, headers=h_other)
    idea_id, version_id = add_idea(engine, owner)
    add_verdict(engine, version_id, profile_version=1)
    r = client.get(_url(idea_id), headers=h_other)
    assert r.status_code == 404
    assert r.json()["detail"] == "idea version not found"


def test_no_profile_is_409(client: TestClient, engine: Engine) -> None:
    h, uid = _login(client)
    idea_id, _ = add_idea(engine, uid)
    assert client.get(_url(idea_id), headers=h).status_code == 409


def test_needs_login(client: TestClient) -> None:
    assert client.get(_url("00000000-0000-0000-0000-000000000000")).status_code == 401


def test_redis_down_still_serves_from_postgres(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    settings = make_settings(redis_url="redis://127.0.0.1:1/0")  # nothing listens there
    with TestClient(create_app(settings)) as c:
        h, uid = _login(c)
        c.put("/profile", json=PROFILE, headers=h)
        idea_id, version_id = add_idea(engine, uid)
        add_verdict(engine, version_id, profile_version=1)
        for _ in range(2):  # never a HIT, never an error
            r = c.get(_url(idea_id), headers=h)
            assert r.status_code == 200
            assert r.headers["X-Cache"] == "MISS"
