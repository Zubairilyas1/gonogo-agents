"""Convert a real merged S22 model with the pinned llama.cpp checkout; no upload."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .training import TrainConfig, save_json, sha256


def export(merged: Path, llama_cpp: Path, output: Path) -> dict[str, object]:
    run = json.loads((merged / "training-run.json").read_text(encoding="utf-8"))
    config = TrainConfig.model_validate(run["config"])
    if run.get("status") != "complete" or not (merged / "config.json").is_file():
        raise ValueError("completed merged S22 model is required")
    revision = subprocess.run(
        ["git", "-C", str(llama_cpp), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if revision != config.llama_cpp_revision:
        raise ValueError("llama.cpp checkout does not match the pinned training configuration")
    quantizer = llama_cpp / "build/bin/llama-quantize"
    if sys.platform == "win32":
        quantizer = quantizer.with_suffix(".exe")
    if not quantizer.is_file():
        raise ValueError("build llama-quantize in the pinned checkout first")
    if output.exists():
        raise ValueError("GGUF output exists; choose a new directory")
    output.mkdir(parents=True)
    intermediate, final = output / "scorer-f16.gguf", output / "scorer-q4_k_m.gguf"
    subprocess.run(
        [
            sys.executable,
            str(llama_cpp / "convert_hf_to_gguf.py"),
            str(merged),
            "--outfile",
            str(intermediate),
            "--outtype",
            "f16",
        ],
        check=True,
    )
    subprocess.run([str(quantizer), str(intermediate), str(final), "Q4_K_M"], check=True)
    with final.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            raise ValueError("quantizer did not produce a GGUF file")
    manifest = {
        "schema_version": 1,
        "file": final.name,
        "sha256": sha256(final),
        "size_bytes": final.stat().st_size,
        "quantization": "Q4_K_M",
        "llama_cpp_revision": revision,
        "base_model": config.model,
        "base_revision": config.revision,
        "training_manifest_sha256": sha256(merged / "training-run.json"),
        "published_url": None,
    }
    save_json(output / "model-manifest.json", manifest)
    (output / (final.name + ".sha256")).write_text(
        f"{manifest['sha256']}  {final.name}\n", encoding="utf-8"
    )
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--merged", type=Path, required=True)
    parser.add_argument("--llama-cpp", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(export(args.merged, args.llama_cpp, args.out), indent=2))
        return 0
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"GGUF export: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
