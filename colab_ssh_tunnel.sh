#!/usr/bin/env bash
# Official Google Colab SSH port-forward tunnel (no ngrok / cloudflared).
# Maps Colab's localhost:8188 (headless ComfyUI) -> local http://127.0.0.1:8188
set -euo pipefail

export PATH="$HOME/.local/bin:$PATH"

SESSION="${COLAB_SESSION:-anilab-moss}"
PORT="${COLAB_TUNNEL_PORT:-8188}"
GPU="${COLAB_GPU:-L4}"
HIGH_MEM="${COLAB_HIGH_MEM:-1}"
PROXY_PORT="${COLAB_PROXY_PORT:-7897}"
KEY_PATH="$HOME/.ssh/id_ed25519_colab"
MODE="forward"
AUTO_RM=0
CHECK_ONLY=0
LOGIN_ONLY=0
MAX_RETRIES="${COLAB_MAX_RETRIES:-10}"
RETRY_INTERVAL="${COLAB_RETRY_INTERVAL:-60}"

usage() {
  cat <<'EOF'
Usage: colab_ssh_tunnel.sh [OPTIONS]
  --check              Preflight only (tools + Google HTTPS reachability, no GPU requested)
  --login              Run interactive `colab sessions` to save OAuth token to WSL keyring
  -s, --session NAME   Colab session name (default: anilab-moss)
  -p, --port PORT      Local & remote port to forward (default: 8188)
  --gpu TYPE           GPU if session is auto-created (T4, L4, A100; default: L4)
  --retries N          Max allocation attempts on temporary 503/capacity errors (default: 10)
  --retry-interval S   Seconds to wait between allocation attempts (min 30, default: 60)
  --no-high-mem        Do not request high-RAM shape on auto-create
  --shell              Open an interactive SSH shell in addition to forwarding the port
  --rm                 Stop/unassign the Colab runtime when this tunnel closes
  -h, --help           Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check) CHECK_ONLY=1; shift ;;
    --login) LOGIN_ONLY=1; shift ;;
    -s|--session) SESSION="$2"; shift 2 ;;
    -p|--port) PORT="$2"; shift 2 ;;
    --gpu) GPU="$2"; shift 2 ;;
    --retries) MAX_RETRIES="$2"; shift 2 ;;
    --retry-interval) RETRY_INTERVAL="$2"; shift 2 ;;
    --no-high-mem) HIGH_MEM=0; shift ;;
    --shell) MODE="shell"; shift ;;
    --rm) AUTO_RM=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

# Configure WSL -> Windows host proxy when available (matches existing google-network.py)
if [[ -z "${HTTPS_PROXY:-}" ]]; then
  GATEWAY="$(ip route show default 2>/dev/null | awk '{print $3; exit}' || true)"
  if [[ -n "$GATEWAY" ]]; then
    export HTTPS_PROXY="http://${GATEWAY}:${PROXY_PORT}"
    export https_proxy="$HTTPS_PROXY"
    export HTTP_PROXY="$HTTPS_PROXY"
    export http_proxy="$HTTPS_PROXY"
  fi
fi
export NO_PROXY="localhost,127.0.0.1"
export no_proxy="localhost,127.0.0.1"

for bin in colab ssh ssh-keygen python3; do
  if ! command -v "$bin" >/dev/null 2>&1; then
    echo "Missing required tool in WSL: $bin" >&2
    exit 1
  fi
done

echo "Tools OK: $(command -v colab) | $(command -v ssh)"
echo "Proxy: ${HTTPS_PROXY:-<none>}"
echo "Session: $SESSION | Port: 127.0.0.1:$PORT -> 127.0.0.1:$PORT | GPU: $GPU | High-RAM: $HIGH_MEM | Auto-RM: $AUTO_RM"

# Verify Google HTTPS endpoints before attempting auth / SSH
python3 - <<'PY'
from concurrent.futures import ThreadPoolExecutor
import requests

domains = ["oauth2.googleapis.com", "colab.research.google.com", "colab.pa.googleapis.com"]
def check(d):
    url = f"https://{d}" + ("/token" if d == "oauth2.googleapis.com" else "/")
    try:
        r = requests.head(url, timeout=8, allow_redirects=False)
        ok = (200 <= r.status_code < 500) and r.status_code != 407
        print(f"  {d}: HTTP {r.status_code}")
        return ok
    except requests.RequestException as exc:
        print(f"  {d}: {type(exc).__name__}")
        return False

with ThreadPoolExecutor(3) as pool:
    ok = all(pool.map(check, domains))
if not ok:
    raise SystemExit("Preflight failed: check your Windows proxy before running.")
print("PASS: Google HTTPS preflight")
PY

if [[ $CHECK_ONLY -eq 1 ]]; then
  echo "DRY RUN (--check): no SSH key created, no Colab session started."
  exit 0
fi

if [[ $LOGIN_ONLY -eq 1 ]]; then
  echo "Starting interactive Colab OAuth login (token will be saved to WSL keyring)..."
  exec colab sessions
fi

# Dedicated SSH key inside WSL (leaves existing Windows SSH keys untouched)
mkdir -p "$HOME/.ssh"
chmod 700 "$HOME/.ssh"
if [[ ! -f "$KEY_PATH" ]]; then
  ssh-keygen -t ed25519 -N "" -f "$KEY_PATH" -C "anilab-colab-wsl"
fi

if (( RETRY_INTERVAL < 30 )); then
  RETRY_INTERVAL=30
fi

# 1) Create the session explicitly BEFORE ssh ProxyCommand so ConnectTimeout never kills
#    runtime assignment mid-POST and leaves an orphaned GPU billing.
#    Wait politely between attempts when capacity returns 503 / temporary refusal.
if ! colab status -s "$SESSION" >/dev/null 2>&1; then
  NEW_ARGS=(-s "$SESSION" --gpu "$GPU")
  if [[ $HIGH_MEM -eq 1 ]]; then
    NEW_ARGS+=(--high-mem)
  fi
  created=0
  for ((attempt=1; attempt<=MAX_RETRIES; attempt++)); do
    echo "Creating Colab session '$SESSION' (${GPU}) [attempt ${attempt}/${MAX_RETRIES}]..."
    if colab new "${NEW_ARGS[@]}"; then
      created=1
      break
    fi
    # Guard against a slow server-side assignment succeeding after a client error
    if colab status -s "$SESSION" >/dev/null 2>&1; then
      echo "Session '$SESSION' appeared on server after retryable response."
      created=1
      break
    fi
    if (( attempt < MAX_RETRIES )); then
      echo "Allocation unavailable; waiting ${RETRY_INTERVAL}s before retrying..."
      sleep "$RETRY_INTERVAL"
    fi
  done
  if [[ $created -ne 1 ]]; then
    echo "Failed to allocate '$SESSION' (${GPU}) after ${MAX_RETRIES} attempts." >&2
    exit 1
  fi
fi

cleanup() {
  if [[ $AUTO_RM -eq 1 ]]; then
    echo "Stopping Colab session '$SESSION' (--rm)..."
    colab stop -s "$SESSION" || echo "Check session manually: colab sessions"
  fi
}
trap cleanup EXIT

# 2) Attach via the official command shown in Colab Pro's "Connect over SSH" dialog
PROXY_CMD="colab ssh --proxy-mode -s ${SESSION} -i ${KEY_PATH}"

SSH_ARGS=(
  -i "$KEY_PATH"
  -o "IdentitiesOnly=yes"
  -o "ProxyCommand=${PROXY_CMD}"
  -o "StrictHostKeyChecking=no"
  -o "UserKnownHostsFile=/dev/null"
  -o "ConnectTimeout=120"
  -o "ExitOnForwardFailure=yes"
  -o "ServerAliveInterval=30"
  -o "ServerAliveCountMax=3"
  -L "${PORT}:127.0.0.1:${PORT}"
)

if [[ "$MODE" == "forward" ]]; then
  SSH_ARGS+=(-N)
  echo "Opening official Colab SSH tunnel -> http://127.0.0.1:${PORT} (Ctrl+C to close)..."
else
  echo "Opening official Colab SSH shell + port forward -> http://127.0.0.1:${PORT}..."
fi

exec ssh "${SSH_ARGS[@]}" root@colab-runtime
