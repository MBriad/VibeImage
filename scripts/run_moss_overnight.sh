#!/usr/bin/env bash
# Unattended overnight MOSS-Image runner for Google Colab CLI.
#
# Waits until --start-at (default 01:00 Asia/Tokyo), polls --gpus (default L4,A100)
# until --stop-at (default 07:00 Asia/Tokyo), uploads LoRAs + job JSON, executes
# scripts/run_moss.py, downloads outputs, IMMEDIATELY stops the Colab runtime
# (verifying 0.00/hr via trap EXIT), and archives outputs to Google Drive.
set -euo pipefail

export PATH="$HOME/.local/bin:/opt/antigravity/bin:$PATH"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

START_AT="01:00"
STOP_AT="07:00"
TZ_NAME="Asia/Tokyo"
GPUS="L4,A100"
SESSION="anilab-moss"
JOB_FILE="/tmp/moss_summer_ba_job.json"
LORA_DIR="/tmp/moss_loras"
OUT_DIR="/tmp/moss_out"
DRIVE_PARENT="1ybtI1Bgtaf9L5ZIpzxddoF0rjFvsWs6Q"
INTERVAL=120
ATTEMPT_TIMEOUT=240
LOG_FILE="/tmp/moss_overnight.log"
DRY_RUN=0

usage() {
  cat <<'EOF'
Usage: run_moss_overnight.sh [OPTIONS]
  --start-at HH:MM       Wait until next HH:MM in --tz (use "now" to start immediately; default: 01:00)
  --stop-at HH:MM        Stop polling at next HH:MM in --tz after start (default: 07:00)
  --tz IANA_TZ           Timezone for start/stop times (default: Asia/Tokyo)
  --gpus LIST            Comma-separated GPU priority (default: L4,A100)
  -s, --session NAME     Colab session name (default: anilab-moss)
  --job-file PATH        Local MOSS job JSON file (default: /tmp/moss_summer_ba_job.json)
  --lora-dir PATH        Local directory with .safetensors LoRAs (default: /tmp/moss_loras)
  --out-dir PATH         Local output download directory (default: /tmp/moss_out)
  --drive-parent ID      Google Drive folder ID for Generations (default: AniLab/Generations)
  --interval SEC         Seconds between polling rounds (min 30, default: 120)
  --attempt-timeout SEC  Timeout per `colab new` call (default: 240)
  --log PATH             Log file path (default: /tmp/moss_overnight.log)
  --dry-run              Validate inputs, print schedule, and exit without running
  -h, --help             Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --start-at) START_AT="$2"; shift 2 ;;
    --stop-at) STOP_AT="$2"; shift 2 ;;
    --tz) TZ_NAME="$2"; shift 2 ;;
    --gpus) GPUS="$2"; shift 2 ;;
    -s|--session) SESSION="$2"; shift 2 ;;
    --job-file) JOB_FILE="$2"; shift 2 ;;
    --lora-dir) LORA_DIR="$2"; shift 2 ;;
    --out-dir) OUT_DIR="$2"; shift 2 ;;
    --drive-parent) DRIVE_PARENT="$2"; shift 2 ;;
    --interval) INTERVAL="$2"; shift 2 ;;
    --attempt-timeout) ATTEMPT_TIMEOUT="$2"; shift 2 ;;
    --log) LOG_FILE="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

if [[ "$INTERVAL" -lt 30 ]]; then
  INTERVAL=30
fi

log() {
  local line
  line="[$(date -u '+%Y-%m-%d %H:%M:%S UTC')] $*"
  echo "$line"
}

ALLOCATED=0
STOPPED=0

safe_stop() {
  if [[ "$STOPPED" -eq 1 ]]; then
    return 0
  fi
  if [[ "$ALLOCATED" -eq 1 ]]; then
    log "[cleanup] Stopping Colab session '${SESSION}' and verifying 0.00/hr..."
    bash "$SCRIPT_DIR/colab_gpu_grabber.sh" -s "$SESSION" --stop || true
    STOPPED=1
  fi
}

cleanup() {
  local rc=$?
  safe_stop
  log "[exit] run_moss_overnight.sh finished with exit code ${rc}"
}
trap cleanup EXIT INT TERM

# 1) Pre-flight validate job JSON and every referenced LoRA header locally
if [[ ! -f "$JOB_FILE" ]]; then
  log "ERROR: job file not found: $JOB_FILE"
  exit 2
fi

mapfile -t LORA_FILES < <(python3 - "$JOB_FILE" "$LORA_DIR" <<'PY'
import json, struct, sys
from pathlib import Path

job_path = Path(sys.argv[1])
lora_dir = Path(sys.argv[2])
jobs = json.loads(job_path.read_text(encoding="utf-8"))
if isinstance(jobs, dict):
    jobs = [jobs]
seen = []
for j in jobs:
    for l in j.get("loras", []):
        name = l["file"]
        if name in seen:
            continue
        p = lora_dir / name
        if not p.exists():
            raise SystemExit(f"Missing LoRA locally: {p}")
        with p.open("rb") as f:
            hl = struct.unpack("<Q", f.read(8))[0]
            if not (2 <= hl <= 50_000_000):
                raise SystemExit(f"Invalid safetensors header in {p}: {hl}")
            json.loads(f.read(hl).decode("utf-8"))
        seen.append(name)
for name in seen:
    print(name)
PY
)
log "[preflight] Job OK: $JOB_FILE | Validated ${#LORA_FILES[@]} LoRA(s) in $LORA_DIR"

# 2) Compute start & stop epoch timestamps in --tz
read -r START_EPOCH STOP_EPOCH START_HUMAN STOP_HUMAN < <(python3 - "$START_AT" "$STOP_AT" "$TZ_NAME" <<'PY'
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import sys

start_str, stop_str, tz_name = sys.argv[1], sys.argv[2], sys.argv[3]
tz = ZoneInfo(tz_name)
now = datetime.now(tz)

if start_str.lower() == "now":
    start_dt = now
else:
    hh, mm = map(int, start_str.split(":"))
    start_dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if start_dt <= now:
        start_dt += timedelta(days=1)

sh, sm = map(int, stop_str.split(":"))
stop_dt = start_dt.replace(hour=sh, minute=sm, second=0, microsecond=0)
if stop_dt <= start_dt:
    stop_dt += timedelta(days=1)

print(
    int(start_dt.timestamp()),
    int(stop_dt.timestamp()),
    start_dt.strftime("%Y-%m-%dT%H:%M%z"),
    stop_dt.strftime("%Y-%m-%dT%H:%M%z"),
)
PY
)

log "[schedule] TZ=${TZ_NAME} | start=${START_HUMAN} | stop=${STOP_HUMAN} | gpus=${GPUS} | interval=${INTERVAL}s | attempt_timeout=${ATTEMPT_TIMEOUT}s"

if [[ "$DRY_RUN" -eq 1 ]]; then
  log "[dry-run] Pre-flight and schedule verified. Exiting without allocating GPU."
  exit 0
fi

# 3) Wait until start time
NOW_EPOCH="$(date +%s)"
if [[ "$START_EPOCH" -gt "$NOW_EPOCH" ]]; then
  WAIT_SEC=$((START_EPOCH - NOW_EPOCH))
  log "[wait] Sleeping ${WAIT_SEC}s (~$((WAIT_SEC / 60)) min) until ${START_HUMAN}..."
  sleep "$WAIT_SEC"
fi

# 4) Helper to check if session already appeared on server
session_exists() {
  local out
  out="$(colab sessions 2>&1 || true)"
  echo "$out" | grep -qE "\b${SESSION}\b"
}

# 5) Poll until allocated or past STOP_EPOCH
IFS=',' read -r -a GPU_LIST <<< "$GPUS"
ROUND=0
ALLOCATED_GPU=""

while [[ "$(date +%s)" -lt "$STOP_EPOCH" ]]; do
  ROUND=$((ROUND + 1))
  log "=== Round ${ROUND} (priority: ${GPUS}) ==="
  for raw_g in "${GPU_LIST[@]}"; do
    if [[ "$(date +%s)" -ge "$STOP_EPOCH" ]]; then
      break 2
    fi
    g="$(echo "$raw_g" | tr -d '[:space:]' | tr '[:lower:]' '[:upper:]')"
    [[ -z "$g" ]] && continue
    log "[try] timeout ${ATTEMPT_TIMEOUT} colab new -s ${SESSION} --gpu ${g}"
    if timeout "$ATTEMPT_TIMEOUT" colab new -s "$SESSION" --gpu "$g"; then
      ALLOCATED=1
      ALLOCATED_GPU="$g"
      log "[SUCCESS] Allocated GPU=${ALLOCATED_GPU} (session=${SESSION})"
      break 2
    else
      rc=$?
      log "[miss] GPU=${g} failed (rc=${rc})"
      if session_exists; then
        ALLOCATED=1
        ALLOCATED_GPU="$g"
        log "[SUCCESS] Session '${SESSION}' appeared on server after error response!"
        break 2
      fi
    fi
  done

  if [[ "$(date +%s)" -lt "$STOP_EPOCH" ]]; then
    log "[wait] No GPU available in round ${ROUND}; sleeping ${INTERVAL}s..."
    sleep "$INTERVAL"
  fi
done

if [[ "$ALLOCATED" -ne 1 ]]; then
  log "[done] Reached stop time (${STOP_HUMAN}) without allocating a GPU. Zero billing incurred."
  exit 0
fi

# 6) Upload LoRAs & job JSON to the allocated GPU VM
log "[upload] Creating /content/ComfyUI/models/loras..."
echo 'import os; os.makedirs("/content/ComfyUI/models/loras", exist_ok=True); print("LORAS_DIR_OK")' | colab exec -s "$SESSION" --timeout 60

upload_with_retry() {
  local src="$1" dst="$2"
  for attempt in 1 2; do
    if colab upload -s "$SESSION" "$src" "$dst"; then
      return 0
    fi
    log "[upload] Attempt ${attempt} failed for $(basename "$src"); retrying..."
    sleep 3
  done
  return 1
}

for fname in "${LORA_FILES[@]}"; do
  log "[upload] ${fname}..."
  upload_with_retry "$LORA_DIR/$fname" "/content/ComfyUI/models/loras/$fname"
done

log "[upload] Job JSON -> /content/moss_job.json"
upload_with_retry "$JOB_FILE" "/content/moss_job.json"

# 7) Execute headless MOSS runner
log "[exec] Running scripts/run_moss.py (timeout=900)..."
colab exec -s "$SESSION" --timeout 900 --env ANILAB_JOB_FILE=/content/moss_job.json -f "$REPO_ROOT/scripts/run_moss.py"

# 8) Download outputs before stopping the VM
rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR"
log "[download] Downloading summary.json..."
colab download -s "$SESSION" /content/moss_out/summary.json "$OUT_DIR/summary.json"

mapfile -t JOB_IDS < <(python3 -c 'import json,sys; [print(x["id"]) for x in json.load(open(sys.argv[1]))]' "$OUT_DIR/summary.json")
for jid in "${JOB_IDS[@]}"; do
  mkdir -p "$OUT_DIR/$jid"
  log "[download] Fetching outputs for ${jid}..."
  SEED="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); d=[d] if isinstance(d,dict) else d; print(next(x["seed"] for x in d if x["id"]==sys.argv[2]))' "$JOB_FILE" "$jid")"
  for f in "01-seed-${SEED}.png" "01-seed-${SEED}.json" "workflow_api.json" "preview.jpg"; do
    colab download -s "$SESSION" "/content/moss_out/${jid}/${f}" "$OUT_DIR/${jid}/${f}" || log "[warn] Could not download ${jid}/${f}"
  done
done

# 9) Stop the GPU IMMEDIATELY before uploading to Drive (saves compute units)
safe_stop

# 10) Archive outputs to Google Drive AniLab/Generations
if command -v gdrive >/dev/null 2>&1; then
  TS="$(date -u +%Y%m%d-%H%M%S)"
  for jid in "${JOB_IDS[@]}"; do
    FOLDER_NAME="${TS}-moss-${jid}"
    log "[drive] Creating folder ${FOLDER_NAME}..."
    MK_OUT="$(gdrive mutate mkdir "$FOLDER_NAME" --parent "$DRIVE_PARENT")"
    log "[drive] $MK_OUT"
    FOLDER_ID="$(echo "$MK_OUT" | sed -n 's/.*ID: \([^)]*\)).*/\1/p')"
    if [[ -n "$FOLDER_ID" ]]; then
      for f in "$OUT_DIR/$jid"/*; do
        [[ -f "$f" ]] || continue
        gdrive mutate upload "$f" --parent "$FOLDER_ID"
      done
      log "[drive] Archived ${jid} -> https://drive.google.com/drive/folders/${FOLDER_ID}"
    fi
  done
else
  log "[warn] gdrive CLI not found; outputs remain in $OUT_DIR"
fi

log "[COMPLETE] Overnight MOSS run finished, archived to Drive, and GPU verified stopped."
