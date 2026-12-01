"""Data access for idea versions and their stored verdicts."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Idea, IdeaVersion, VerdictRow


class VerdictRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def idea_version(
        self, user_id: uuid.UUID, idea_id: uuid.UUID, version: int
    ) -> IdeaVersion | None:
        """The idea version, only if the idea belongs to this user."""
        stmt = (
            select(IdeaVersion)
            .join(Idea, Idea.id == IdeaVersion.idea_id)
            .where(Idea.id == idea_id, Idea.user_id == user_id, IdeaVersion.version == version)
        )
        return self._session.scalars(stmt).one_or_none()

    def current_verdict(
        self,
        version_id: uuid.UUID,
        profile_version: int,
        rubrics_version: str,
        engine_version: str,
    ) -> VerdictRow | None:
        """Latest verdict computed with exactly these versions (uses ix_verdicts_current)."""
        stmt = (
            select(VerdictRow)
            .where(
                VerdictRow.version_id == version_id,
                VerdictRow.profile_version == profile_version,
                VerdictRow.rubrics_version == rubrics_version,
                VerdictRow.engine_version == engine_version,
            )
            .order_by(VerdictRow.created_at.desc())
            .limit(1)
        )
        return self._session.scalars(stmt).one_or_none()
