"""Data access for a user's ideas, their versions and the verdicts on them."""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import Idea, IdeaVersion, VerdictRow


class IdeaRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def page(self, user_id: uuid.UUID, limit: int, offset: int) -> tuple[list[Idea], int]:
        """Newest first (served by ix_ideas_user_id_created_at), plus the total count."""
        stmt = (
            select(Idea)
            .where(Idea.user_id == user_id)
            .order_by(Idea.created_at.desc(), Idea.id.desc())
            .limit(limit)
            .offset(offset)
        )
        total = self._session.scalar(
            select(func.count()).select_from(Idea).where(Idea.user_id == user_id)
        )
        return list(self._session.scalars(stmt)), int(total or 0)

    def get_owned(self, user_id: uuid.UUID, idea_id: uuid.UUID) -> Idea | None:
        stmt = select(Idea).where(Idea.id == idea_id, Idea.user_id == user_id)
        return self._session.scalars(stmt).one_or_none()

    def versions(self, idea_id: uuid.UUID) -> list[IdeaVersion]:
        stmt = (
            select(IdeaVersion).where(IdeaVersion.idea_id == idea_id).order_by(IdeaVersion.version)
        )
        return list(self._session.scalars(stmt))

    def version(self, idea_id: uuid.UUID, number: int | None) -> IdeaVersion | None:
        """A given version, or the latest when number is None."""
        stmt = select(IdeaVersion).where(IdeaVersion.idea_id == idea_id)
        if number is None:
            stmt = stmt.order_by(IdeaVersion.version.desc()).limit(1)
        else:
            stmt = stmt.where(IdeaVersion.version == number)
        return self._session.scalars(stmt).one_or_none()

    def latest_versions(self, idea_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, IdeaVersion]:
        if not idea_ids:
            return {}
        stmt = (
            select(IdeaVersion)
            .where(IdeaVersion.idea_id.in_(idea_ids))
            .distinct(IdeaVersion.idea_id)
            .order_by(IdeaVersion.idea_id, IdeaVersion.version.desc())
        )
        return {v.idea_id: v for v in self._session.scalars(stmt)}

    def latest_verdicts(self, version_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, VerdictRow]:
        """Most recent verdict per idea version (one query, Postgres DISTINCT ON)."""
        if not version_ids:
            return {}
        stmt = (
            select(VerdictRow)
            .where(VerdictRow.version_id.in_(version_ids))
            .distinct(VerdictRow.version_id)
            .order_by(VerdictRow.version_id, VerdictRow.created_at.desc())
        )
        return {v.version_id: v for v in self._session.scalars(stmt)}

    def add_version(self, idea: Idea, text: str, profile_version: int) -> IdeaVersion:
        """Next version number for this idea (the unique constraint guards races)."""
        current = self._session.scalar(
            select(func.max(IdeaVersion.version)).where(IdeaVersion.idea_id == idea.id)
        )
        version = IdeaVersion(
            idea_id=idea.id,
            version=int(current or 0) + 1,
            text=text,
            profile_version=profile_version,
        )
        self._session.add(version)
        self._session.flush()
        return version
