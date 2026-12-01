#!/usr/bin/env bash
# Qwen3.8-27B local server (llama.cpp, CUDA, 2x RTX 3060)
# Nothing here modifies drivers, kernel, or system packages.
set -euo pipefail

LLM_DIR="${RIGSCOPE_HOME:-$HOME/llm}"
BIN="$LLM_DIR/bin/llama-b12441"
CUDART="$LLM_DIR/bin/cudart-llama-b12441-bin-ubuntu-cuda-12.8-x64"
MODEL="$LLM_DIR/models/Qwen3.8-27B-UD-Q4_K_XL.gguf"
MMPROJ="$LLM_DIR/models/mmproj-F16.gguf"

# ---- tunables (override with env vars) -------------------------------------
MODE="${MODE:-layer}"        # layer = long context, pipelined
                             # tensor = both GPUs on every layer, ~5x faster, small ctx
CTX="${CTX:-65536}"          # context window in tokens
PORT="${PORT:-8080}"         # web UI + OpenAI-compatible API
REASONING="${REASONING:-default}"   # default|minimal|low|medium|high|xhigh|max
PARALLEL="${PARALLEL:-1}"    # concurrent request slots
THREADS="${THREADS:-10}"     # CPU threads (i5-14400F: 6P + 4E cores)
FIT_TARGET="${FIT_TARGET:-512}"     # MiB of VRAM to leave free per GPU
SPEC="${SPEC:-draft-mtp}"    # speculative decoding: draft-mtp | none

# tensor mode only: GPU0 drives the display (~3.5 GB), so it gets less of the model.
TSPLIT="${TSPLIT:-0.40,0.60}"

# layer mode only: optional manual placement.
#   SPLIT="0.4,0.6"   layer fraction per GPU
#   NGL=64            layers to offload to GPU
SPLIT="${SPLIT:-}"
NGL="${NGL:-}"

# ---- sanity checks ---------------------------------------------------------
for f in "$BIN/llama-server" "$MODEL" "$MMPROJ"; do
  [[ -e "$f" ]] || { echo "ERROR: missing $f" >&2; exit 1; }
done

export LD_LIBRARY_PATH="$BIN:$CUDART${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

ARGS=(
  --model "$MODEL"
  --mmproj "$MMPROJ"
  --alias "qwen3.8-27b"
  --host 127.0.0.1
  --port "$PORT"
  --ctx-size "$CTX"
  --flash-attn on
  --jinja
  --reasoning-format deepseek
  --reasoning-effort "$REASONING"
  --parallel "$PARALLEL"
  --threads "$THREADS"
  --temp 1.0
  --top-p 0.95
  --top-k 20
  --min-p 0.0
  --metrics
)

if [[ "$MODE" == "tensor" ]]; then
  # Tensor parallel: every layer runs on both GPUs at once (needs flash-attn).
  # Constraints measured on this box:
  #   * --fit is unsupported here, so placement is manual.
  #   * the vision projector cannot be GPU-offloaded in this mode (crashes
  #     inside mtmd_model_load), so it runs on CPU.
  #   * small batch/ubatch keeps the compute buffers inside GPU0's headroom.
  export GGML_CUDA_DISABLE_GRAPHS=1
  ARGS+=(
    --split-mode tensor
    --tensor-split "$TSPLIT"
    --n-gpu-layers "${NGL:-all}"
    --fit off
    --no-mmproj-offload
    --cache-type-k f16
    --cache-type-v f16
    --batch-size 512
    --ubatch-size 128
  )
  [[ -n "$SPEC" && "$SPEC" != "none" ]] && ARGS+=(
    --spec-type "$SPEC"
    --spec-draft-n-max 2
    --spec-draft-ngl all
    --spec-draft-type-k q4_0
    --spec-draft-type-v q4_0
  )
else
  # Layer split is the right mode for a x1 PCIe link (one handoff per token).
  ARGS+=(
    --split-mode layer
    --cache-type-k q8_0
    --cache-type-v q8_0
    --fit on
    --fit-target "$FIT_TARGET"
  )
  [[ -n "$SPLIT" ]] && ARGS+=(--tensor-split "$SPLIT")
  [[ -n "$NGL"   ]] && ARGS+=(--n-gpu-layers "$NGL")
  # Built-in MTP head: ~60% faster decode, ~82% draft acceptance measured here.
  [[ -n "$SPEC" && "$SPEC" != "none" ]] && ARGS+=(--spec-type "$SPEC")
fi

exec "$BIN/llama-server" "${ARGS[@]}" "$@"
