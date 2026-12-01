"""Run one scout: python -m src.cli --source hn [--show 60 --ask 30 ...]

Used by the scheduled Kubernetes CronJobs. Prints a JSON summary; exit code 1 if
nothing was collected, 2 for usage errors.
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime

from gonogo_tracing import TraceClient

from .raw import JsonlWriter, RawItem
from .settings import get_settings
from .sources.github import DEFAULT_TOPICS, GithubLimits, GithubScout
from .sources.github import SOURCE as GITHUB_SOURCE
from .sources.hackernews import SOURCE as HN_SOURCE
from .sources.hackernews import HackerNewsScout, HnLimits, ScoutReport
from .sources.yc import SOURCE as YC_SOURCE
from .sources.yc import YcLimits, YcScout
from .tools_client import ToolsClient

SOURCES = {"hn": HN_SOURCE, "github": GITHUB_SOURCE, "yc": YC_SOURCE}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="scouts", description=__doc__)
    parser.add_argument("--source", required=True, choices=sorted(SOURCES))
    parser.add_argument("--run-id", help="default: scout-<source>-<UTC time>")
    parser.add_argument("--show", type=int, default=HnLimits.show, help="Show HN stories")
    parser.add_argument("--ask", type=int, default=HnLimits.ask, help="Ask HN stories")
    parser.add_argument("--launch", type=int, default=HnLimits.launch, help="Launch HN stories")
    parser.add_argument(
        "--comments", type=int, default=HnLimits.comments_per_story, help="replies per Show HN"
    )
    parser.add_argument(
        "--topics", default=",".join(DEFAULT_TOPICS), help="github: comma-separated topics"
    )
    parser.add_argument(
        "--issue-repos", type=int, default=GithubLimits.issue_repos,
        help="github: repositories whose feature requests are read",
    )
    parser.add_argument(
        "--batches", type=int, default=YcLimits.batches, help="yc: newest batches to read"
    )
    return parser.parse_args(argv)


async def collect(
    args: argparse.Namespace, tools: ToolsClient, write: Callable[[RawItem], bool]
) -> ScoutReport:
    """Run the scout of args.source with its options."""
    if args.source == "yc":
        return await YcScout(tools, YcLimits(batches=args.batches)).collect(write)
    if args.source == "github":
        limits = GithubLimits(topics=args.topics.split(","), issue_repos=args.issue_repos)
        return await GithubScout(tools, limits).collect(write)
    hn = HnLimits(args.show, args.ask, args.launch, args.comments)
    return await HackerNewsScout(tools, hn).collect(write)


async def run(args: argparse.Namespace) -> dict[str, object]:
    settings = get_settings()
    if not settings.tools_url:
        raise SystemExit("TOOLS_URL is not set: scouts reach the internet only through M5")
    source = SOURCES[args.source]
    run_id = args.run_id or f"scout-{args.source}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"

    tracer = TraceClient.from_env()
    tools = ToolsClient(settings.tools_url, source, run_id, tracer, agent=f"scout_{args.source}")
    writer = JsonlWriter(settings.raw_dir, source, run_id)
    try:
        report = await collect(args, tools, writer.write)
    finally:
        await tools.aclose()
        tracer.close()
    return {
        "run_id": run_id,
        "source": source,
        "items": report.items,
        "by_kind": dict(report.by_kind),
        "skipped": report.skipped,
        "failed": report.failed,
        "stopped_by_budget": report.stopped_by_budget,
        "file": str(writer.path),
    }


def main(argv: list[str] | None = None) -> int:
    summary = asyncio.run(run(parse_args(sys.argv[1:] if argv is None else argv)))
    print(json.dumps(summary), file=sys.stderr)  # stdout carries the trace JSON lines
    return 0 if summary["items"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
