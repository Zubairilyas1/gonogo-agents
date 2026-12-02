"""Load the system through the ingress and measure each service (Z26).

Simulated students register, save a profile, start validate runs, poll their status
and read their history, while `kubectl top pods` is sampled every 10 seconds. The
samples give per-service CPU and memory p50/p95, and the script proposes resources:
requests ~ p50 and limits ~ 2 x p95 (with floors so tiny idle numbers stay usable).

    python scripts/load_test.py --users 10 --minutes 5 --out docs/measurements-raw.md
"""

import argparse
import asyncio
import json
import re
import statistics
import subprocess
import time
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import httpx

CONTEXT = "kind-gonogo"
NS = "idea-validator"
PROFILE = {
    "skills": ["python"],
    "hours_per_week": 10,
    "weeks_available": 6,
    "team_size": 2,
    "compute": "laptop",
    "goal": "portfolio",
}
# Floors for proposals: below these, scheduling and start-up get unreliable.
MIN_REQUEST_CPU_M, MIN_REQUEST_MEM_MI = 25, 64
MIN_LIMIT_CPU_M, MIN_LIMIT_MEM_MI = 250, 128


def service_of(pod: str) -> str:
    """gateway-65bcb69c67-5fqbc -> gateway; postgres-0 -> postgres."""
    parts = pod.split("-")
    if parts[-1].isdigit():
        return "-".join(parts[:-1])
    return "-".join(parts[:-2]) if len(parts) > 2 else parts[0]


def sample_top() -> list[tuple[str, int, int]]:
    """(service, cpu millicores, memory MiB) per pod, from kubectl top."""
    out = subprocess.run(
        ["kubectl", "--context", CONTEXT, "-n", NS, "top", "pods", "--no-headers"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    rows = []
    for line in out.splitlines():
        m = re.match(r"(\S+)\s+(\d+)m\s+(\d+)Mi", line)
        if m:
            rows.append((service_of(m.group(1)), int(m.group(2)), int(m.group(3))))
    return rows


async def sampler(stop: asyncio.Event, samples: dict[str, list[tuple[int, int]]]) -> None:
    while not stop.is_set():
        for service, cpu, mem in await asyncio.to_thread(sample_top):
            samples[service].append((cpu, mem))
        try:
            await asyncio.wait_for(stop.wait(), timeout=10)
        except TimeoutError:
            pass


async def student(
    client: httpx.AsyncClient, deadline: float, stats: dict[str, list[float]]
) -> None:
    email = f"load-{uuid.uuid4().hex[:10]}@example.com"
    creds = {"email": email, "password": "load-test-password-1"}

    async def call(name: str, method: str, path: str, **kw: object) -> httpx.Response:
        start = time.perf_counter()
        r = await client.request(method, path, **kw)  # type: ignore[arg-type]
        stats[f"{name} {r.status_code}"].append((time.perf_counter() - start) * 1000)
        return r

    async def auth_call(name: str, path: str) -> httpx.Response:
        # Register/login share a per-IP limit (10/min) and every simulated student
        # comes from this machine's IP, so wait out the window instead of failing.
        while True:
            r = await call(name, "POST", path, json=creds)
            if r.status_code != 429:
                return r
            await asyncio.sleep(int(r.headers.get("Retry-After", "5")) + 1)

    await auth_call("register", "/auth/register")
    login = await auth_call("login", "/auth/login")
    if login.status_code != 200:
        raise RuntimeError(f"login failed: {login.status_code} {login.text[:200]}")
    token = login.json()["access_token"]
    client.headers["Authorization"] = f"Bearer {token}"  # one client per student
    await call("profile", "PUT", "/profile", json=PROFILE)
    while time.monotonic() < deadline:
        r = await call(
            "validate",
            "POST",
            "/validate",
            json={"title": "Study planner", "text": "Plans revision for students."},
        )
        if r.status_code == 202:
            await call("run status", "GET", f"/runs/{r.json()['run_id']}")
        await call("ideas", "GET", "/ideas")
        await asyncio.sleep(12)  # stay under the 5 runs/minute per-user limit


def pct(values: list[int], q: float) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def report(
    samples: dict[str, list[tuple[int, int]]],
    stats: dict[str, list[float]],
    args: argparse.Namespace,
) -> str:
    lines = [
        "# Resource measurements (Z26)",
        "",
        f"Measured {datetime.now(UTC):%Y-%m-%d %H:%M} UTC on the local kind cluster: "
        f"{args.users} simulated students for {args.minutes} min through the ingress "
        "(register, profile, validate runs every 12 s, run status, history), with "
        "`kubectl top pods` sampled every 10 s. Requests ~ p50 and limits ~ 2 x p95 "
        f"(floors: requests {MIN_REQUEST_CPU_M}m / {MIN_REQUEST_MEM_MI}Mi, limits "
        f"{MIN_LIMIT_CPU_M}m / {MIN_LIMIT_MEM_MI}Mi).",
        "",
        "| Service | Samples | CPU p50 | CPU p95 | Mem p50 | Mem p95 "
        "| Proposed requests | Proposed limits |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for service in sorted(samples):
        cpu = [c for c, _ in samples[service]]
        mem = [m for _, m in samples[service]]
        req_cpu = max(MIN_REQUEST_CPU_M, pct(cpu, 0.5))
        req_mem = max(MIN_REQUEST_MEM_MI, pct(mem, 0.5))
        lim_cpu = max(MIN_LIMIT_CPU_M, 2 * pct(cpu, 0.95))
        lim_mem = max(MIN_LIMIT_MEM_MI, 2 * pct(mem, 0.95))
        lines.append(
            f"| {service} | {len(cpu)} | {pct(cpu, 0.5)}m | {pct(cpu, 0.95)}m "
            f"| {pct(mem, 0.5)}Mi | {pct(mem, 0.95)}Mi "
            f"| {req_cpu}m / {req_mem}Mi | {lim_cpu}m / {lim_mem}Mi |"
        )
    lines += [
        "",
        "## API latency through the ingress",
        "",
        "| Call | Count | p50 ms | p95 ms |",
        "|---|---|---|---|",
    ]
    for name in sorted(stats):
        ms = stats[name]
        p95 = statistics.quantiles(ms, n=20)[-1] if len(ms) >= 2 else ms[0]
        lines.append(f"| {name} | {len(ms)} | {statistics.median(ms):.0f} | {p95:.0f} |")
    return "\n".join(lines) + "\n"


async def main(args: argparse.Namespace) -> None:
    samples: dict[str, list[tuple[int, int]]] = defaultdict(list)
    stats: dict[str, list[float]] = defaultdict(list)
    stop = asyncio.Event()
    sampling = asyncio.create_task(sampler(stop, samples))
    deadline = time.monotonic() + args.minutes * 60
    clients = [httpx.AsyncClient(base_url=args.base_url, timeout=30) for _ in range(args.users)]
    try:
        await asyncio.gather(*(student(c, deadline, stats) for c in clients))
    finally:
        stop.set()
        await sampling
        for c in clients:
            await c.aclose()
    text = report(samples, stats, args)
    Path(args.out).write_text(text, encoding="utf-8", newline="\n")
    print(text)
    print(json.dumps({k: len(v) for k, v in stats.items()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--users", type=int, default=10)
    parser.add_argument("--minutes", type=float, default=5)
    parser.add_argument("--base-url", default="http://localhost:8080/api")
    parser.add_argument("--out", default="docs/measurements-raw.md")
    asyncio.run(main(parser.parse_args()))
