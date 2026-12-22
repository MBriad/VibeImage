#!/usr/bin/env bash
# Priority fallback GPU grabber & safe zero-billing stopper for Google Colab CLI.
# Usage:
#   scripts/colab_gpu_grabber.sh --gpus "A100,L4,T4" -s krea2-6lora --retries 15 --interval 45
#   scripts/colab_gpu_grabber.sh -s krea2-6lora --stop
set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"

GPUS="A100,L4"
SESSION="anilab-gpu"
RETRIES=15
INTERVAL=45
HIGH_MEM_MODE="auto" # auto | on | off
STOP_ONLY=0

usage() {
  cat <<'EOF'
Usage: colab_gpu_grabber.sh [OPTIONS]
  --gpus LIST          Comma-separated priority list (e.g. "A100,L4,T4"; default: "A100,L4")
  -s, --session NAME   Colab session name (default: anilab-gpu)
  --retries N          Max polling rounds across the GPU list (default: 15)
  --interval S         Seconds to wait between rounds (min 30, default: 45)
  --high-mem           Force --high-mem for all GPUs
  --no-high-mem        Disable --high-mem for all GPUs
  --stop               Stop session (3x retry) and verify Usage rate: 0.00/hr & Active assignments: 0
  -h, --help           Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --gpus) GPUS="$2"; shift 2 ;;
    -s|--session) SESSION="$2"; shift 2 ;;
    --retries) RETRIES="$2"; shift 2 ;;
    --interval) INTERVAL="$2"; shift 2 ;;
    --high-mem) HIGH_MEM_MODE="on"; shift ;;
    --no-high-mem) HIGH_MEM_MODE="off"; shift ;;
    --stop) STOP_ONLY=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ "$INTERVAL" -lt 30 ]]; then
  echo "[grabber] Clamping --interval from ${INTERVAL}s to 30s" >&2
  INTERVAL=30
fi

if ! command -v colab >/dev/null 2>&1; then
  echo "[grabber] ERROR: 'colab' CLI not found on PATH ($PATH)" >&2
  exit 1
fi

session_exists_on_server() {
  local out
  out="$(colab sessions 2>&1 || true)"
  if echo "$out" | grep -qE "^[[:space:]]*${SESSION}([[:space:]]|$)"; then
    return 0
  fi
  if echo "$out" | grep -qE "\b${SESSION}\b"; then
    return 0
  fi
  return 1
}

stop_and_verify() {
  local attempt usage_out sessions_out
  echo "[grabber] Stopping session '${SESSION}' (up to 3 attempts)..."
  for attempt in 1 2 3; do
    echo "[grabber] Stop attempt ${attempt}/3..."
    colab stop -s "$SESSION" || true
    sleep 3
    sessions_out="$(colab sessions 2>&1 || true)"
    echo "$sessions_out"
    if ! echo "$sessions_out" | grep -qE "\b${SESSION}\b"; then
      echo "[grabber] Session '${SESSION}' no longer listed on server."
      break
    fi
    sleep 3
  done

  echo "[grabber] Verifying billing status via 'colab usage'..."
  usage_out="$(colab usage 2>&1 || true)"
  echo "$usage_out"
  if echo "$usage_out" | grep -q "Usage rate: 0.00/hr" && echo "$usage_out" | grep -q "Active assignments: 0"; then
    echo "[grabber] VERIFIED: Usage rate: 0.00/hr | Active assignments: 0"
    return 0
  fi
  echo "[grabber] WARNING: Billing not confirmed zero! Please check 'colab sessions' and 'colab usage' immediately." >&2
  return 1
}

if [[ "$STOP_ONLY" -eq 1 ]]; then
  stop_and_verify
  exit $?
fi

# Check if session already exists
if session_exists_on_server; then
  echo "[grabber] Session '${SESSION}' is already active on server."
  colab status -s "$SESSION" || true
  exit 0
fi

IFS=',' read -r -a GPU_LIST <<< "$GPUS"

for (( round=1; round<=RETRIES; round++ )); do
  echo "[grabber] === Round ${round}/${RETRIES} (priority: ${GPUS}) ==="
  for raw_g in "${GPU_LIST[@]}"; do
    g="$(echo "$raw_g" | tr -d '[:space:]' | tr '[:lower:]' '[:upper:]')"
    [[ -z "$g" ]] && continue
    case "$g" in
      T4|L4|G4|H100|A100) ;;
      *)
        echo "[grabber] ERROR: Unsupported GPU '$g' (allowed: T4, L4, G4, H100, A100)" >&2
        exit 2
        ;;
    esac

    use_high_mem=0
    if [[ "$HIGH_MEM_MODE" == "on" ]]; then
      use_high_mem=1
    elif [[ "$HIGH_MEM_MODE" == "auto" && "$g" != "T4" ]]; then
      use_high_mem=1
    fi

    cmd=(colab new -s "$SESSION" --gpu "$g")
    if [[ "$use_high_mem" -eq 1 ]]; then
      cmd+=(--high-mem)
    fi

    echo "[grabber] Trying ${cmd[*]} ..."
    if out="$("${cmd[@]}" 2>&1)"; then
      echo "$out"
      echo "ALLOCATED_GPU=${g}"
      exit 0
    else
      rc=$?
      echo "[grabber] Failed (${g}, rc=${rc}): ${out}" >&2
      # Guard against orphan VM appearing after retryable/timeout response
      if session_exists_on_server; then
        echo "[grabber] Session '${SESSION}' appeared on server after error response!"
        echo "ALLOCATED_GPU=${g}"
        exit 0
      fi
    fi
  done

  if [[ "$round" -lt "$RETRIES" ]]; then
    echo "[grabber] All GPUs unavailable in round ${round}; sleeping ${INTERVAL}s..."
    sleep "$INTERVAL"
  fi
done

echo "[grabber] ERROR: Failed to allocate any GPU in (${GPUS}) after ${RETRIES} rounds." >&2
exit 1
