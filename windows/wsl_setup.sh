#!/usr/bin/env bash
# ClipForge inside WSL2 (Ubuntu 24.04), driven by windows/ClipForge-Windows.ps1.
#
#   sudo bash windows/wsl_setup.sh system   packages, ffmpeg, Node.js, fonts (as root)
#   bash windows/wsl_setup.sh user          uv, Python venv + CUDA stack, dashboard,
#                                           config tuned for the GPU (as your user)
#
# Both steps are safe to run again: anything already in place is checked and
# kept. Nothing here touches the Windows NVIDIA driver: WSL2 uses the Windows
# one (never install a Linux NVIDIA driver inside WSL).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
say() { printf '\n==> %s\n' "$*"; }
ok() { printf '    ok: %s\n' "$*"; }

# ffmpeg: a static GPL build with libass, libx264, NVENC and CUDA decode from
# BtbN/FFmpeg-Builds (Ubuntu 24.04's own ffmpeg is 6.1; the app is tested on
# 8.x). Release asset names change as FFmpeg versions come out, so they are
# looked up: an 8.x build first (what the app is tested on), then newer, then
# master. Ubuntu's package is the last resort.
FFMPEG_RELEASE_API="https://api.github.com/repos/BtbN/FFmpeg-Builds/releases/tags/latest"
FFMPEG_BASE="https://github.com/BtbN/FFmpeg-Builds/releases/download/latest"

ffmpeg_candidates() {
  local names
  names=$(curl -fsSL --retry 3 "$FFMPEG_RELEASE_API" 2>/dev/null |
    grep -oE '"name": *"ffmpeg-n[0-9.]+-latest-linux64-gpl-[0-9.]+\.tar\.xz"' |
    grep -oE 'ffmpeg-n[^"]+' | sort -V || true)
  { grep -E '^ffmpeg-n8\.' <<<"$names" | tail -1 || true
    grep -vE '^ffmpeg-n[1-8]\.' <<<"$names" || true
    echo "ffmpeg-master-latest-linux64-gpl.tar.xz"; } | awk 'NF && !seen[$0]++'
}

ffmpeg_good() {
  command -v ffmpeg >/dev/null || return 1
  local v major
  v=$(ffmpeg -version 2>/dev/null | head -1 | awk '{print $3}')
  if [[ "$v" == N-* ]]; then major=99            # a master build
  else major=$(sed -E 's/^n?([0-9]+).*/\1/' <<<"$v"); fi
  [[ "$major" =~ ^[0-9]+$ ]] && (( major >= 7 )) || return 1
  # Read the whole listing first: "ffmpeg | grep -q" under pipefail fails when
  # grep stops early and ffmpeg dies of SIGPIPE.
  local filters encoders
  filters=$(ffmpeg -hide_banner -filters 2>/dev/null) || return 1
  encoders=$(ffmpeg -hide_banner -encoders 2>/dev/null) || return 1
  grep -q " ass " <<<"$filters" && grep -q "h264_nvenc" <<<"$encoders"
}

install_ffmpeg() {
  local tmp url name
  tmp=$(mktemp -d)
  while read -r name; do
    url="$FFMPEG_BASE/$name"
    echo "    downloading $name"
    if curl -fL --retry 3 --connect-timeout 20 -o "$tmp/ff.tar.xz" "$url"; then
      rm -rf /opt/clipforge-ffmpeg && mkdir -p /opt/clipforge-ffmpeg
      tar -xJf "$tmp/ff.tar.xz" -C /opt/clipforge-ffmpeg --strip-components=1
      ln -sf /opt/clipforge-ffmpeg/bin/ffmpeg /usr/local/bin/ffmpeg
      ln -sf /opt/clipforge-ffmpeg/bin/ffprobe /usr/local/bin/ffprobe
      hash -r
      if ffmpeg_good; then
        rm -rf "$tmp"
        ok "$(ffmpeg -version | head -1)"
        return 0
      fi
      echo "    that build is missing something; trying the next one"
    fi
  done < <(ffmpeg_candidates)
  rm -rf "$tmp"
  echo "    falling back to Ubuntu's ffmpeg package"
  rm -f /usr/local/bin/ffmpeg /usr/local/bin/ffprobe
  apt-get install -y --no-install-recommends ffmpeg
  hash -r
  grep -q " ass " <<<"$(ffmpeg -hide_banner -filters 2>/dev/null)" || {
    echo "ERROR: no ffmpeg with libass could be installed"; exit 1; }
  ok "$(ffmpeg -version | head -1) (no NVENC check)"
}

system_setup() {
  [[ $EUID -eq 0 ]] || { echo "run as root: sudo bash $0 system"; exit 1; }
  export DEBIAN_FRONTEND=noninteractive

  say "Ubuntu packages"
  apt-get update -q
  # The runtime list of the Dockerfile (OpenCV/MediaPipe libs, fonts with the
  # Devanagari fallback) plus what the launcher and installers use.
  apt-get install -y --no-install-recommends \
    ca-certificates curl git xz-utils unzip iproute2 procps \
    libgl1 libglib2.0-0 libsm6 libxext6 libxrender1 \
    fontconfig fonts-liberation fonts-noto-core fonts-noto-color-emoji
  ok "packages"

  say "Node.js (dashboard)"
  local major=0
  command -v node >/dev/null && major=$(node -p 'process.versions.node.split(".")[0]')
  if (( major < 20 )); then
    curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
    apt-get install -y --no-install-recommends nodejs
  fi
  ok "node $(node --version)"

  say "ffmpeg (captions + NVENC)"
  if ffmpeg_good; then ok "$(ffmpeg -version | head -1)"; else install_ffmpeg; fi

  say "Caption fonts"
  # Same as the Dockerfile: the bundled fonts and the UI-name map, system-wide.
  mkdir -p /usr/local/share/fonts/openshorts
  cp "$REPO"/fonts/*.ttf /usr/local/share/fonts/openshorts/
  cp "$REPO/fonts/openshorts-fontmap.conf" /etc/fonts/conf.d/60-openshorts.conf
  fc-cache -f >/dev/null
  ok "$(ls "$REPO"/fonts/*.ttf | wc -l) fonts registered"

  say "NVIDIA GPU (from the Windows driver)"
  if [[ -x /usr/lib/wsl/lib/nvidia-smi ]] && /usr/lib/wsl/lib/nvidia-smi -L >/dev/null 2>&1; then
    ok "$(/usr/lib/wsl/lib/nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader)"
  else
    echo "    WARNING: no GPU visible in WSL. Update the NVIDIA driver on Windows,"
    echo "    then run: wsl --shutdown  and start setup again. (CPU mode works, slower.)"
  fi
}

user_setup() {
  [[ $EUID -ne 0 ]] || { echo "run as your normal user, not root"; exit 1; }
  export PATH="$HOME/.local/bin:$HOME/.deno/bin:$PATH"
  cd "$REPO"

  say "uv (Python manager)"
  command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
  ok "$(uv --version)"

  say "Python environment + ML stack + dashboard (first run: 10-20 minutes)"
  ./clipforge.sh setup

  say "Config tuned for this machine"
  local cfg=(.venv/bin/python tools/config_set.py)
  if [[ "$(cat .clipforge/build 2>/dev/null)" == gpu ]]; then
    local vram
    vram=$(/usr/lib/wsl/lib/nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits 2>/dev/null | head -1 || echo 0)
    "${cfg[@]}" transcription.whisper_device cuda
    # int8_float16 keeps large-v3-turbo near 1 GB of VRAM: it fits a 4 GB card
    # next to the tracker, and is the best caption model for Hindi/Hinglish.
    "${cfg[@]}" transcription.whisper_compute int8_float16
    "${cfg[@]}" transcription.whisper_model large-v3-turbo
    "${cfg[@]}" processing.ffmpeg_encoder auto
    "${cfg[@]}" processing.max_concurrent_jobs 1
    if [[ "${vram:-0}" =~ ^[0-9]+$ ]] && (( vram >= 7000 )); then
      "${cfg[@]}" processing.clip_workers 3
    else
      "${cfg[@]}" processing.clip_workers 2
    fi
  else
    "${cfg[@]}" processing.max_concurrent_jobs 1
    "${cfg[@]}" processing.clip_workers 2
  fi
  if [[ -n "${CLIPFORGE_GEMINI_KEY_FILE:-}" && -s "$CLIPFORGE_GEMINI_KEY_FILE" ]]; then
    "${cfg[@]}" llm.gemini.api_key --stdin <"$CLIPFORGE_GEMINI_KEY_FILE"
  fi
  ok "clipforge.config.yaml"
}

case "${1:-}" in
  system) system_setup ;;
  user) user_setup ;;
  *) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
