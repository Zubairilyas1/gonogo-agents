#!/usr/bin/env bash
# Local model for the kind cluster (development only; the real M10 scorer is S23).
#
# Runs Ollama as a container on kind's Docker network (no port opened on the laptop),
# registers a model under the name the services expect (scorer-lora), and points the
# in-cluster Service "scorer" at it. A NetworkPolicy lets only the model-calling pods
# (validators, ideation, critic) reach it; default-deny egress still applies to the rest.
#
#   GGUF=D:/Models/.../model.gguf bash scripts/kind_local_llm.sh   # a model file you have
#   MODEL=qwen2.5:7b bash scripts/kind_local_llm.sh                # or download one
#
# 3B models are fast but often break the scorer schema (e.g. a 0-5 score in a 0-1
# confidence field); a 7B model gives valid scores. Uses the NVIDIA GPU when present.
set -euo pipefail

CTX=kind-gonogo
NS=idea-validator
MODEL="${MODEL:-qwen2.5:7b}"
GGUF="${GGUF:-}"
IMAGE=ollama/ollama:0.12.6
NAME=gonogo-ollama
k() { kubectl --context "$CTX" "$@"; }

# Use the NVIDIA GPU when there is one (a 3B model fits in 4 GB); 4 parallel slots so the
# four scorers do not queue behind each other.
GPU_FLAGS=()
command -v nvidia-smi >/dev/null 2>&1 && GPU_FLAGS=(--gpus all)
if ! docker inspect "$NAME" >/dev/null 2>&1; then
  docker run -d --name "$NAME" --network kind --restart unless-stopped "${GPU_FLAGS[@]}" \
    -e OLLAMA_NUM_PARALLEL=4 -e OLLAMA_KEEP_ALIVE=24h \
    -v gonogo-ollama:/root/.ollama "$IMAGE" >/dev/null
fi
docker start "$NAME" >/dev/null
until docker exec "$NAME" ollama list >/dev/null 2>&1; do sleep 2; done

if [[ -n "$GGUF" ]]; then
  echo "registering $(basename "$GGUF") as scorer-lora"
  # A raw GGUF gets the template "{{ .Prompt }}", which silently drops the system prompt
  # (all the scoring rules). Qwen models use ChatML, so say so explicitly.
  docker exec -i "$NAME" sh -c 'cat > /tmp/Modelfile' <<MODELFILE
FROM /gguf/$(basename "$GGUF")
TEMPLATE """{{- range .Messages }}<|im_start|>{{ .Role }}
{{ .Content }}<|im_end|>
{{ end }}<|im_start|>assistant
"""
PARAMETER stop "<|im_end|>"
PARAMETER temperature 0
MODELFILE
  docker exec "$NAME" sh -c 'ollama create scorer-lora -f /tmp/Modelfile' >/dev/null
else
  echo "pulling $MODEL (first time only)"
  docker exec "$NAME" ollama pull "$MODEL"
  docker exec "$NAME" ollama cp "$MODEL" scorer-lora
fi

IP="$(docker inspect -f '{{(index .NetworkSettings.Networks "kind").IPAddress}}' "$NAME")"
echo "ollama at $IP:11434 on the kind network"

k apply -f - <<EOF
# Service without a selector: its endpoint is the Ollama container on the kind network.
apiVersion: v1
kind: Service
metadata:
  name: scorer
  namespace: $NS
  labels: { app: scorer, app.kubernetes.io/part-of: gonogo-agents }
spec:
  ports:
    - { name: http, port: 8000, targetPort: 11434 }
---
apiVersion: discovery.k8s.io/v1
kind: EndpointSlice
metadata:
  name: scorer-local
  namespace: $NS
  labels: { kubernetes.io/service-name: scorer }
addressType: IPv4
ports:
  - { name: http, port: 11434, protocol: TCP }
endpoints:
  - addresses: ["$IP"]
---
# Only the pods that call the model may reach it.
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: model-callers-to-local-llm
  namespace: $NS
spec:
  podSelector:
    matchExpressions:
      - { key: app, operator: In, values: [validators, ideation, critic] }
  policyTypes: [Egress]
  egress:
    - to:
        - ipBlock: { cidr: $IP/32 }
      ports:
        - { protocol: TCP, port: 11434 }
EOF

# One local GPU answers the model calls one by one, so the 4 parallel scorer calls queue:
# give each model call 150 s (not 60), the orchestrator's service calls room for two
# attempts, and let discover score its survivors one at a time.
k -n "$NS" patch configmap llm --type merge -p '{"data":{"LOCAL_MODEL_TIMEOUT_S":"150"}}' >/dev/null
k -n "$NS" set env deploy/orchestrator SERVICE_TIMEOUT_S=320 VALIDATE_CALL_TIMEOUT_S=300 DISCOVER_VALIDATE_CONCURRENCY=1 DISCOVER_VALIDATE_TIMEOUT_S=900 >/dev/null

# The model-calling pods read the llm ConfigMap at start, so restart them.
k -n "$NS" rollout restart deploy/validators deploy/ideation deploy/critic >/dev/null
if [[ -n "$GGUF" ]]; then echo "scorer -> $(basename "$GGUF") ready"; else echo "scorer -> $MODEL ready"; fi
