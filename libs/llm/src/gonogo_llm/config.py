"""Build an LLMClient from environment variables.

LOCAL_MODEL_TIMEOUT_S: seconds per call to the local model (default 60). One local GPU
answers parallel calls one by one, so a slow laptop needs more.

LLM_MODE:
  local   - fine-tuned model (M10, OpenAI-compatible) with hosted fallback (default)
  hosted  - hosted model only
  record  - like local, but also writes replies to LLM_RECORDING_PATH
  replay  - serve replies from LLM_RECORDING_PATH (tests, no network)
"""

import os
from collections.abc import Mapping

from .backends import Backend, OpenAICompatibleBackend
from .client import LLMClient
from .recording import RecordingBackend, ReplayBackend


def _hosted(env: Mapping[str, str]) -> Backend | None:
    if not env.get("HOSTED_MODEL_BASE_URL"):
        return None
    return OpenAICompatibleBackend(
        name="hosted",
        base_url=env["HOSTED_MODEL_BASE_URL"],
        model=env.get("HOSTED_MODEL_NAME", ""),
        api_key=env.get("HOSTED_MODEL_API_KEY", ""),
        price_in_per_m=float(env.get("HOSTED_PRICE_IN_PER_M", "0")),
        price_out_per_m=float(env.get("HOSTED_PRICE_OUT_PER_M", "0")),
    )


def _local(env: Mapping[str, str]) -> Backend:
    return OpenAICompatibleBackend(
        name="local",
        base_url=env.get("LOCAL_MODEL_BASE_URL", "http://scorer:8000/v1"),
        model=env.get("LOCAL_MODEL_NAME", "scorer-lora"),
        timeout_s=float(env.get("LOCAL_MODEL_TIMEOUT_S", "60")),
    )


def client_from_env(env: Mapping[str, str] | None = None) -> LLMClient:
    env = os.environ if env is None else env
    mode = env.get("LLM_MODE", "local")
    hosted = _hosted(env)
    if mode == "replay":
        return LLMClient(ReplayBackend(env["LLM_RECORDING_PATH"]))
    if mode == "hosted":
        if hosted is None:
            raise ValueError("LLM_MODE=hosted needs HOSTED_MODEL_BASE_URL")
        return LLMClient(hosted)
    primary = _local(env)
    if mode == "record":
        path = env["LLM_RECORDING_PATH"]
        primary = RecordingBackend(primary, path)
        hosted = RecordingBackend(hosted, path) if hosted else None
    elif mode != "local":
        raise ValueError(f"unknown LLM_MODE: {mode}")
    return LLMClient(primary, fallback=hosted)
