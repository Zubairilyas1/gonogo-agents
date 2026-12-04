"""End-to-end test on the running system (Z27): a student registers, saves a profile,
validates an idea and gets a verdict card, all through the public ingress.

Answers a clarifying question and approves an expensive step if the run asks (U4, U5),
so it exercises the pauses too. Exits non-zero if any step fails.

    python scripts/e2e_test.py                      # BASE_URL http://localhost:8080/api
    python scripts/e2e_test.py --timeout 900        # slow local model
"""

import argparse
import sys
import time
import uuid

import httpx

PROFILE = {
    "skills": ["python", "react"],
    "hours_per_week": 10,
    "weeks_available": 8,
    "team_size": 2,
    "compute": "laptop",
    "goal": "portfolio",
}
IDEA = {
    "title": "Study group matcher",
    "text": (
        "A web app that matches university students into small study groups by course, "
        "schedule and learning style, with shared notes and a weekly check-in."
    ),
}
VERDICTS = {"GO", "PIVOT", "NO_GO", "INSUFFICIENT_EVIDENCE"}


def step(name: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}  {name}{('  ' + detail) if detail else ''}", flush=True)
    if not ok:
        sys.exit(1)


def main(args: argparse.Namespace) -> None:
    client = httpx.Client(base_url=args.base_url, timeout=30)
    creds = {"email": f"e2e-{uuid.uuid4().hex[:8]}@example.com", "password": "e2e-test-password-1"}

    r = client.post("/auth/register", json=creds)
    step("register", r.status_code == 201, str(r.status_code))
    r = client.post("/auth/login", json=creds)
    step("login", r.status_code == 200, str(r.status_code))
    client.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
    r = client.put("/profile", json=PROFILE)
    step("save profile", r.status_code in (200, 201), str(r.status_code))

    r = client.post("/validate", json=IDEA)
    step("start validate run", r.status_code == 202, str(r.status_code))
    started = r.json()
    run_id, idea_id = started["run_id"], started["idea_id"]

    deadline = time.monotonic() + args.timeout
    last = ""
    while True:
        status = client.get(f"/runs/{run_id}").json()
        state = status["state"]
        if state != last:
            print(f"      run {run_id}: {state}", flush=True)
            last = state
        if state == "waiting_answer":
            print(f"      question: {status.get('question')}")
            answer = {"text": "About 10 hours a week, team of 2."}
            client.post(f"/runs/{run_id}/answer", json=answer)
        elif state == "waiting_approval":
            print(f"      approval asked: {status.get('approval')}")
            client.post(f"/runs/{run_id}/approve", json={"approve": True})
        elif state in ("done", "error", "stopped_budget", "blocked"):
            break
        if time.monotonic() > deadline:
            step("run finishes", False, f"still {state} after {args.timeout}s")
        time.sleep(3)

    step("run finishes", state == "done", f"state={state} error={status.get('error')}")
    verdict = status["result"] or {}
    step("verdict card", verdict.get("verdict") in VERDICTS, str(verdict.get("verdict")))
    print(f"      score={verdict.get('score')} confidence={verdict.get('confidence')}")
    for reason in verdict.get("reasons", [])[:4]:
        print(f"      - {reason}")
    dims = {s["dimension"]: s.get("score") for s in verdict.get("scores", [])}
    print(f"      dimensions: {dims}")
    step("six dimension scores", len(dims) == 6, f"{len(dims)} scored")

    r = client.get("/ideas")
    mine = [i for i in r.json().get("items", r.json()) if str(i.get("id")) == idea_id]
    step("idea saved in history with its verdict", bool(mine), f"{len(mine)} match")
    print("end-to-end test passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8080/api")
    parser.add_argument("--timeout", type=float, default=600)
    main(parser.parse_args())
