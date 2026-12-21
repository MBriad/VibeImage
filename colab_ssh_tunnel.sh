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
SETUP_ANIMA=0
SETUP_MOSS=0
SETUP_COMFY=0
WITH_NEWBIE=0
WITH_MOSS_LORAS=0
NEWBIE_CONFIG="${COLAB_NEWBIE_CONFIG:-}"
ANIMA_PROFILE="${COLAB_ANIMA_PROFILE:-base}"
COMFY_TAG="${COLAB_COMFY_TAG:-v0.18.0}"
COMFY_TAG_SET=0
CIVITAI_KEY_FILE="${COLAB_CIVITAI_KEY_FILE:-$HOME/.config/anilab/civitai_api_key}"
GPU_SET=0
HIGH_MEM_SET=0
MAX_RETRIES="${COLAB_MAX_RETRIES:-10}"
RETRY_INTERVAL="${COLAB_RETRY_INTERVAL:-60}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  cat <<'EOF'
Usage: colab_ssh_tunnel.sh [OPTIONS]
  --check                Preflight only (tools + Google HTTPS reachability, no GPU requested)
  --login                Run interactive `colab sessions` to save OAuth token to WSL keyring
  --setup-anima          Install ComfyUI + Anima weights (~5.3 GB) and start on port (defaults to T4, Standard RAM)
  --setup-moss           Install latest ComfyUI + MOSS-Image SFT INT8 weights (~14.4 GB) on port (defaults to L4)
  --setup-comfy          Install ComfyUI without downloading model weights and start on port
  --with-newbie          Install ComfyUI-NewBie-LLM-Formatter plugin + MOSS Layout UI (implies --setup-comfy)
  --with-moss-loras      Download the 5 Civitai MOSS LoRAs on Colab using ~/.config/anilab/civitai_api_key (implies --setup-comfy)
  --newbie-config PATH   Local LPF_config.json to upload securely to Colab (default: AniLab/LPF_config.json if present)
  --anima-profile P      Anima weight profile: base | aesthetic | turbo (default: base)
  --comfy-tag TAG        ComfyUI release tag or branch to install (default: v0.18.0, or main with --setup-moss)
  -s, --session NAME     Colab session name (default: anilab-moss, or anilab-anima with --setup-anima)
  -p, --port PORT        Local & remote port to forward (default: 8188)
  --gpu TYPE             GPU if session is auto-created (T4, L4, A100; default: L4, or T4 with --setup-anima)
  --retries N            Max allocation attempts on temporary 503/capacity errors (default: 10)
  --retry-interval S     Seconds to wait between allocation attempts (min 30, default: 60)
  --no-high-mem          Do not request high-RAM shape on auto-create
  --shell                Open an interactive SSH shell in addition to forwarding the port
  --rm                   Stop/unassign the Colab runtime when this tunnel closes
  -h, --help             Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check) CHECK_ONLY=1; shift ;;
    --login) LOGIN_ONLY=1; shift ;;
    --setup-anima) SETUP_ANIMA=1; SETUP_COMFY=1; shift ;;
    --setup-moss) SETUP_MOSS=1; SETUP_COMFY=1; shift ;;
    --setup-comfy) SETUP_COMFY=1; shift ;;
    --with-newbie) WITH_NEWBIE=1; SETUP_COMFY=1; shift ;;
    --with-moss-loras) WITH_MOSS_LORAS=1; SETUP_COMFY=1; shift ;;
    --newbie-config) NEWBIE_CONFIG="$2"; shift 2 ;;
    --anima-profile) ANIMA_PROFILE="$2"; shift 2 ;;
    --comfy-tag) COMFY_TAG="$2"; COMFY_TAG_SET=1; shift 2 ;;
    -s|--session) SESSION="$2"; shift 2 ;;
    -p|--port) PORT="$2"; shift 2 ;;
    --gpu) GPU="$2"; GPU_SET=1; shift 2 ;;
    --retries) MAX_RETRIES="$2"; shift 2 ;;
    --retry-interval) RETRY_INTERVAL="$2"; shift 2 ;;
    --no-high-mem) HIGH_MEM=0; HIGH_MEM_SET=1; shift ;;
    --shell) MODE="shell"; shift ;;
    --rm) AUTO_RM=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ $WITH_NEWBIE -eq 1 && -z "$NEWBIE_CONFIG" && -f "${SCRIPT_DIR}/LPF_config.json" ]]; then
  NEWBIE_CONFIG="${SCRIPT_DIR}/LPF_config.json"
fi
if [[ -n "$NEWBIE_CONFIG" && ! -f "$NEWBIE_CONFIG" ]]; then
  echo "Specified --newbie-config does not exist: $NEWBIE_CONFIG" >&2
  exit 2
fi

# Default Anima setup to T4 Standard RAM so we don't fight for L4/A100
if [[ $SETUP_ANIMA -eq 1 && $SETUP_MOSS -eq 0 ]]; then
  if [[ $GPU_SET -eq 0 && -z "${COLAB_GPU:-}" ]]; then GPU="T4"; fi
  if [[ $HIGH_MEM_SET -eq 0 && -z "${COLAB_HIGH_MEM:-}" ]]; then HIGH_MEM=0; fi
  if [[ "$SESSION" == "anilab-moss" && -z "${COLAB_SESSION:-}" ]]; then SESSION="anilab-anima"; fi
fi
# MOSS-Image requires latest ComfyUI main (moss_image CLIPLoader + EmptyFlux2LatentImage)
if [[ $SETUP_MOSS -eq 1 && $COMFY_TAG_SET -eq 0 && -z "${COLAB_COMFY_TAG:-}" ]]; then
  COMFY_TAG="main"
fi
if [[ $WITH_MOSS_LORAS -eq 1 && ! -f "$CIVITAI_KEY_FILE" && -z "${CIVITAI_API_KEY:-}" ]]; then
  echo "WARNING: --with-moss-loras requested but no key at $CIVITAI_KEY_FILE (or CIVITAI_API_KEY); skipping Civitai download." >&2
  WITH_MOSS_LORAS=0
fi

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
echo "Session: $SESSION | Port: 127.0.0.1:$PORT -> 127.0.0.1:$PORT | GPU: $GPU | High-RAM: $HIGH_MEM | Auto-RM: $AUTO_RM | NewBie: $WITH_NEWBIE | MOSS: $SETUP_MOSS | MossLoRAs: $WITH_MOSS_LORAS"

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
    local stopped=0
    for i in 1 2 3; do
      if colab stop -s "$SESSION"; then
        stopped=1
        break
      fi
      echo "Retry ${i}/3 stopping '$SESSION' in 5s..."
      sleep 5
    done
    if [[ $stopped -ne 1 ]]; then
      echo "WARNING: Check session manually: colab sessions" >&2
    fi
    colab usage || true
  fi
}
trap cleanup EXIT

# 2) Attach via the official command shown in Colab Pro's "Connect over SSH" dialog
PROXY_CMD="colab ssh --proxy-mode -s ${SESSION} -i ${KEY_PATH}"

# 2.5) Optionally bootstrap ComfyUI + Anima weights and/or ComfyUI-NewBie-LLM-Formatter
if [[ $SETUP_COMFY -eq 1 ]]; then
  if [[ $SETUP_ANIMA -eq 1 ]]; then
    case "$ANIMA_PROFILE" in
      turbo|base|aesthetic) ;;
      *) echo "Invalid --anima-profile: $ANIMA_PROFILE (expected turbo, base, or aesthetic)" >&2; exit 2 ;;
    esac
  fi

  # Stage local LPF_config.json BEFORE ComfyUI starts so model_list & style presets load on first boot
  if [[ $WITH_NEWBIE -eq 1 && -n "$NEWBIE_CONFIG" ]]; then
    echo "Staging local LPF_config.json to Colab (chmod 600)..."
    ssh -i "$KEY_PATH" -o IdentitiesOnly=yes \
      -o "ProxyCommand=${PROXY_CMD}" \
      -o "StrictHostKeyChecking=no" \
      -o "UserKnownHostsFile=/dev/null" \
      -o "ConnectTimeout=60" \
      root@colab-runtime "mkdir -p /content/anilab-tunnel && cat > /content/anilab-tunnel/LPF_config.local.json && chmod 600 /content/anilab-tunnel/LPF_config.local.json" < "$NEWBIE_CONFIG"
    sleep 4
  fi

  # Stage Civitai API key (chmod 600, wiped after LoRA download) if --with-moss-loras is enabled
  if [[ $WITH_MOSS_LORAS -eq 1 ]]; then
    echo "Staging Civitai API key securely to Colab (chmod 600, ephemeral)..."
    if [[ -n "${CIVITAI_API_KEY:-}" ]]; then
      printf '%s' "$CIVITAI_API_KEY" | ssh -i "$KEY_PATH" -o IdentitiesOnly=yes \
        -o "ProxyCommand=${PROXY_CMD}" -o "StrictHostKeyChecking=no" -o "UserKnownHostsFile=/dev/null" -o "ConnectTimeout=60" \
        root@colab-runtime "mkdir -p /content/anilab-tunnel && cat > /content/anilab-tunnel/.civitai_key && chmod 600 /content/anilab-tunnel/.civitai_key"
    else
      ssh -i "$KEY_PATH" -o IdentitiesOnly=yes \
        -o "ProxyCommand=${PROXY_CMD}" -o "StrictHostKeyChecking=no" -o "UserKnownHostsFile=/dev/null" -o "ConnectTimeout=60" \
        root@colab-runtime "mkdir -p /content/anilab-tunnel && cat > /content/anilab-tunnel/.civitai_key && chmod 600 /content/anilab-tunnel/.civitai_key" < "$CIVITAI_KEY_FILE"
    fi
    sleep 4
  fi

  echo "Bootstrapping ComfyUI ${COMFY_TAG} (Anima=${SETUP_ANIMA}:${ANIMA_PROFILE}, MOSS=${SETUP_MOSS}, MossLoRAs=${WITH_MOSS_LORAS}, NewBie=${WITH_NEWBIE}) on '$SESSION' (port $PORT)..."
  ssh -i "$KEY_PATH" -o IdentitiesOnly=yes \
    -o "ProxyCommand=${PROXY_CMD}" \
    -o "StrictHostKeyChecking=no" \
    -o "UserKnownHostsFile=/dev/null" \
    -o "ConnectTimeout=120" \
    -o "ServerAliveInterval=15" \
    -o "ServerAliveCountMax=6" \
    root@colab-runtime "ANILAB_PORT=${PORT} ANILAB_COMFY_TAG=${COMFY_TAG} ANILAB_SETUP_ANIMA=${SETUP_ANIMA} ANILAB_SETUP_MOSS=${SETUP_MOSS} ANILAB_WITH_MOSS_LORAS=${WITH_MOSS_LORAS} ANILAB_ANIMA_PROFILE=${ANIMA_PROFILE} ANILAB_WITH_NEWBIE=${WITH_NEWBIE} bash -s" <<'REMOTE_EOF'
set -euo pipefail
TAG="${ANILAB_COMFY_TAG:-v0.18.0}"
BASE="/content/anilab-tunnel"
UI="${BASE}/ComfyUI-${TAG}"
PY="${BASE}/env/bin/python"
LOG="${BASE}/comfyui.log"
PORT="${ANILAB_PORT:-8188}"
SETUP_ANIMA="${ANILAB_SETUP_ANIMA:-0}"
SETUP_MOSS="${ANILAB_SETUP_MOSS:-0}"
WITH_MOSS_LORAS="${ANILAB_WITH_MOSS_LORAS:-0}"
WITH_NEWBIE="${ANILAB_WITH_NEWBIE:-0}"

mkdir -p "$BASE"
python3 -c 'import torch; assert torch.cuda.is_available(), "CUDA required"; print("Remote GPU:", torch.cuda.get_device_name(0))'

if [[ ! -d "$UI" ]]; then
  if [[ "$TAG" == "main" ]]; then
    git clone --depth 1 https://github.com/Comfy-Org/ComfyUI.git "$UI"
  else
    git clone --depth 1 --branch "$TAG" https://github.com/Comfy-Org/ComfyUI.git "$UI"
  fi
fi
if [[ ! -x "$PY" ]]; then
  python3 -m venv --without-pip --system-site-packages "${BASE}/env"
fi
python3 -m pip --python "$PY" install -q -r "${UI}/requirements.txt" huggingface_hub requests

if [[ "$SETUP_ANIMA" == "1" ]]; then
"$PY" - "$UI" "${ANILAB_ANIMA_PROFILE:-base}" <<'PYEOF'
import sys, requests
from pathlib import Path
from huggingface_hub import hf_hub_download

ui = Path(sys.argv[1])
profile = sys.argv[2]
info = requests.get("https://huggingface.co/api/models/circlestone-labs/Anima", timeout=45)
info.raise_for_status()
data = info.json()
rev = data["sha"]
names = [f["rfilename"] for f in data["siblings"]]
dit_defaults = {
    "turbo": "anima-turbo-v1.2b.safetensors",
    "base": "anima-base-v1.0.safetensors",
    "aesthetic": "anima-aesthetic-v1.1.safetensors",
}
targets = {
    "diffusion_models": dit_defaults[profile],
    "text_encoders": "qwen_3_06b_base.safetensors",
    "vae": "qwen_image_vae.safetensors",
}
for folder, fname in targets.items():
    rel = f"split_files/{folder}/{fname}"
    if rel not in names:
        raise ValueError(f"Expected weight missing from repo manifest: {rel}")
    target = ui / "models" / folder / fname
    if target.exists():
        print(f"Already ready: {folder}/{fname}")
        continue
    print(f"Downloading {folder}/{fname} (rev {rev[:8]})...")
    cached = Path(hf_hub_download(repo_id="circlestone-labs/Anima", revision=rev, filename=rel))
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() or target.exists():
        target.unlink()
    target.symlink_to(cached)
    print(f"Linked: {target}")
PYEOF
fi

if [[ "$SETUP_MOSS" == "1" ]]; then
"$PY" - "$UI" <<'MOSS_EOF'
import sys
from pathlib import Path
from huggingface_hub import hf_hub_download

ui = Path(sys.argv[1])
repo_id = "Comfy-Org/MOSS-Image"
rev = "2929efe3cdd506c0a430bcfca70a9a8d805cc095"
targets = [
    ("diffusion_models/moss_image_sft_int8_convrot.safetensors", ui / "models/diffusion_models/moss_image_sft_int8_convrot.safetensors"),
    ("text_encoders/qwen3.5_9b_int8_convrot.safetensors", ui / "models/text_encoders/qwen3.5_9b_int8_convrot.safetensors"),
    ("vae/flux2-vae.safetensors", ui / "models/vae/flux2-vae.safetensors"),
]
for remote, dest in targets:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        print(f"Already ready: {dest.name}")
        continue
    print(f"Downloading {remote} (rev {rev[:8]})...")
    cached = Path(hf_hub_download(repo_id=repo_id, revision=rev, filename=remote))
    if dest.is_symlink() or dest.exists():
        dest.unlink()
    dest.symlink_to(cached)
    print(f"Linked: {dest.name}")
MOSS_EOF
fi

if [[ "$WITH_MOSS_LORAS" == "1" && -f "${BASE}/.civitai_key" ]]; then
"$PY" - "$UI" "${BASE}/.civitai_key" <<'LORA_EOF'
import os, struct, sys, urllib.request
from pathlib import Path

ui = Path(sys.argv[1])
key_file = Path(sys.argv[2])
token = key_file.read_text("utf-8").strip()
loras_dir = ui / "models" / "loras"
loras_dir.mkdir(parents=True, exist_ok=True)

stack = [
    ("01_moss_detail_tweaker_sft_v1.safetensors", 3429070),
    ("02_moss_quality_textslider_sft.safetensors", 3429014),
    ("03_moss_nai5_q5_softglow_v2.safetensors", 3509469),
    ("04_moss_nai5_q3_painterly_v1.safetensors", 3437536),
    ("05_moss_lzzyhale_v1.1.safetensors", 3470288),
]
try:
    for fname, vid in stack:
        dest = loras_dir / fname
        if dest.exists() and dest.stat().st_size > 1_000_000:
            print(f"Already ready: {fname}")
            continue
        url = f"https://civitai.com/api/download/models/{vid}?token={token}"
        print(f"Downloading Civitai MOSS LoRA: {fname} (ver {vid})...")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=180) as r, dest.open("wb") as f:
            while True:
                chunk = r.read(1024 * 1024)
                if not chunk:
                    break
                f.write(chunk)
        with dest.open("rb") as f:
            hdr_len = struct.unpack("<Q", f.read(8))[0]
        if hdr_len > 50_000_000 or hdr_len < 2:
            dest.unlink(missing_ok=True)
            raise RuntimeError(f"Invalid safetensors header for {fname}")
        print(f"Verified: {fname} ({dest.stat().st_size/1048576:.1f} MB)")
finally:
    key_file.unlink(missing_ok=True)
LORA_EOF
fi

if [[ "$WITH_NEWBIE" == "1" ]]; then
  NEWBIE_DIR="${UI}/custom_nodes/ComfyUI-NewBie-LLM-Formatter"
  if [[ ! -d "$NEWBIE_DIR" ]]; then
    echo "Installing ComfyUI-NewBie-LLM-Formatter..."
    git clone --depth 1 https://github.com/SuzumiyaAkizuki/ComfyUI-NewBie-LLM-Formatter.git "$NEWBIE_DIR"
  else
    echo "ComfyUI-NewBie-LLM-Formatter already present."
  fi
  if [[ -f "${NEWBIE_DIR}/requirements.txt" ]]; then
    python3 -m pip --python "$PY" install -q -r "${NEWBIE_DIR}/requirements.txt"
  fi
  if [[ -f "${BASE}/LPF_config.local.json" ]]; then
    cp "${BASE}/LPF_config.local.json" "${NEWBIE_DIR}/LPF_config.json"
    chmod 600 "${NEWBIE_DIR}/LPF_config.json"
    echo "Installed staged local LPF_config.json (chmod 600)."
  elif [[ ! -f "${NEWBIE_DIR}/LPF_config.json" && -f "${NEWBIE_DIR}/LPF_config.json.example" ]]; then
    cp "${NEWBIE_DIR}/LPF_config.json.example" "${NEWBIE_DIR}/LPF_config.json"
    echo "Initialized default LPF_config.json from example."
  fi
fi

# Restart ComfyUI if already running without custom nodes when --with-newbie is requested
if [[ "$WITH_NEWBIE" == "1" ]] && pgrep -f "main.py.*--port ${PORT}.*--disable-all-custom-nodes" >/dev/null 2>&1; then
  echo "Restarting ComfyUI to enable ComfyUI-NewBie-LLM-Formatter nodes..."
  pkill -f "main.py.*--port ${PORT}" || true
  sleep 2
fi

if ! python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${PORT}/system_stats', timeout=2)" >/dev/null 2>&1; then
  cd "$UI"
  LAUNCH_FLAGS=(--listen 127.0.0.1 --port "$PORT" --disable-api-nodes --disable-auto-launch)
  if [[ "$WITH_NEWBIE" != "1" ]]; then
    LAUNCH_FLAGS+=(--disable-all-custom-nodes)
  fi
  nohup "$PY" main.py "${LAUNCH_FLAGS[@]}" </dev/null >"$LOG" 2>&1 &
  CPID=$!
  echo "Waiting for ComfyUI (PID $CPID) on 127.0.0.1:${PORT}..."
  for i in $(seq 1 120); do
    if python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:${PORT}/system_stats', timeout=2)" >/dev/null 2>&1; then
      echo "READY: ComfyUI listening on 127.0.0.1:${PORT} (NewBie=${WITH_NEWBIE})"
      exit 0
    fi
    if ! kill -0 "$CPID" 2>/dev/null; then
      echo "ComfyUI exited early:"
      tail -n 40 "$LOG" || true
      exit 1
    fi
    sleep 1
  done
  tail -n 40 "$LOG" || true
  exit 1
else
  echo "READY: ComfyUI already listening on 127.0.0.1:${PORT}"
fi
REMOTE_EOF
  # Give Colab's single-slot SSH bridge a moment to release the bootstrap session
  sleep 4
fi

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
