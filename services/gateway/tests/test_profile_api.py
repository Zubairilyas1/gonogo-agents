from typing import Any

import pytest
from fastapi.testclient import TestClient
from gonogo_contracts import StudentProfile

from src.schemas import ProfileIn

PROFILE: dict[str, Any] = {
    "skills": ["python", "fastapi"],
    "hours_per_week": 10,
    "weeks_available": 6,
    "team_size": 2,
    "compute": "laptop",
    "goal": "portfolio",
    "interests": ["edtech"],
}


def test_profile_fields_match_contract() -> None:
    """ProfileIn must stay StudentProfile minus user_id."""
    assert set(ProfileIn.model_fields) == set(StudentProfile.model_fields) - {"user_id"}


def _auth(client: TestClient, email: str = "zubair@nu.edu.pk") -> dict[str, str]:
    creds = {"email": email, "password": "a-strong-password"}
    assert client.post("/auth/register", json=creds).status_code == 201
    token = client.post("/auth/login", json=creds).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.db
def test_profile_round_trip(client: TestClient) -> None:
    h = _auth(client)
    assert client.get("/profile", headers=h).status_code == 404

    created = client.put("/profile", json=PROFILE, headers=h)
    assert created.status_code == 201
    body = created.json()
    assert body["version"] == 1
    assert body["hours_per_week"] == 10

    got = client.get("/profile", headers=h).json()
    assert {k: got[k] for k in PROFILE} == PROFILE
    assert got["user_id"] == client.get("/auth/me", headers=h).json()["id"]
    # The response is a valid StudentProfile (plus version and updated_at).
    StudentProfile.model_validate(
        {k: v for k, v in got.items() if k in StudentProfile.model_fields}
    )


@pytest.mark.db
def test_change_bumps_version_and_same_put_does_not(client: TestClient) -> None:
    h = _auth(client)
    client.put("/profile", json=PROFILE, headers=h)

    same = client.put("/profile", json=PROFILE, headers=h)
    assert same.status_code == 200
    assert same.json()["version"] == 1

    changed = client.put("/profile", json={**PROFILE, "goal": "startup"}, headers=h)
    assert changed.json()["version"] == 2
    assert changed.json()["goal"] == "startup"
    assert changed.json()["updated_at"] >= same.json()["updated_at"]

    again = client.put("/profile", json={**PROFILE, "goal": "startup", "team_size": 3}, headers=h)
    assert again.json()["version"] == 3


@pytest.mark.db
@pytest.mark.parametrize(
    "bad",
    [
        {"hours_per_week": 0},
        {"hours_per_week": 81},
        {"weeks_available": 53},
        {"team_size": 11},
        {"goal": "fun"},
        {"compute": "tpu"},
        {"user_id": "someone-else"},
        {"skills": ["x"] * 51},
    ],
)
def test_invalid_profile_is_422(client: TestClient, bad: dict[str, Any]) -> None:
    h = _auth(client)
    assert client.put("/profile", json={**PROFILE, **bad}, headers=h).status_code == 422


@pytest.mark.db
def test_profile_needs_login(client: TestClient) -> None:
    assert client.get("/profile").status_code == 401
    assert client.put("/profile", json=PROFILE).status_code == 401


@pytest.mark.db
def test_users_only_see_their_own_profile(client: TestClient) -> None:
    zubair = _auth(client)
    sami = _auth(client, "sami@nu.edu.pk")
    client.put("/profile", json=PROFILE, headers=zubair)
    assert client.get("/profile", headers=sami).status_code == 404
