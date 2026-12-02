"""Run one scout: python -m src.cli --source hn [--show 60 --ask 30 ...]

Used by the scheduled Kubernetes CronJobs. Prints a JSON summary; exit code 1 if
nothing was collected, 2 for usage errors.
"""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime

from gonogo_tracing import TraceClient

from .raw import JsonlWriter
from .settings import get_settings
from .sources.hackernews import SOURCE as HN_SOURCE
from .sources.hackernews import HackerNewsScout, HnLimits
from .tools_client import ToolsClient

SOURCES = {"hn": HN_SOURCE}  # github and yc follow in S07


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
    return parser.parse_args(argv)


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
        limits = HnLimits(args.show, args.ask, args.launch, args.comments)
        report = await HackerNewsScout(tools, limits).collect(writer.write)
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
