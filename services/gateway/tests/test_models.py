import uuid
from decimal import Decimal

import pytest
from gonogo_contracts import Dimension
from sqlalchemy import UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.db import (
    Base,
    DimensionScoreRow,
    Idea,
    IdeaVersion,
    Profile,
    User,
    VerdictRow,
)

TABLES = {
    "users",
    "profiles",
    "ideas",
    "idea_versions",
    "verdicts",
    "dimension_scores",
    "approvals",
    "traces_index",
    "conversations",
}


# --- schema shape (no database needed) ------------------------------------------


def test_all_guide_tables_exist() -> None:
    assert set(Base.metadata.tables) == TABLES


def test_every_foreign_key_is_indexed() -> None:
    for table in Base.metadata.tables.values():
        indexed = {tuple(c.name for c in ix.columns)[0] for ix in table.indexes}
        indexed |= {c.name for c in table.primary_key.columns}
        # A unique constraint's leading column is indexed too.
        indexed |= {
            next(iter(uq.columns)).name
            for uq in table.constraints
            if isinstance(uq, UniqueConstraint)
        }
        for fk in table.foreign_keys:
            assert fk.parent.name in indexed, f"{table.name}.{fk.parent.name} has no index"


@pytest.mark.parametrize("table", ["ideas", "approvals", "traces_index", "conversations"])
def test_user_history_index(table: str) -> None:
    indexes = {tuple(c.name for c in ix.columns) for ix in Base.metadata.tables[table].indexes}
    assert ("user_id", "created_at") in indexes


def test_dimension_check_uses_contract_values() -> None:
    checks = [
        str(c.sqltext)
        for c in Base.metadata.tables["dimension_scores"].constraints
        if hasattr(c, "sqltext")
    ]
    assert any(all(f"'{d.value}'" in c for d in Dimension) for c in checks)


# --- behaviour on a real Postgres --------------------------------------------------


def _user(session: Session, email: str = "a@nu.edu.pk") -> User:
    user = User(email=email, password_hash="x")
    session.add(user)
    session.flush()
    return user


def _profile(user: User, **overrides: object) -> Profile:
    data: dict[str, object] = {
        "user_id": user.id,
        "hours_per_week": 10,
        "weeks_available": 6,
        "team_size": 2,
        "compute": "laptop",
        "goal": "portfolio",
    }
    return Profile(**{**data, **overrides})


def _chain(session: Session) -> VerdictRow:
    user = _user(session)
    idea = Idea(user_id=user.id, title="Study planner", source="own")
    session.add(idea)
    session.flush()
    version = IdeaVersion(idea_id=idea.id, version=1, text="...", profile_version=1)
    session.add(version)
    session.flush()
    verdict = VerdictRow(
        version_id=version.id,
        run_id="run_1",
        profile_version=1,
        verdict="GO",
        stability="BORDERLINE",
        score=Decimal("70.50"),
        confidence=Decimal("0.840"),
        engine_version="m11@v1",
        rubrics_version="r1",
        weights_version="w1",
        payload={"verdict": "GO"},
    )
    session.add(verdict)
    session.flush()
    return verdict


@pytest.mark.db
def test_full_chain_round_trip(session: Session) -> None:
    verdict = _chain(session)
    session.add(
        DimensionScoreRow(
            verdict_id=verdict.id,
            dimension="competition",
            score=Decimal("2.0"),
            confidence=Decimal("0.8"),
            evidence_ids=["card_1#c1"],
            rubric_version="competition@v1",
        )
    )
    session.commit()
    row = session.scalars(select(VerdictRow)).one()
    assert row.idea_version.idea.user.email == "a@nu.edu.pk"
    assert row.scores[0].evidence_ids == ["card_1#c1"]
    assert row.created_at.tzinfo is not None


@pytest.mark.db
def test_duplicate_email_rejected(session: Session) -> None:
    _user(session)
    with pytest.raises(IntegrityError):
        _user(session)


@pytest.mark.db
def test_uppercase_email_rejected(session: Session) -> None:
    with pytest.raises(IntegrityError):
        _user(session, "A@nu.edu.pk")


@pytest.mark.db
@pytest.mark.parametrize(
    "bad", [{"hours_per_week": 0}, {"team_size": 11}, {"goal": "fun"}, {"compute": "tpu"}]
)
def test_profile_checks(session: Session, bad: dict[str, object]) -> None:
    user = _user(session)
    session.add(_profile(user, **bad))
    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.db
def test_unknown_verdict_label_rejected(session: Session) -> None:
    verdict = _chain(session)
    verdict.verdict = "MAYBE"
    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.db
def test_abstained_score_must_be_null(session: Session) -> None:
    verdict = _chain(session)
    session.add(
        DimensionScoreRow(
            verdict_id=verdict.id,
            dimension="risk",
            score=Decimal("3.0"),
            confidence=Decimal("0.2"),
            rubric_version="risk@v1",
            abstained=True,
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.db
def test_same_idea_version_twice_rejected(session: Session) -> None:
    verdict = _chain(session)
    session.add(
        IdeaVersion(
            idea_id=verdict.idea_version.idea_id, version=1, text="again", profile_version=1
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()


@pytest.mark.db
def test_deleting_user_cascades(session: Session) -> None:
    verdict = _chain(session)
    session.commit()
    user_id: uuid.UUID = verdict.idea_version.idea.user_id
    session.delete(session.get(User, user_id))
    session.commit()
    assert session.scalars(select(VerdictRow)).all() == []
    assert session.scalars(select(Idea)).all() == []
