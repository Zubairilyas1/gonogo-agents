"""GitHub scout: repositories by topic, and their open feature requests.

All through the tool layer (M5), which adds the GitHub token from its own Secret:
  - repositories  search/repositories "topic:<t> stars:>=N", sorted by stars
  - feature requests  search/issues for open issues labelled as a feature request
    (enhancement, feature request, feature ...) in the most-starred repositories:
    missing-feature evidence

GitHub allows 30 searches a minute with a token (10 without), so the defaults stay
small. Forks and archived repositories are skipped: they are not products.
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from ..raw import Kind, RawItem
from ..tools_client import ToolsClient, ToolsError
from .hackernews import BAD_SHAPE, BudgetUsedUp, ScoutReport, logger, tolerant

SOURCE = "github"
SEARCH_REPOS = "https://api.github.com/search/repositories"
SEARCH_ISSUES = "https://api.github.com/search/issues"
DEFAULT_TOPICS = (
    "education",
    "productivity",
    "developer-tools",
    "note-taking",
    "personal-finance",
    "self-hosted",
)
# Projects name it differently; in GitHub search a comma means OR, so one query covers all.
FEATURE_LABELS = 'enhancement,"feature request",feature-request,feature,"type: feature"'


@dataclass
class GithubLimits:
    topics: Sequence[str] = field(default_factory=lambda: list(DEFAULT_TOPICS))
    repos_per_topic: int = 50  # one search page each
    min_stars: int = 50
    issue_repos: int = 10  # most-starred repositories whose feature requests are read
    repos_per_issue_query: int = 5  # "repo:a repo:b ..." in one search
    issues_per_query: int = 30


def parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def batches(items: Sequence[str], size: int) -> Iterator[list[str]]:
    for start in range(0, len(items), size):
        yield list(items[start : start + size])


class GithubScout:
    def __init__(self, tools: ToolsClient, limits: GithubLimits | None = None) -> None:
        self.tools = tools
        self.limits = limits or GithubLimits()
        self.report = ScoutReport()
        self._write: Callable[[RawItem], bool] = lambda item: True

    async def collect(self, write: Callable[[RawItem], bool]) -> ScoutReport:
        self._write = write
        try:
            repos = await self._repositories()
            await self._feature_requests(repos)
        except BudgetUsedUp:
            self.report.stopped_by_budget = True
        except BAD_SHAPE as exc:  # a whole listing in an odd shape: keep what we have
            self.report.failed += 1
            logger.warning("scout stopped early, unexpected data: %s", exc)
        return self.report

    async def search(
        self, query: str, per_page: int, write: Callable[[RawItem], bool]
    ) -> ScoutReport:
        """On demand: repositories that best match `query` (one search page)."""
        self._write = write
        try:
            params: dict[str, str | int] = {
                "q": f"{query} stars:>={self.limits.min_stars}",
                "per_page": per_page,
            }
            page, flags = await self._get(SEARCH_REPOS, params)
            for repo in (page or {}).get("items", []):
                self._repo(repo, flags)
        except BudgetUsedUp:
            self.report.stopped_by_budget = True
        except BAD_SHAPE as exc:  # a whole listing in an odd shape: keep what we have
            self.report.failed += 1
            logger.warning("scout stopped early, unexpected data: %s", exc)
        return self.report

    async def _get(self, url: str, params: dict[str, str | int]) -> tuple[Any, list[str]]:
        try:
            return await self.tools.get_json(url, params)
        except ToolsError as exc:
            if exc.error == "budget_exceeded":
                raise BudgetUsedUp from exc
            self.report.failed += 1  # e.g. 403 when GitHub's search limit is reached
            return None, []

    async def _repositories(self) -> list[str]:
        """Collect repositories; returns their full names, most stars first."""
        found: dict[str, int] = {}
        for topic in self.limits.topics:
            params: dict[str, str | int] = {
                "q": f"topic:{topic} stars:>={self.limits.min_stars}",
                "sort": "stars",
                "order": "desc",
                "per_page": self.limits.repos_per_topic,
            }
            page, flags = await self._get(SEARCH_REPOS, params)
            for repo in (page or {}).get("items", []):
                if self._repo(repo, flags):
                    found[repo["full_name"]] = int(repo.get("stargazers_count") or 0)
        return sorted(found, key=lambda name: (-found[name], name))

    @tolerant
    def _repo(self, repo: dict[str, Any], flags: list[str]) -> bool:
        """One repository as a raw item; False for forks and archived ones."""
        if repo.get("fork") or repo.get("archived"):
            self.report.skipped += 1
            return False
        description = (repo.get("description") or "").strip()
        topics = list(repo.get("topics") or [])
        self._emit(
            kind="repo",
            external_id=repo["full_name"],
            url=repo["html_url"],
            link=repo.get("homepage") or None,
            title=f"{repo['name']} - {description}" if description else repo["name"],
            text="\n".join(
                [description] + ([f"Topics: {', '.join(topics)}"] if topics else [])
            ).strip(),
            tags=["repo", *topics],
            score=repo.get("stargazers_count"),
            comment_count=repo.get("open_issues_count"),
            published_at=parse_time(repo.get("created_at")),
            flags=flags,
        )
        return True

    async def _feature_requests(self, repos: list[str]) -> None:
        top = repos[: self.limits.issue_repos]
        for group in batches(top, self.limits.repos_per_issue_query):
            in_repos = " ".join(f"repo:{r}" for r in group)
            params: dict[str, str | int] = {
                "q": f"{in_repos} is:issue is:open label:{FEATURE_LABELS}",
                "sort": "reactions",
                "order": "desc",
                "per_page": self.limits.issues_per_query,
            }
            page, flags = await self._get(SEARCH_ISSUES, params)
            for issue in (page or {}).get("items", []):
                self._issue(issue, flags)

    @tolerant
    def _issue(self, issue: dict[str, Any], flags: list[str]) -> None:
        repo = "/".join(str(issue.get("repository_url", "")).rsplit("/", 2)[-2:])
        labels = [str(label.get("name", "")) for label in issue.get("labels") or []]
        self._emit(
            kind="issue",
            external_id=f"{repo}#{issue['number']}",
            url=issue["html_url"],
            title=issue.get("title") or "",
            text=(issue.get("body") or "").strip(),
            tags=["feature_request", *labels],
            score=(issue.get("reactions") or {}).get("total_count"),
            comment_count=issue.get("comments"),
            parent_id=repo,
            published_at=parse_time(issue.get("created_at")),
            flags=flags,
        )

    def _emit(self, kind: Kind, external_id: str, url: str, **fields: Any) -> None:
        item = RawItem(
            source=SOURCE,
            kind=kind,
            external_id=external_id,
            url=url,
            fetched_at=datetime.now(UTC),
            run_id=self.tools.run_id,
            **fields,
        )
        if self._write(item):
            self.report.items += 1
            self.report.by_kind[kind] += 1
