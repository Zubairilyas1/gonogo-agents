# M10 scorer (S23)

Status: **the real S22 GGUF was served and scored on CPU on 2026-12-06** (see
"Measured local CPU run" below). The GGUF is published as pre-release
`scorer-s22-v1`, and `k8s/scorer` now carries its URL and SHA256. No model file is bundled, and this change does
not replace the running development stand-in automatically.

## Interfaces

- `GET /health`: API process is alive; does not pretend a model is loaded.
- `GET /ready`: checks the local llama.cpp `/health`; returns 503 while missing/loading.
- `POST /score`: `{rubric: "risk@v1", idea: "...", evidence: [EvidenceItem], profile?: StudentProfile}`
  returns the shared `DimensionScore`. Empty evidence abstains without inference.
  Unknown citations, invalid JSON, out-of-range scores and nonzero-confidence
  abstentions trigger one retry, then HTTP 503. Citation validity is not proof
  of semantic support; S21's grounding requirements still matter.
- `POST /v1/chat/completions`: the OpenAI-compatible interface already used by
  M9 validators through `libs/llm`. It accepts nonstreaming chat, a JSON object or
  JSON schema response format, and validates the output before returning it.
  External schema references are refused without fetching them.

The model cannot be selected from request input: only the configured alias is
accepted. Usage includes tokens from both attempts. JSON logs record retries,
latency, tokens and `fallback=false`; the API cost is zero for local inference.
The existing M9 trace records continue to describe its model calls.

**User-requested deviation:** the work plan's hosted fallback is disabled. Two
failed local attempts return an explicit failure; no API key/provider environment
is read. Also leave the calling services' hosted name/base URL unset so their
own `libs/llm` fallback is not configured. This service never contacts a paid API.

## Local CPU run after S22

Use the actual published S22 GGUF and checksum, not an unrelated base/stand-in:

```bash
cd services/scorer
python -m src.download_model --url HTTPS_MODEL_URL --sha256 ACTUAL_SHA256 --out /models/scorer.gguf
```

Run a llama.cpp CPU server (the Kubernetes manifest records the pinned Linux
amd64 server image) on port 8081 with the verified model:

```bash
llama-server -m /models/scorer.gguf --host 127.0.0.1 --port 8081 --ctx-size 4096 --alias scorer-lora
uvicorn --factory src.main:create_app --host 127.0.0.1 --port 8000
```

Use separate terminals. No Ollama installation is required by this service.
`SCORER_BACKEND_URL` defaults to the local server and only accepts local/service
HTTP hosts. `SCORER_TIMEOUT_S` defaults to 150 seconds per attempt. Measure real
latency before changing caller timeouts or claiming production throughput.

Build the API from the repository root:

```bash
docker build -f services/scorer/Dockerfile -t gonogo-scorer:COMMIT .
```

Native GGUF inference is kept in the sidecar so ordinary Python CI does not need
to compile llama.cpp or install model weights.

M9 requests grouped scores and extra fields such as estimated hours, whereas
S21's training examples contain individual dimension labels. The HTTP/schema
interface is compatible; actual grouped-output quality still needs an integration
run with the trained model before claiming the system works end to end.

## Optional Kubernetes deployment

`k8s/scorer` is deliberately outside the default kustomization until a real S22
artifact exists. Replace the API/init image tag with a built image; fill the
public GGUF URL and exact SHA256 in `scorer-model`. An empty configuration fails
the init container instead of serving a different model. Downloads are bounded,
require HTTPS and verify both the GGUF signature and SHA256; partial files are
removed after a failed download. Existing invalid files are never overwritten.

Before deployment, coordinate removal of the development stand-in's manually
managed `scorer-local` EndpointSlice so traffic cannot mix trained and stand-in
models. Do not remove it until the replacement and rollback plan are ready.
The new API uses the same `scorer:8000/v1` address. Verify NetworkPolicy permits
model callers to reach it; do not deploy or change policies as a side effect of
building the image. Model/init resource limits are initial estimates, not measured
S22 performance. The optional manifests are schema-checked in CI.

## Kind cluster run with a pre-staged model (2026-12-06)

Pod internet egress stays blocked (only `app=tools` may leave the namespace), so the
model is pre-staged on the node instead of downloaded. `k8s/scorer-kind-prestaged`
mounts `/var/local/gonogo-models` read-only in place of the download `emptyDir` and pins
the pod to `gonogo-worker`. The init container still verifies the GGUF signature and the
`scorer-model` SHA256, and refuses to start on a mismatch. The base manifests and
NetworkPolicies are unchanged.

```bash
kind create cluster --config k8s/kind/cluster.yaml          # kind v0.33.0, then Calico v3.28.2
docker build -f services/scorer/Dockerfile -t gonogo-scorer:<commit> . && kind load docker-image gonogo-scorer:<commit> --name gonogo
docker exec gonogo-worker mkdir -p /var/local/gonogo-models
docker cp scorer-q4_k_m.gguf gonogo-worker:/var/local/gonogo-models/scorer.gguf   # the scorer-s22-v1 asset
kubectl --context kind-gonogo apply -f k8s/base/namespace.yaml -f k8s/netpol/egress.yaml
kubectl --context kind-gonogo apply -k k8s/scorer-kind-prestaged
```

Measured on a 2-node kind cluster (Kubernetes v1.37.0, Calico enforcing the repo policies),
laptop with 4 CPUs and 4 GB for Docker:

- Rollout complete with the pod `2/2` Running and 0 restarts. The init log reads `GGUF verified and ready.`
  (no download). `sha256sum /models/scorer.gguf` inside the llama container gives `1e6713c3…572b`.
- Through the `scorer` Service, `/health` and `/ready` both return 200 (`scorer-lora`). Real `/score` on the same three S21
  training examples gave 2 / 3 / 4, identical to the local run, in 21.8–33.7 s with the manifest's
  2 llama threads. Empty evidence abstained in 40 ms.
- Peak memory (cgroup `memory.peak`): llama 1.46 GiB (request 2Gi, limit 3Gi) and API 92 MiB
  (request 128Mi, limit 256Mi).
- Egress check from the scorer pod: an HTTPS request to github.com timed out, so the NetworkPolicy
  still blocks the internet. The model came from pre-staging.

Not covered by this run:

- A full application run. The other 12 services and datastores do not fit on this laptop, so
  that check belongs on the integration cluster.
- Rollback. It was documented but not executed here. `kubectl delete -k k8s/scorer-kind-prestaged`
  removes the trained scorer and its `scorer` Service. `scripts/kind_local_llm.sh` then recreates
  the development stand-in, a selectorless `scorer` Service with the `scorer-local` EndpointSlice.
  Delete the S23 Service first, because both use the name `scorer`.

## Finish S23

After the S22 artifact is available, run the actual container/sidecar on CPU,
require readiness, score a sample with real evidence, test an invalid output and
confirm there is no paid fallback. Record model SHA256, actual response, latency
and logs. Mock tests and an API image build alone do not satisfy this final step.

### Measured local CPU run (2026-12-06)

- Model: the S22 `scorer-q4_k_m.gguf` (SHA256
  `1e6713c339556d37b99b80b24d2f65ccc4725ca8e89bfc86c2a6533c9694572b`, 986,047,872 bytes)
  on the pinned llama.cpp `9c7185d` server: `--ctx-size 4096 --threads 4 --alias scorer-lora --jinja`,
  on 127.0.0.1:8081. This API ran with uvicorn on 127.0.0.1:8000.
- `/health` 200. `/ready` 200 with `{"status":"ready","model":"scorer-lora"}`.
- Real `/score` on three S21 **training** examples (no human test items) with their
  real evidence: HTTP 200 and schema-valid answers citing only supplied ids. Scores were
  demand_pain 2, feasibility 3 and risk 4, against S21 labels of 2, 2 and 5.
  Latency was 21.3–23.5 s per score (prompt ~56 tok/s, generation ~13.4 tok/s, 4 AVX2 threads).
  Empty evidence abstained in 19 ms without inference.
- **Prompt fix found by this run:** the first `/score` prompt differed from the S21/S22
  training chat, and the fine-tuned model abstained on all three samples. `/score` now sends
  exactly `build_dataset.SYSTEM` and `prompt()`. `test_score_sends_exactly_the_s22_training_chat`
  guards this.
- Invalid output (a loopback fake backend returning non-JSON): two attempts, then HTTP 503
  `local model failed twice; paid fallback is disabled`. The log line records
  `"fallback": false, "api_cost_usd": 0`.
- Memory: llama-server peak RSS 1.86 GiB, API 64 MiB. The sidecar memory request is now
  2Gi (limit 3Gi). With `--threads 2` in the manifest, expect roughly twice the
  latency above. Keep caller timeouts (150 s per attempt) well above this.
