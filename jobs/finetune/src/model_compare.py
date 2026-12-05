"""S24: measured local-only comparison on untouched human references, no training."""

import argparse
import asyncio
import hashlib
import json
import statistics
import time
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from gonogo_contracts import Dimension
from gonogo_llm import RawCompletion
from gonogo_rubrics import latest_rubrics
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .build_dataset import Example, read_jsonl, to_chat
from .dataset_finish import ROOT, audit, load_examples
from .hosted_label import append
from .ollama_label import OllamaBackend


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class BenchmarkSetupError(RuntimeError):
    """Stop rather than report a confounded model comparison."""


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["openai", "ollama"]
    model: str = Field(min_length=1)
    url: str
    artifact_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")

    @field_validator("url")
    @classmethod
    def local_only(cls, value: str) -> str:
        u = urlsplit(value)
        if (
            u.scheme != "http"
            or u.hostname not in {"127.0.0.1", "localhost", "::1"}
            or u.username
            or u.password
            or u.query
            or u.fragment
        ):
            raise ValueError("comparison endpoints must be local HTTP URLs without credentials")
        return value.rstrip("/")

    @model_validator(mode="after")
    def require_identity(self) -> "Target":
        if self.kind == "openai" and self.artifact_sha256 is None:
            raise ValueError("record the actual local GGUF SHA256 before comparing")
        if self.kind == "openai" and urlsplit(self.url).path != "/v1":
            raise ValueError("raw llama.cpp comparison URL must end in /v1")
        if self.kind == "ollama" and self.url != "http://127.0.0.1:11434":
            raise ValueError("Ollama comparison uses the fixed local-only endpoint")
        return self


class Prediction(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    score: float | None = Field(ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str]
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def abstain_or_cite(self) -> "Prediction":
        if self.score is None and self.confidence != 0:
            raise ValueError("abstention confidence must be zero")
        if self.score is not None and not self.evidence_ids:
            raise ValueError("numeric scores require citations")
        return self


def references(data: Path) -> list[Example]:
    report = json.loads((data / "coverage-report.json").read_text(encoding="utf-8"))
    if report.get("complete") is not True:
        raise ValueError("final passing S21 dataset is required; pilot data cannot be evaluated")
    examples = load_examples(data / "examples.jsonl")
    train, test = [e for e in examples if not e.checked], [e for e in examples if e.checked]
    if len({e.id for e in test}) != len(test):
        raise ValueError("duplicate human reference IDs")
    provider = report.get("label_provider")
    if provider not in {"ollama", "hosted"} or not audit(train, test, provider)["complete"]:
        raise ValueError("recomputed S21 audit failed")
    rubrics = latest_rubrics(ROOT / "rubrics")
    expected = [to_chat(e, rubrics[e.dimension]) for e in test]
    if [json.loads(line) for line in read_jsonl(data / "test.jsonl")] != expected:
        raise ValueError("human chat test differs from its provenance/rubric")
    return test


def check_training(
    data: Path, training: Path, model_manifest: Path, targets: dict[str, Target]
) -> None:
    run = json.loads(training.read_text(encoding="utf-8"))
    artifact = json.loads(model_manifest.read_text(encoding="utf-8"))
    if run.get("status") != "complete":
        raise ValueError("real completed S22 training provenance is required")
    if run["data_sha256"]["test.jsonl"] != digest(data / "test.jsonl"):
        raise ValueError("test data changed since training")
    if artifact["training_manifest_sha256"] != digest(training):
        raise ValueError("GGUF provenance does not match the training run")
    if targets["finetuned"].artifact_sha256 != artifact["sha256"]:
        raise ValueError("fine-tuned endpoint artifact must match the actual S22 GGUF")
    if (
        artifact["base_model"] != run["config"]["model"]
        or artifact["base_revision"] != run["config"]["revision"]
    ):
        raise ValueError("GGUF base revision differs from the actual training run")
    if targets["base"].artifact_sha256 == targets["finetuned"].artifact_sha256:
        raise ValueError("base and fine-tuned comparisons cannot use the same artifact")
    if targets["base"].kind != "openai" or targets["finetuned"].kind != "openai":
        raise ValueError("base/fine-tuned GGUF endpoints are required")
    test_ids = set(run["test_idea_ids"])
    if test_ids & (set(run["fit_idea_ids"]) | set(run["validation_idea_ids"])):
        raise ValueError("human test ideas leaked into training or validation")


def parse_output(raw: RawCompletion, example: Example) -> dict[str, Any]:
    row: dict[str, Any] = {
        "valid_json": False,
        "schema_valid": False,
        "usable_score": False,
        "valid_cites": 0,
        "total_cites": 0,
    }

    def invalid_constant(value: str) -> None:
        raise ValueError(f"non-JSON numeric constant: {value}")

    try:
        parsed = json.loads(raw.text, parse_constant=invalid_constant)
        row["valid_json"] = True
        known = {e.evidence_id for e in example.evidence}
        if isinstance(parsed, dict) and isinstance(parsed.get("evidence_ids"), list):
            cites = parsed["evidence_ids"]
            row["total_cites"] = len(cites)
            row["valid_cites"] = sum(isinstance(c, str) and c in known for c in cites)
        predicted = Prediction.model_validate(parsed)
        row.update(
            {
                "schema_valid": True,
                "prediction": predicted.model_dump(),
                "abstained": predicted.score is None,
            }
        )
        row["usable_score"] = (
            predicted.score is not None
            and row["valid_cites"] == row["total_cites"]
            and row["total_cites"] > 0
        )
    except (ValueError, TypeError):
        pass
    return row


def metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    scored = [r for r in rows if r.get("usable_score")]
    errors = [abs(r["prediction"]["score"] - r["human_score"]) for r in scored]
    total_cites = sum(r.get("total_cites", 0) for r in rows)
    return {
        "attempted": len(rows),
        "responses": sum("raw_output" in r for r in rows),
        "scored": len(scored),
        "mae": statistics.mean(errors) if errors else None,
        "within_one_share": sum(e <= 1 for e in errors) / len(errors) if errors else None,
        "usable_score_rate": len(scored) / len(rows) if rows else None,
        "valid_json_rate": sum(r.get("valid_json", False) for r in rows) / len(rows)
        if rows
        else None,
        "schema_valid_rate": sum(r.get("schema_valid", False) for r in rows) / len(rows)
        if rows
        else None,
        "abstentions": sum(r.get("abstained", False) for r in rows),
        "incomplete_outputs": sum(r.get("incomplete_output", False) for r in rows),
        "errors": sum("error" in r for r in rows),
        "real_evidence_id_share": (
            sum(r.get("valid_cites", 0) for r in rows) / total_cites if total_cites else None
        ),
        "mean_latency_ms": statistics.mean(r["latency_ms"] for r in rows) if rows else None,
        "api_cost_usd_per_attempt": 0,
        "api_cost_usd_per_score": 0 if scored else None,
    }


def failure_case(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    base = {r["id"]: r for r in rows if r["role"] == "base" and r.get("usable_score")}
    for r in rows:
        b = base.get(r["id"])
        if r["role"] != "finetuned" or b is None:
            continue
        if not r.get("usable_score"):
            if "raw_output" in r:
                return {
                    "id": r["id"],
                    "dimension": r.get("dimension"),
                    "human_score": r["human_score"],
                    "reference_reason": r.get("reference_reason"),
                    "evidence": r.get("evidence", []),
                    "base": b["prediction"],
                    "finetuned": r.get("prediction"),
                    "finetuned_raw": r["raw_output"],
                    "incomplete_output": r.get("incomplete_output", False),
                    "explanation": "The base produced a usable score, while the fine-tuned "
                    "response abstained or failed output/citation checks. This does not "
                    "establish a causal training explanation.",
                }
            continue
        be = abs(b["prediction"]["score"] - r["human_score"])
        fe = abs(r["prediction"]["score"] - r["human_score"])
        if fe >= be:
            return {
                "id": r["id"],
                "dimension": r.get("dimension"),
                "human_score": r["human_score"],
                "reference_reason": r.get("reference_reason"),
                "evidence": r.get("evidence", []),
                "base": b["prediction"],
                "finetuned": r["prediction"],
                "base_error": be,
                "finetuned_error": fe,
                "explanation": "The fine-tuned score was no closer to the human reference. "
                "This observation does not establish the causal reason for the training result.",
            }
    return None


def markdown(report: dict[str, Any]) -> str:
    def fmt(value: Any) -> str:
        return (
            "N/A" if value is None else f"{value:.4f}" if isinstance(value, float) else str(value)
        )

    lines = [
        "# S24 model comparison",
        "",
        f"Comparison run complete: **{report['complete']}**",
        "",
        "The user selected a local teacher instead of the work plan's hosted comparator. "
        "No paid API calls were made.",
        "",
        "| Model | Scored/attempted | MAE | Within 1 | Usable rate | "
        "Valid JSON | Real IDs | Mean ms | API $/score |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for role, m in report["metrics"].items():
        lines.append(
            f"| {role} | {m['scored']}/{m['attempted']} | "
            + " | ".join(
                fmt(m[k])
                for k in (
                    "mae",
                    "within_one_share",
                    "usable_score_rate",
                    "valid_json_rate",
                    "real_evidence_id_share",
                    "mean_latency_ms",
                    "api_cost_usd_per_score",
                )
            )
            + " |"
        )
    lines += [
        "",
        "MAE and within-one share use only numeric, schema-valid predictions with valid "
        "supplied citations. Usable rate uses all attempts; errors and abstentions are not "
        "silently dropped. JSON validity is syntactic, and valid IDs do not prove factual "
        "support. Each example has one attempt, without repair/retry. Latency includes "
        "cold-start effects; API cost excludes local hardware/electricity.",
        "",
        "Human references by dimension: " + json.dumps(report["human_dimensions"]),
        "",
        "## Observed case where fine-tuning did not help",
        "",
    ]
    case = report["failure_case"]
    lines += (
        ["```json", json.dumps(case, indent=2), "```"]
        if case
        else ["No such case was observed among comparable valid scores. Do not invent one."]
    )
    lines += [
        "",
        "Detailed errors, schema validity, abstentions, per-dimension metrics, configured "
        "artifact identities and test/training hashes are in comparison.json "
        "and the outcomes journal.",
        "",
    ]
    return "\n".join(lines)


async def compare(
    data: Path,
    training: Path,
    model_manifest: Path,
    targets: dict[str, Target],
    output: Path,
    limit: int | None = None,
) -> dict[str, Any]:
    test = references(data)
    if set(targets) != {"base", "finetuned", "teacher"}:
        raise ValueError("exactly base, finetuned and teacher targets are required")
    check_training(data, training, model_manifest, targets)
    chosen = test[:limit] if limit is not None else test
    if not chosen:
        raise ValueError("at least one test reference is required")
    output.mkdir(parents=True, exist_ok=True)
    journal = output / "outcomes.jsonl"
    prior = (
        {f"{r['role']}:{r['id']}": r for r in (json.loads(line) for line in read_jsonl(journal))}
        if journal.exists()
        else {}
    )
    rubrics = latest_rubrics(ROOT / "rubrics")
    records = []
    identities = {}
    async with AsyncExitStack() as stack:
        clients = {}
        ollama = {}
        for role, target in targets.items():
            client = await stack.enter_async_context(
                httpx.AsyncClient(
                    base_url=target.url,
                    timeout=300,
                    trust_env=False,
                    follow_redirects=False,
                )
            )
            clients[role] = client
            if target.kind == "ollama":
                backend = OllamaBackend(client, target.model)
                identities[role] = await backend.preflight()
                ollama[role] = backend
            else:
                ready = await client.get(target.url.removesuffix("/v1") + "/health", timeout=5)
                ready.raise_for_status()
                identities[role] = f"{target.model}@{target.artifact_sha256}"
        for role, target in targets.items():
            for e in chosen:
                assert e.label is not None
                # Only system and user are sent. The human answer never reaches the model.
                messages = to_chat(e, rubrics[e.dimension])["messages"][:2]
                schema = Prediction.model_json_schema()
                fingerprint = hashlib.sha256(
                    json.dumps(
                        {
                            "messages": messages,
                            "schema": schema,
                            "identity": identities[role],
                            "url": target.url,
                            "test_sha256": digest(data / "test.jsonl"),
                            "training_sha256": digest(training),
                            "model_manifest_sha256": digest(model_manifest),
                            "evaluator_sha256": digest(Path(__file__)),
                        },
                        sort_keys=True,
                    ).encode()
                ).hexdigest()
                key = f"{role}:{e.id}"
                if key in prior:
                    if prior[key]["request_hash"] != fingerprint:
                        raise ValueError(
                            "resume inputs/model changed; choose a fresh output directory"
                        )
                    records.append(prior[key])
                    continue
                row: dict[str, Any] = {
                    "role": role,
                    "id": e.id,
                    "dimension": e.dimension.value,
                    "human_score": e.label.score,
                    "reference_reason": e.label.reason,
                    "evidence": [p.model_dump() for p in e.evidence],
                    "request_hash": fingerprint,
                }
                start = time.perf_counter()
                try:
                    if role in ollama:
                        response = await clients[role].post(
                            target.url + "/api/chat",
                            json={
                                "model": ollama[role].model,
                                "messages": messages,
                                "format": schema,
                                "stream": False,
                                "options": {
                                    "temperature": 0,
                                    "seed": 42,
                                    "num_ctx": 4096,
                                    "num_predict": 512,
                                },
                            },
                        )
                        response.raise_for_status()
                        payload = response.json()
                        content = payload["message"]["content"]
                        finished = (
                            payload.get("done") is True and payload.get("done_reason") != "length"
                        )
                    else:
                        response = await clients[role].post(
                            target.url + "/chat/completions",
                            json={
                                "model": target.model,
                                "messages": messages,
                                "temperature": 0,
                                "max_tokens": 512,
                                "stream": False,
                                "response_format": {
                                    "type": "json_schema",
                                    "json_schema": {"name": "score", "schema": schema},
                                },
                            },
                        )
                        response.raise_for_status()
                        payload = response.json()
                        if "scorer_usage" in payload:
                            raise BenchmarkSetupError(
                                "use the raw llama.cpp endpoint, not the retrying scorer API, "
                                "to measure model JSON validity fairly"
                            )
                        if payload.get("model", target.model) != target.model:
                            raise BenchmarkSetupError(
                                "endpoint model alias does not match the target"
                            )
                        content = payload["choices"][0]["message"]["content"]
                        finished = payload["choices"][0].get("finish_reason") == "stop"
                    if not isinstance(content, str):
                        raise ValueError("model response is missing its generated text")
                    raw = RawCompletion(text=content, model=identities[role])
                    row.update(parse_output(raw, e))
                    row["raw_output"] = raw.text[:16000]
                    row["incomplete_output"] = not finished
                    if not finished:
                        row["usable_score"] = False
                except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError) as exc:
                    row.update(
                        {
                            "error": type(exc).__name__,
                            "usable_score": False,
                            "schema_valid": False,
                            "valid_json": False,
                        }
                    )
                row["latency_ms"] = (time.perf_counter() - start) * 1000
                append(journal, row)
                records.append(row)
                print(f"{role}: {e.id}", flush=True)
    summary = {role: metrics([r for r in records if r["role"] == role]) for role in targets}
    case = failure_case(records)
    dimensions = {d.value: sum(e.dimension == d for e in test) for d in Dimension}
    report = {
        "complete": len(chosen) == len(test) and all(m["responses"] > 0 for m in summary.values()),
        "test_sha256": digest(data / "test.jsonl"),
        "training_sha256": digest(training),
        "evaluator_sha256": digest(Path(__file__)),
        "models": identities,
        "metrics": summary,
        "human_dimensions": dimensions,
        "per_dimension": {
            role: {
                d: metrics([r for r in records if r["role"] == role and r["dimension"] == d])
                for d in dimensions
            }
            for role in targets
        },
        "failure_case": case,
        "failure_case_observed": case is not None,
        "api_cost_usd": 0,
        "work_plan_exception": (
            "Local teacher replaces hosted comparator at the user's no-paid-API request."
        ),
    }
    (output / "comparison.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (output / "finetune_comparison.md").write_text(markdown(report), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data/finetune")
    parser.add_argument("--training-run", type=Path, required=True)
    parser.add_argument("--model-manifest", type=Path, required=True)
    parser.add_argument("--targets", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    try:
        targets = {
            k: Target.model_validate(v)
            for k, v in json.loads(args.targets.read_text(encoding="utf-8")).items()
        }
        report = asyncio.run(
            compare(
                args.data, args.training_run, args.model_manifest, targets, args.out, args.limit
            )
        )
        print(json.dumps(report["metrics"], indent=2))
        return 0 if report["complete"] else 1
    except KeyboardInterrupt:
        print("Stopped. Keep the journal and rerun the same command to resume.")
        return 130
    except (OSError, ValueError, KeyError, httpx.HTTPError, BenchmarkSetupError) as exc:
        parser.exit(2, f"S24: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
