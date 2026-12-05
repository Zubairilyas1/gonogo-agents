# S22 training and export

Status: code prepared; **no real training run, validation loss or published model yet**.
S21 must land with its final passing dataset before training. This pipeline makes
no paid API calls and does not start paid compute or upload anything.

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

| Result | Measured value |
|---|---|
| Validation loss | _to fill after a real run_ |
| Trained/validation examples | _to fill from the run manifest_ |
| Final GGUF SHA256 and size | _to fill after conversion_ |
| Download URL | _to fill after authorised publication_ |

Before S22 is marked complete: inspect the real training/export manifests, record
the measured values and actual settings in the report/config documentation, and
obtain approval for publishing the concrete artifact. Then publish only the final
GGUF/checksum/manifest to the agreed release or model repository. No automatic
publication is implemented. Never commit weights, intermediate models or secrets.
S23 consumes the published URL and checksum; S24 checks this training provenance.
