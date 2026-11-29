#!/usr/bin/env bash
# ClipForge launcher (self-hosted, no Docker needed).
#
#   ./clipforge.sh setup          one-time: Python 3.11 venv + ML stack + dashboard deps
#                                 (NVIDIA GPU found -> CUDA build; CLIPFORGE_GPU=0/1 forces)
#   ./clipforge.sh verify         check the install (add --deep to test GPU, ffmpeg, Gemini)
#   ./clipforge.sh update         git pull + setup + restart (keeps your config)
#   ./clipforge.sh start          backend + dashboard (free ports picked automatically)
#   ./clipforge.sh stop           stops only what this script started
#   ./clipforge.sh status         ports, PIDs, YouTube connection
#   ./clipforge.sh logs           follow the backend log
#   ./clipforge.sh test           backend tests + dashboard lint/build
#   ./clipforge.sh youtube-auth   connect your YouTube channel (one time)
#
# Ports: BACKEND_PORT (default 8000) and FRONTEND_PORT (default 5175). A busy
# port is never taken over: the next free one is used instead.
# Windows: see windows/ClipForge-Windows.ps1 (runs this script inside WSL2).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN="$ROOT/.clipforge/run"
VENV="$ROOT/.venv"
PY="$VENV/bin/python"
mkdir -p "$RUN"
chmod 700 "$ROOT/.clipforge" 2>/dev/null || true
export PATH="$HOME/.deno/bin:$PATH"

port_busy() {
  # Read the whole listing first: grep -q under pipefail can report a busy port as free.
  local listing; listing=$(ss -ltn 2>/dev/null | awk '{print $4}')
  grep -E "[:.]$1\$" >/dev/null <<<"$listing"
}
free_port() {
  local p="$1"
  while port_busy "$p"; do p=$((p + 1)); done
  echo "$p"
}
# A PID file can outlive its process (reboot, crash) and the number can be reused by
# another program: a service is ours only while its working directory is this project.
alive() {
  [[ -f "$RUN/$1.pid" ]] || return 1
  local pid cwd; pid=$(cat "$RUN/$1.pid")
  [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null || return 1
  cwd=$(readlink "/proc/$pid/cwd" 2>/dev/null || true)
  [[ -z "$cwd" || "$cwd" == "$ROOT" || "$cwd" == "$ROOT"/* ]]
}

# Start a service detached from whoever ran "start": its own session (setsid),
# no terminal input. WSL ends every process left in a "wsl.exe" call's session
# when that call returns, so without this the app stops right after "start"
# (the Windows launcher runs it that way). bash writes its own PID and then
# execs the service, so the PID file names the service itself.
spawn() {   # spawn <name> <dir> <command...>
  local name=$1 dir=$2; shift 2
  local detach=(); command -v setsid >/dev/null && detach=(setsid)
  rm -f "$RUN/$name.pid"
  (cd "$dir" && exec ${detach[@]+"${detach[@]}"} bash -c 'echo $$ >"$0"; exec nohup "$@"' \
      "$RUN/$name.pid" "$@") >"$RUN/$name.log" 2>&1 </dev/null &
  for _ in $(seq 1 50); do [[ -s "$RUN/$name.pid" ]] && return 0; sleep 0.1; done
  echo "$name did not start"; return 1
}

# nvidia-smi on PATH, or where WSL2 puts the Windows driver's copy.
nvidia_smi() {
  if command -v nvidia-smi >/dev/null; then command -v nvidia-smi
  elif [[ -x /usr/lib/wsl/lib/nvidia-smi ]]; then echo /usr/lib/wsl/lib/nvidia-smi
  else return 1; fi
}
want_gpu() {
  case "${CLIPFORGE_GPU:-auto}" in
    1|true|yes) return 0 ;;
    0|false|no) return 1 ;;
  esac
  local smi; smi=$(nvidia_smi) || return 1
  "$smi" -L >/dev/null 2>&1
}
# The CUDA user-space libraries the GPU lock installs (cuBLAS/cuDNN for
# Whisper's CTranslate2), as the Dockerfile's LD_LIBRARY_PATH does.
gpu_lib_path() {
  local sp d out=""
  sp=$("$PY" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])' 2>/dev/null) || return 0
  for d in "$sp"/nvidia/cublas/lib "$sp"/nvidia/cudnn/lib "$sp"/nvidia/cuda_runtime/lib "$sp"/nvidia/cu13/lib; do
    [[ -d "$d" ]] && out="$out:$d"
  done
  [[ -d /usr/lib/wsl/lib ]] && out="$out:/usr/lib/wsl/lib"
  echo "${out#:}"
}

cmd_setup() {
  command -v uv >/dev/null || { echo "Install uv first: https://docs.astral.sh/uv/"; exit 1; }
  command -v ffmpeg >/dev/null || { echo "Install ffmpeg (with libass): sudo apt install ffmpeg"; exit 1; }
  command -v node >/dev/null || { echo "Install Node.js 20+"; exit 1; }
  grep -q " ass " <<<"$(ffmpeg -hide_banner -filters 2>/dev/null)" || {
    echo "This ffmpeg has no libass (captions cannot be burned). Install a full build."; exit 1; }
  [[ -x "$PY" ]] || uv venv --python 3.11 "$VENV"
  if want_gpu; then
    echo "NVIDIA GPU found: installing the CUDA build (several GB, first time only)."
    # The GPU image's full lock: torch with CUDA, cuBLAS/cuDNN for Whisper,
    # onnxruntime-gpu. onnxruntime and onnxruntime-gpu share one import name,
    # so the GPU wheel is written again last (as the Dockerfile does).
    local swap=()
    # A CPU torch ("2.11.0+cpu") satisfies "torch==2.11.0": replace it explicitly.
    "$PY" -c 'import sys, torch; sys.exit(0 if torch.version.cuda else 1)' 2>/dev/null ||
      swap=(--reinstall-package torch --reinstall-package torchvision)
    uv pip install --python "$PY" --no-deps "${swap[@]}" -r "$ROOT/requirements-gpu.lock"
    uv pip install --python "$PY" --no-deps --reinstall \
      "$(grep -E '^onnxruntime-gpu==' "$ROOT/requirements-gpu.lock")"
    echo gpu >"$ROOT/.clipforge/build"
  else
    # CPU builds of torch, as the Dockerfile does (PyPI's default pulls GBs of CUDA).
    uv pip install --python "$PY" --index-url https://download.pytorch.org/whl/cpu \
      torch==2.11.0 torchvision==0.26.0
    uv pip install --python "$PY" --no-deps -r "$ROOT/requirements-cpu.lock"
    echo cpu >"$ROOT/.clipforge/build"
  fi
  uv pip install --python "$PY" --no-deps -r "$ROOT/requirements-billing.txt" || true
  uv pip install --python "$PY" pytest
  # yt-dlp must keep up with YouTube (its JS challenge changes every few weeks
  # and an old build downloads slowly or not at all): newest stable release on
  # every setup/update, as the Docker image does. The locked one stays if
  # this fails (offline).
  uv pip install --python "$PY" --upgrade --no-deps yt-dlp yt-dlp-ejs ||
    echo "    (could not upgrade yt-dlp; keeping $("$PY" -c 'import yt_dlp; print(yt_dlp.version.__version__)'))"
  # Voice focus (voice_focus.py): Demucs separates speech from a music bed.
  # --no-deps: it runs on the torch above, without torchaudio.
  uv pip install --python "$PY" --no-deps demucs==4.1.0 julius==0.2.8 einops==0.8.2 \
    lameenc==1.9.0 openunmix==1.3.0
  # Fetch the separation model now (~80 MB) instead of during the first job.
  "$PY" -c "from demucs.pretrained import get_model; get_model('htdemucs')" || true
  command -v deno >/dev/null || curl -fsSL https://deno.land/install.sh | \
    DENO_INSTALL="$HOME/.deno" sh -s -- -y --no-modify-path
  (cd "$ROOT/dashboard" && npm ci)
  [[ -f "$ROOT/clipforge.config.yaml" ]] || {
    cp "$ROOT/clipforge.config.example.yaml" "$ROOT/clipforge.config.yaml"
    chmod 600 "$ROOT/clipforge.config.yaml"
    echo "Created clipforge.config.yaml: add your Gemini key (llm.gemini.api_key)."
  }
  echo "Setup done ($(cat "$ROOT/.clipforge/build") build). Next: ./clipforge.sh verify, then ./clipforge.sh start"
}

cmd_update() {
  cd "$ROOT"
  local branch; branch=$(git rev-parse --abbrev-ref HEAD)
  git pull --ff-only origin "$branch"
  cmd_setup
  if alive backend || alive frontend; then cmd_stop; cmd_start; fi
}

cmd_start() {
  [[ -x "$PY" ]] || { echo "Run ./clipforge.sh setup first."; exit 1; }
  local bp fp
  cd "$ROOT"
  if alive backend; then
    bp=$(cat "$RUN/backend.port")
  else
    bp=$(free_port "${BACKEND_PORT:-8000}")
    local libs; libs=$(gpu_lib_path)
    spawn backend "$ROOT" env LD_LIBRARY_PATH="${libs}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
      "$VENV/bin/uvicorn" app:app --host 127.0.0.1 --port "$bp"
    echo "$bp" >"$RUN/backend.port"
    for _ in $(seq 1 90); do
      curl -sf "http://127.0.0.1:$bp/api/config" >/dev/null && break
      alive backend || { echo "Backend failed to start:"; tail -20 "$RUN/backend.log"; exit 1; }
      sleep 1
    done
  fi
  if alive frontend; then
    fp=$(cat "$RUN/frontend.port")
  else
    fp=$(free_port "${FRONTEND_PORT:-5175}")
    spawn frontend "$ROOT/dashboard" env VITE_PROXY_TARGET="http://127.0.0.1:$bp" \
      node node_modules/vite/bin/vite.js --host 127.0.0.1 --port "$fp" --strictPort
    echo "$fp" >"$RUN/frontend.port"
    for _ in $(seq 1 60); do
      curl -sf -o /dev/null "http://127.0.0.1:$fp/" && break
      alive frontend || { echo "Dashboard failed to start:"; tail -20 "$RUN/frontend.log"; exit 1; }
      sleep 1
    done
  fi
  echo "Backend : http://127.0.0.1:$bp   (API docs: /docs)"
  echo "Open    : http://127.0.0.1:$fp/#app"
}

cmd_stop() {
  for svc in frontend backend; do
    if alive "$svc"; then
      local pid; pid=$(cat "$RUN/$svc.pid")
      pkill -TERM -P "$pid" 2>/dev/null || true
      kill -TERM "$pid" 2>/dev/null || true
      # Wait for it to go (the backend finishes its requests first), so a restart
      # gets the same port back.
      for _ in $(seq 1 40); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
      echo "stopped $svc (pid $pid)"
    fi
    rm -f "$RUN/$svc.pid"
  done
}

cmd_status() {
  for svc in backend frontend; do
    if alive "$svc"; then echo "$svc: running on port $(cat "$RUN/$svc.port") (pid $(cat "$RUN/$svc.pid"))"
    else echo "$svc: stopped"; fi
  done
  [[ -x "$PY" ]] && (cd "$ROOT" && "$PY" youtube_publisher.py status 2>/dev/null) || true
}

case "${1:-}" in
  setup) cmd_setup ;;
  start) cmd_start ;;
  stop) cmd_stop ;;
  restart) cmd_stop; cmd_start ;;
  status) cmd_status ;;
  update) cmd_update ;;
  verify) shift; cd "$ROOT" && LD_LIBRARY_PATH="$(gpu_lib_path)${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
            "$PY" tools/verify_install.py "$@" ;;
  logs) tail -f "$RUN/backend.log" ;;
  test) cd "$ROOT" && "$PY" -m pytest tests/ -q && (cd dashboard && npm run lint && npm run build) ;;
  youtube-auth) cd "$ROOT" && "$PY" youtube_publisher.py auth ;;
  *) sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
