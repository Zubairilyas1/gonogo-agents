"""Local-only Ollama labels for S21. No key, cloud model, download or paid fallback."""

import argparse
import asyncio
import json
import time
from pathlib import Path
from typing import Any

import httpx
from gonogo_llm import LLMClient, LLMRequest, RawCompletion

from .build_dataset import write_jsonl
from .dataset_finish import load_examples
from .hosted_label import label_examples

URL = "http://127.0.0.1:11434"


class OllamaBackend:
    name = "ollama"

    def __init__(self, client: httpx.AsyncClient, model: str) -> None:
        self.client, self.model = client, model
        self.identity: str | None = None

    async def preflight(self) -> str:
        if "cloud" in self.model.lower():
            raise ValueError("cloud models are disabled; choose a downloaded local model")
        response = await self.client.get("/api/tags")
        response.raise_for_status()
        wanted = self.model if ":" in self.model else self.model + ":latest"
        installed = next((m for m in response.json()["models"] if m.get("name") == wanted), None)
        if not installed or not installed.get("digest") or installed.get("size", 0) <= 0:
            raise ValueError("model is not installed locally; check ollama list")
        response = await self.client.post("/api/show", json={"model": wanted})
        response.raise_for_status()
        details = response.json()
        if (
            details.get("remote_model")
            or details.get("remote_host")
            or details.get("details", {}).get("format") != "gguf"
            or not details.get("model_info")
        ):
            raise ValueError("model must have local GGUF weights, without a remote/cloud target")
        self.model = wanted
        self.identity = f"{wanted}@{installed['digest']}"
        return self.identity

    async def complete(self, request: LLMRequest) -> RawCompletion:
        if self.identity is None:
            raise ValueError("local model preflight is required")
        start = time.perf_counter()
        response = await self.client.post(
            "/api/chat",
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": request.system},
                    {"role": "user", "content": request.user},
                ],
                "format": request.json_schema,
                "stream": False,
                "keep_alive": "15m",
                "options": {"temperature": 0, "seed": 42, "num_ctx": 2048, "num_predict": 512},
            },
        )
        response.raise_for_status()
        data = response.json()
        if data.get("done") is not True or data.get("done_reason") == "length":
            raise ValueError("local model response is incomplete")
        return RawCompletion(
            text=data["message"]["content"],
            model=self.identity,
            tokens_in=int(data.get("prompt_eval_count", 0)),
            tokens_out=int(data.get("eval_count", 0)),
            cost_usd=0,
            latency_ms=(time.perf_counter() - start) * 1000,
        )


async def run(examples: Path, out: Path, model: str, maximum: int) -> dict[str, Any]:
    # Fixed loopback URL, no env/proxy/key loading, no redirects and no hosted fallback.
    async with httpx.AsyncClient(
        base_url=URL, timeout=300, trust_env=False, follow_redirects=False
    ) as client:
        backend = OllamaBackend(client, model)
        identity = await backend.preflight()
        rows, report = await label_examples(
            load_examples(examples),
            LLMClient(backend),
            identity,
            out.with_suffix(".outcomes.jsonl"),
            maximum,
            provider="ollama",
            review_grounding=True,
        )
    write_jsonl(out, (e.model_dump_json() for e in rows))
    report.update({"model": identity, "api_cost_usd": 0, "hosted_fallback": False})
    out.with_suffix(".report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", required=True, help="Exact installed name from ollama list")
    parser.add_argument("--max-examples", type=int, default=600)
    args = parser.parse_args(argv)
    if args.max_examples < 1:
        parser.error("--max-examples must be positive")
    try:
        report = asyncio.run(run(args.examples, args.out, args.model, args.max_examples))
        print(json.dumps(report, indent=2))
        return 1 if report["stopped_after_errors"] else 0
    except KeyboardInterrupt:
        print("Stopped. Keep the outcomes journal and rerun the same command to resume.")
        return 130
    except (OSError, ValueError, KeyError, httpx.HTTPError) as exc:
        parser.exit(2, f"Local Ollama: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
