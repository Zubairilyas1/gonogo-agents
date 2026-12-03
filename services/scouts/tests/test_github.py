"""GitHub scout against a fake tool layer that plays GitHub's search API."""

import io
import json
from typing import Any

import httpx
from gonogo_contracts import TraceRecord
from gonogo_tracing import TraceClient

from src.raw import RawItem
from src.sources.github import SEARCH_ISSUES, SEARCH_REPOS, GithubLimits, GithubScout
from src.tools_client import ToolsClient

TOOLS = "http://tools:8000"


def repo(name: str, stars: int, topics: list[str], **extra: Any) -> dict[str, Any]:
    owner, short = name.split("/")
    return {
        "full_name": name,
        "name": short,
        "description": f"{short} helps students",
        "html_url": f"https://github.com/{name}",
        "homepage": f"https://{short}.example.com",
        "stargazers_count": stars,
        "open_issues_count": 4,
        "topics": topics,
        "created_at": "2025-05-01T10:00:00Z",
        "fork": False,
        "archived": False,
        **extra,
    }


REPOS = {
    "education": [
        repo("acme/notewise", 900, ["education", "notes"]),
        repo("acme/quizzy", 300, ["education"]),
        repo("someone/fork-of-notewise", 50, ["education"], fork=True),
    ],
    "productivity": [
        repo("acme/notewise", 900, ["education", "notes"]),  # found by both topics
        repo("beta/tasker", 600, ["productivity"], archived=True),
        repo("beta/planner", 500, ["productivity"]),
    ],
}


class FakeGithub:
    def __init__(self, fail_issue_search: bool = False, budget: int = 120) -> None:
        self.queries: list[dict[str, Any]] = []
        self.fail_issue_search = fail_issue_search
        self.budget = budget

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["source"] == "github"
        if len(self.queries) >= self.budget:
            return httpx.Response(429, json={"error": "budget_exceeded", "detail": "used up"})
        self.queries.append(body)
        url, params = body["url"], body["params"]
        if url == SEARCH_REPOS:
            topic = params["q"].split()[0].removeprefix("topic:")
            return self._page(url, {"items": REPOS.get(topic, [])})
        if url == SEARCH_ISSUES:
            if self.fail_issue_search:  # GitHub answers 403 when its search limit is hit
                return self._page(url, {"message": "rate limit"}, status=403)
            first_repo = params["q"].split()[0].removeprefix("repo:")
            issues = [self._issue(first_repo, label) for label in ("enhancement", "feature")]
            return self._page(url, {"items": issues})
        raise AssertionError(f"unexpected url {url}")

    @staticmethod
    def _issue(repo_name: str, label: str) -> dict[str, Any]:
        number = 7 if label == "enhancement" else 8
        return {
            "number": number,
            "title": "Add offline mode",
            "body": "Please support working without internet.",
            "html_url": f"https://github.com/{repo_name}/issues/{number}",
            "repository_url": f"https://api.github.com/repos/{repo_name}",
            "labels": [{"name": label.strip('"')}],
            "reactions": {"total_count": 42},
            "comments": 9,
            "created_at": "2026-10-01T08:00:00Z",
        }

    @staticmethod
    def _page(url: str, data: Any, status: int = 200) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "url": url,
                "status_code": status,
                "clean_text": json.dumps(data),
                "flags": [],
                "from_cache": False,
                "attempts": 1,
                "pages_left": 100,
            },
        )


class Collected(list[RawItem]):
    def write(self, item: RawItem) -> bool:
        if any((i.kind, i.external_id) == (item.kind, item.external_id) for i in self):
            return False  # like JsonlWriter: each item once
        self.append(item)
        return True


def make_scout(fake: FakeGithub, trace_out: io.StringIO | None = None) -> GithubScout:
    tracer = TraceClient(stream=trace_out or io.StringIO())
    tools = ToolsClient(TOOLS, "github", "scout-github-test", tracer, "scout_github",
                        httpx.MockTransport(fake))  # fmt: skip
    limits = GithubLimits(topics=["education", "productivity"], issue_repos=2)
    return GithubScout(tools, limits)


async def test_repositories_by_topic_without_forks_archived_or_duplicates() -> None:
    items = Collected()
    report = await make_scout(FakeGithub()).collect(items.write)

    repos = {i.external_id: i for i in items if i.kind == "repo"}
    assert set(repos) == {"acme/notewise", "acme/quizzy", "beta/planner"}
    assert report.skipped == 2  # the fork and the archived repository
    notewise = repos["acme/notewise"]
    assert notewise.url == "https://github.com/acme/notewise"
    assert notewise.link == "https://notewise.example.com"  # lets ingestion match other sources
    assert notewise.title == "notewise - notewise helps students"
    assert notewise.tags == ["repo", "education", "notes"]
    assert notewise.score == 900
    assert "Topics: education, notes" in notewise.text


async def test_feature_requests_of_the_most_starred_repositories() -> None:
    fake = FakeGithub()
    items = Collected()
    await make_scout(fake).collect(items.write)

    issue_queries = [q["params"]["q"] for q in fake.queries if q["url"] == SEARCH_ISSUES]
    assert issue_queries == [
        'repo:acme/notewise repo:beta/planner is:issue is:open'
        ' label:enhancement,"feature request",feature-request,feature,"type: feature"'
    ]  # one query: a comma between labels means OR

    issues = [i for i in items if i.kind == "issue"]
    assert {i.external_id for i in issues} == {"acme/notewise#7", "acme/notewise#8"}
    assert all(i.parent_id == "acme/notewise" for i in issues)
    assert issues[0].tags[0] == "feature_request" and issues[0].score == 42


async def test_github_search_limit_is_counted_and_repos_are_kept() -> None:
    items = Collected()
    report = await make_scout(FakeGithub(fail_issue_search=True)).collect(items.write)
    assert report.failed == 1
    assert {i.kind for i in items} == {"repo"}


async def test_budget_stop_keeps_what_was_collected() -> None:
    items = Collected()
    report = await make_scout(FakeGithub(budget=1)).collect(items.write)
    assert report.stopped_by_budget
    assert len(items) == 2  # the first topic's two usable repositories


async def test_every_search_is_traced_as_a_tool_call() -> None:
    fake = FakeGithub()
    out = io.StringIO()
    await make_scout(fake, out).collect(Collected().write)
    records = [TraceRecord.model_validate_json(line) for line in out.getvalue().splitlines()]
    assert len(records) == len(fake.queries) == 3
    assert {(r.agent, r.tool) for r in records} == {("scout_github", "fetch")}


# --- #108: odd upstream data never ends a run ---------------------------------------------


class OddGithub(FakeGithub):
    """Answers the repository search with a twist, issues normally."""

    def __init__(self, twist: str) -> None:
        super().__init__()
        self.twist = twist

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if body["url"] != SEARCH_REPOS:
            return super().__call__(request)
        self.queries.append(body)
        topic = body["params"]["q"].split()[0].removeprefix("topic:")
        if self.twist == "html" and topic == "education":
            page = self._page(SEARCH_REPOS, None).json()
            page["clean_text"] = "<html>Service unavailable</html>"  # status 200, not JSON
            return httpx.Response(200, json=page)
        items: list[Any] = list(REPOS.get(topic, []))
        if self.twist == "bad_item":
            items.insert(0, {"full_name": 42})  # wrong type, missing keys
            items.insert(1, "not a dict")
        if self.twist == "bad_listing" and topic == "education":
            return self._page(SEARCH_REPOS, ["a list", "not a dict"])
        return self._page(SEARCH_REPOS, {"items": items})


async def test_non_json_answer_is_one_failed_request() -> None:
    items = Collected()
    report = await make_scout(OddGithub("html")).collect(items.write)
    assert report.failed >= 1
    assert {i.external_id for i in items if i.kind == "repo"} == {"beta/planner", "acme/notewise"}


async def test_an_odd_item_is_skipped_and_the_rest_kept() -> None:
    items = Collected()
    report = await make_scout(OddGithub("bad_item")).collect(items.write)
    assert report.failed == 4  # two odd items in each of the two topic searches
    assert "acme/quizzy" in {i.external_id for i in items}


async def test_an_odd_listing_stops_early_but_returns_the_report() -> None:
    items = Collected()
    report = await make_scout(OddGithub("bad_listing")).collect(items.write)  # no exception
    assert report.failed >= 1
