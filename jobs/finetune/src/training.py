"""S22: fail-closed dataset checks, QLoRA training and separate adapter merge.

Heavy CUDA dependencies are imported only after the S21 audit passes. The human
test set is never passed to the trainer or used to choose a checkpoint.
"""

import argparse
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
from typing import Any

import yaml
from gonogo_rubrics import latest_rubrics
from pydantic import BaseModel, ConfigDict, Field

from .build_dataset import Example, read_jsonl, to_chat
from .dataset_finish import ROOT, audit, load_examples


class TrainConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    seed: int = 42
    validation_fraction: float = Field(default=0.1, gt=0, lt=0.5)
    rank: int = Field(default=16, ge=1, le=128)
    alpha: int = Field(default=32, ge=1)
    dropout: float = Field(default=0.05, ge=0, lt=1)
    learning_rate: float = Field(default=0.0002, gt=0, le=0.01)
    epochs: int = Field(default=3, ge=1, le=20)
    batch_size: int = Field(default=1, ge=1)
    gradient_accumulation: int = Field(default=8, ge=1)
    max_length: int = Field(default=2048, ge=256, le=8192)
    llama_cpp_revision: str = Field(pattern=r"^[0-9a-f]{40}$")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def save_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def preflight(
    data: Path, config: TrainConfig
) -> tuple[list[Example], list[Example], dict[str, Any]]:
    paths = [
        data / n for n in ("examples.jsonl", "train.jsonl", "test.jsonl", "coverage-report.json")
    ]
    if any(not p.is_file() for p in paths):
        raise ValueError("final S21 examples/train/test/coverage files are required; no pilot data")
    reported = json.loads(paths[3].read_text(encoding="utf-8"))
    if reported.get("complete") is not True:
        raise ValueError("S21 completion audit has not passed")
    examples = load_examples(paths[0])
    train, test = [e for e in examples if not e.checked], [e for e in examples if e.checked]
    provider = reported.get("label_provider")
    if provider not in {"hosted", "ollama"}:
        raise ValueError("S21 label provenance must be explicit")
    actual = audit(train, test, provider)
    if not actual["complete"]:
        raise ValueError("recomputed S21 audit failed: " + "; ".join(actual["errors"]))
    rubrics = latest_rubrics(ROOT / "rubrics")
    for path, rows in ((paths[1], train), (paths[2], test)):
        chats = [json.loads(line) for line in read_jsonl(path)]
        if chats != [to_chat(e, rubrics[e.dimension]) for e in rows]:
            raise ValueError(f"{path.name} differs from its provenance or rubric")
    ordered = sorted(
        train,
        key=lambda e: hashlib.sha256(f"{config.seed}:{e.idea_id}".encode()).hexdigest(),
    )
    n = max(1, math.ceil(len(ordered) * config.validation_fraction))
    validation, fitting = ordered[:n], ordered[n:]
    if not fitting:
        raise ValueError("not enough training ideas for a separate validation set")
    manifest = {
        "schema_version": 1,
        "config": config.model_dump(),
        "data_sha256": {p.name: sha256(p) for p in paths},
        "fit_idea_ids": [e.idea_id for e in fitting],
        "validation_idea_ids": [e.idea_id for e in validation],
        "test_idea_ids": [e.idea_id for e in test],
        "s21_audit": actual,
        "validation_source": "training ideas only; human test never used by trainer",
    }
    return fitting, validation, manifest


def training_rows(examples: list[Example]) -> list[dict[str, Any]]:
    rubrics = latest_rubrics(ROOT / "rubrics")
    rows = []
    for e in examples:
        messages = to_chat(e, rubrics[e.dimension])["messages"]
        rows.append({"prompt": messages[:2], "completion": messages[2:]})
    return rows


def train(data: Path, output: Path, config: TrainConfig, resume: Path | None = None) -> None:
    fitting, validation, manifest = preflight(data, config)
    manifest_path = output / "training-run.json"
    if resume is not None:
        old = json.loads(manifest_path.read_text(encoding="utf-8"))
        for field in ("config", "data_sha256", "fit_idea_ids", "validation_idea_ids"):
            if old[field] != manifest[field]:
                raise ValueError("resume refused: training inputs/settings changed")
        if not resume.is_dir() or not resume.resolve().is_relative_to(output.resolve()):
            raise ValueError("resume checkpoint must be inside this training output")
    elif output.exists() and any(output.iterdir()):
        raise ValueError("training output exists; choose a fresh directory or explicit checkpoint")

    # Do not install these packages on the ordinary laptop or in CPU-only CI.
    import torch
    from datasets import Dataset
    from peft import LoraConfig, prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from trl import SFTConfig, SFTTrainer

    if not torch.cuda.is_available():
        raise ValueError("QLoRA requires a CUDA GPU; data check works without one")
    bf16 = torch.cuda.is_bf16_supported()
    dtype = torch.bfloat16 if bf16 else torch.float16
    tokenizer = AutoTokenizer.from_pretrained(
        config.model, revision=config.revision, trust_remote_code=False
    )
    tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"
    fit_rows, val_rows = training_rows(fitting), training_rows(validation)
    for row in fit_rows + val_rows:
        length = len(
            tokenizer.apply_chat_template(row["prompt"] + row["completion"], tokenize=True)
        )
        if length > config.max_length:
            raise ValueError("an example exceeds max_length; refusing to truncate its target")
    model = AutoModelForCausalLM.from_pretrained(
        config.model,
        revision=config.revision,
        trust_remote_code=False,
        device_map={"": 0},
        torch_dtype=dtype,
        quantization_config=BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=dtype,
        ),
    )
    model = prepare_model_for_kbit_training(model)
    model.config.use_cache = False
    peft = LoraConfig(
        r=config.rank,
        lora_alpha=config.alpha,
        lora_dropout=config.dropout,
        target_modules="all-linear",
        bias="none",
        task_type="CAUSAL_LM",
    )
    args = SFTConfig(
        output_dir=str(output),
        num_train_epochs=config.epochs,
        per_device_train_batch_size=config.batch_size,
        per_device_eval_batch_size=1,
        gradient_accumulation_steps=config.gradient_accumulation,
        learning_rate=config.learning_rate,
        max_length=config.max_length,
        completion_only_loss=True,
        packing=False,
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        bf16=bf16,
        fp16=not bf16,
        optim="paged_adamw_8bit",
        warmup_ratio=0.03,
        eval_strategy="epoch",
        save_strategy="epoch",
        save_total_limit=2,
        load_best_model_at_end=True,
        metric_for_best_model="eval_loss",
        greater_is_better=False,
        logging_steps=5,
        report_to="none",
        push_to_hub=False,
        seed=config.seed,
        data_seed=config.seed,
    )
    trainer = SFTTrainer(
        model=model,
        args=args,
        processing_class=tokenizer,
        peft_config=peft,
        train_dataset=Dataset.from_list(fit_rows),
        eval_dataset=Dataset.from_list(val_rows),
    )
    manifest.update(
        {
            "status": "running",
            "gpu": torch.cuda.get_device_name(0),
            "precision": "bf16" if bf16 else "fp16",
            "packages": {
                n: importlib.metadata.version(n)
                for n in (
                    "torch",
                    "transformers",
                    "trl",
                    "peft",
                    "bitsandbytes",
                    "datasets",
                    "accelerate",
                )
            },
        }
    )
    save_json(manifest_path, manifest)
    try:
        result = trainer.train(resume_from_checkpoint=str(resume) if resume else None)
        measured = trainer.evaluate()
        if not math.isfinite(measured["eval_loss"]):
            raise ValueError("validation loss is not finite")
        trainer.save_model(str(output / "adapter"))
        tokenizer.save_pretrained(output / "adapter")
        manifest.update(
            {
                "status": "complete",
                "train_metrics": result.metrics,
                "validation_metrics": measured,
                "best_checkpoint": trainer.state.best_model_checkpoint,
            }
        )
    except Exception as exc:
        manifest.update({"status": "failed", "error_type": type(exc).__name__})
        raise
    finally:
        save_json(manifest_path, manifest)


def merge(adapter: Path, output: Path) -> None:
    manifest = json.loads((adapter.parent / "training-run.json").read_text(encoding="utf-8"))
    if manifest.get("status") != "complete":
        raise ValueError("a completed training run is required for merging")
    config = TrainConfig.model_validate(manifest["config"])
    adapter_config = json.loads((adapter / "adapter_config.json").read_text(encoding="utf-8"))
    if adapter_config["base_model_name_or_path"] != config.model:
        raise ValueError("adapter base model does not match the training manifest")
    if output.exists():
        raise ValueError("merge output already exists; choose a new directory")
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    base = AutoModelForCausalLM.from_pretrained(
        config.model,
        revision=config.revision,
        torch_dtype=torch.float16,
        device_map="cpu",
        trust_remote_code=False,
    )
    merged = PeftModel.from_pretrained(base, str(adapter)).merge_and_unload()
    merged.save_pretrained(output, safe_serialization=True, max_shard_size="2GB")
    AutoTokenizer.from_pretrained(str(adapter), trust_remote_code=False).save_pretrained(output)
    save_json(output / "training-run.json", manifest)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "jobs/finetune/config.yaml")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "train"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--data", type=Path, default=ROOT / "data/finetune")
        if name == "train":
            cmd.add_argument("--out", type=Path, required=True)
            cmd.add_argument("--resume", type=Path)
    cmd = sub.add_parser("merge")
    cmd.add_argument("--adapter", type=Path, required=True)
    cmd.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        config = TrainConfig.model_validate(yaml.safe_load(args.config.read_text(encoding="utf-8")))
        if args.command == "check":
            _, _, manifest = preflight(args.data, config)
            print(json.dumps(manifest, indent=2))
        elif args.command == "train":
            train(args.data, args.out, config, args.resume)
        else:
            merge(args.adapter, args.out)
        return 0
    except (OSError, ValueError, KeyError, ImportError) as exc:
        parser.exit(2, f"S22: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
