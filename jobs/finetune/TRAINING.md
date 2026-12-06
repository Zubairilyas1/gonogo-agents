# S22 training and export

Status: **real training run, merge and Q4_K_M GGUF export completed on 2026-12-06**
(measured results below). The GGUF is published as pre-release `scorer-s22-v1`.
This pipeline makes no paid API calls and does not start paid compute or upload anything.

## Data and settings

`config.yaml` proposes Qwen2.5-1.5B-Instruct at a pinned public revision, NF4
double-quantized QLoRA, rank 16, alpha 32, dropout 0.05, learning rate 2e-4,
3 epochs, batch size 1 and accumulation 8. Maximum length is 2,048 tokens;
oversized examples cause an error rather than silent target truncation.

The preflight reruns S21's audit and checks the exact chat files against source
examples and current rubrics. A passing-looking report alone is insufficient.
Ten percent of **training ideas** become validation: for a 240/60 S21 split,
216 fit + 24 validation + 60 untouched human test ideas. The human test set is
never supplied to the trainer, checkpoint selection or hyperparameter tuning.
Loss is computed on assistant completions, not on the evidence/rubric prompt.

## Run in a Linux CUDA notebook or machine

Select available GPU hardware yourself; this repository does not provision it.
Use Python 3.12 and a dedicated environment. Do not install GPU packages on the
ordinary laptop or into the repository's CPU test environment.

From a checkout containing both the final S21 data and this S22 code:

```bash
python -m pip install -r jobs/finetune/requirements.txt -e libs/contracts -e libs/rubrics
python -m pip install -r jobs/finetune/training-requirements.txt
cd jobs/finetune
python -m src.training check --data ../../data/finetune
python -m src.training train --data ../../data/finetune --out /content/s22-run
```

On Kaggle, use a persistent writable location instead of `/content`. Downloads
are public model files, not hosted inference. `trust_remote_code=False`, external
experiment reporting and Hub uploads are disabled. The training dependency pins
target the documented [TRL 0.23.1 SFT API](https://huggingface.co/docs/trl/v0.23.1/en/sft_trainer).

Actual CUDA precision is selected from hardware support (BF16 or FP16). The
generated `training-run.json` records dataset hashes, all split idea IDs, model
revision, package versions, GPU, settings, selected checkpoint and measured train
and validation metrics. It records failure rather than claiming success when a
run fails. Download/copy the output off an ephemeral notebook before ending it.

Resume only the same inputs/settings and an existing checkpoint inside the run:

```bash
python -m src.training train --data ../../data/finetune --out /content/s22-run --resume /content/s22-run/checkpoint-N
```

## Merge and quantize

After actual successful training, merge in a separate process so the quantized
training model is not kept in memory. Ensure sufficient RAM/disk for the full
precision base, merged model, intermediate F16 GGUF and final Q4 file.

```bash
python -m src.training merge --adapter /content/s22-run/adapter --out /content/s22-merged
git clone https://github.com/ggml-org/llama.cpp.git /content/llama.cpp
git -C /content/llama.cpp checkout 9c7185dd28416cf67f5e3b268381f311b5e3da56
python -m pip install -r /content/llama.cpp/requirements.txt
cmake -S /content/llama.cpp -B /content/llama.cpp/build -DGGML_NATIVE=OFF -DLLAMA_CURL=OFF
cmake --build /content/llama.cpp/build --config Release --target llama-quantize -j2
python -m src.gguf_export --merged /content/s22-merged --llama-cpp /content/llama.cpp --out /content/s22-gguf
```

The exporter verifies the pinned converter checkout, runs conversion and Q4_K_M
quantization, checks GGUF magic, and writes the final SHA256, size and model
manifest. It refuses to overwrite an existing output. The intermediate file can
be removed manually after verification; it is not the distributable scorer.

## Actual results and completion

Run of 2026-12-06. Its manifests are copied unchanged into `results/s22/`.
`training-run.json` there has SHA256
`05a72ebd7cabf4ee7f3cbb9028ec23c40b68a917e7522b966c4dd3fbb97f39ae`, the value
`model-manifest.json` records.

| Result | Measured value |
|---|---|
| Data | Final S21 delivery from #173 (`b1458e4`): `train.jsonl` SHA256 `548b4087…7f562`, `test.jsonl` `89cccc96…fc85`, `examples.jsonl` `1b91f828…ee014a` (full hashes in the manifest) |
| Preflight | `python -m src.training check` exited 0 (complete, 240 train / 60 test, no missing cells, no errors) |
| Trained/validation examples | 216 fit + 24 validation, all from **training ideas**. The 60 human test ideas were never used for training or checkpoint selection. |
| Hardware and precision | One local NVIDIA RTX 4050 Laptop GPU (6 GB) in WSL2, BF16 with NF4 QLoRA, instead of Colab/Kaggle. No paid compute. |
| Settings | Exactly `config.yaml`: rank 16, alpha 32, dropout 0.05, LR 2e-4, 3 epochs, batch 1 × accumulation 8 (81 optimizer steps), max length 2048, seed 42 |
| Packages | torch 2.8.0 (cu128), transformers 4.56.2, trl 0.23.1, peft 0.17.1, bitsandbytes 0.47.0, datasets 4.1.0, accelerate 1.10.1 |
| Training time | 1,121 s (18.7 min); mean training loss 0.263 (0.397 at the first log, 0.148 at the last) |
| Validation loss per epoch | 0.3493 (1), **0.3370 (2)**, 0.3478 (3) |
| Selected checkpoint | `checkpoint-54` (epoch 2, lowest validation loss; validation token accuracy 0.896). This adapter was merged and exported. |
| Final GGUF SHA256 and size | `scorer-q4_k_m.gguf`, Q4_K_M, llama.cpp `9c7185d`: SHA256 `1e6713c339556d37b99b80b24d2f65ccc4725ca8e89bfc86c2a6533c9694572b`, 986,047,872 bytes |
| Download URL | Pre-release `scorer-s22-v1`: https://github.com/Zubairilyas1/gonogo-agents/releases/download/scorer-s22-v1/scorer-q4_k_m.gguf (GitHub's asset digest matches the SHA256 above; `model-manifest.json` is attached). Its `published_url` stays null because the manifest is linked by hash and was not rewritten. Weights are never committed to Git. |

Validation loss rose slightly in epoch 3 while training loss kept falling. That is
early overfitting on this small set, which is why the epoch-2 checkpoint was
kept. Lower validation loss does not by itself show better agreement with human
scores; S24 measures that on the held-out human test set.

Before S22 is marked complete: inspect the real training/export manifests, record
the measured values and actual settings in the report/config documentation, and
obtain approval for publishing the concrete artifact. Then publish only the final
GGUF/checksum/manifest to the agreed release or model repository. No automatic
publication is implemented. Never commit weights, intermediate models or secrets.
S23 consumes the published URL and checksum; S24 checks this training provenance.
