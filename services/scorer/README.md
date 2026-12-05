# M10 scorer (S23)

Status: API, retry/validation, verified-download init and optional Kubernetes
manifests are prepared. **Scoring a real S22 GGUF on CPU is still pending.** No
model file is bundled and this change does not replace the running development
stand-in automatically.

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

## Finish S23

After the S22 artifact is available, run the actual container/sidecar on CPU,
require readiness, score a sample with real evidence, test an invalid output and
confirm there is no paid fallback. Record model SHA256, actual response, latency
and logs. Mock tests and an API image build alone do not satisfy this final step.
