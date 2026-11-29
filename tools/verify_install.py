#!/usr/bin/env python3
"""Check that this machine can run ClipForge, and say exactly what is missing.

    .venv/bin/python tools/verify_install.py          quick checks (seconds)
    .venv/bin/python tools/verify_install.py --deep   also runs the GPU, ffmpeg,
                                                      Whisper and Gemini for real

Every line is PASS, WARN (works, but slower or degraded) or FAIL (a job will
not run). Exit status 1 when anything FAILs. Secrets are never printed.
Run by ./clipforge.sh verify and by the Windows installer after setup.
"""
from __future__ import annotations

import argparse
import importlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RESULTS: list[tuple[str, str, str]] = []


def report(status: str, name: str, detail: str = "") -> None:
    RESULTS.append((status, name, detail))
    mark = {"PASS": "  ok ", "WARN": "warn ", "FAIL": "FAIL ", "INFO": "info "}[status]
    print(f"[{mark}] {name}{': ' + detail if detail else ''}", flush=True)


def run(cmd, timeout=120, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)


# --- checks ----------------------------------------------------------------

def check_python():
    v = sys.version_info
    if (v.major, v.minor) == (3, 11):
        report("PASS", "python", f"{v.major}.{v.minor}.{v.micro}")
    else:
        report("WARN", "python", f"{v.major}.{v.minor} (tested on 3.11)")


MODULES = [
    ("fastapi", True), ("uvicorn", True), ("cv2", True), ("numpy", True),
    ("faster_whisper", True), ("google.genai", True), ("yt_dlp", True),
    ("mediapipe", True), ("ultralytics", True), ("torch", True),
    ("scenedetect", False), ("demucs.apply", False), ("PIL", True), ("yaml", True),
]


def check_modules():
    for name, required in MODULES:
        try:
            importlib.import_module(name)
            report("PASS", f"import {name}")
        except Exception as e:  # ImportError, or a missing shared library
            report("FAIL" if required else "WARN", f"import {name}",
                   f"{type(e).__name__}: {str(e)[:120]}")


def _ffmpeg_lists():
    enc = run(["ffmpeg", "-hide_banner", "-encoders"]).stdout
    flt = run(["ffmpeg", "-hide_banner", "-filters"]).stdout
    return enc, flt


def check_ffmpeg(deep: bool, has_gpu: bool):
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            report("FAIL", tool, "not found on PATH")
            return
    first = run(["ffmpeg", "-version"]).stdout.splitlines()[0]
    report("PASS", "ffmpeg", first[:80])
    enc, flt = _ffmpeg_lists()
    report("PASS" if " ass " in flt else "FAIL", "ffmpeg libass (captions)",
           "" if " ass " in flt else "this ffmpeg cannot burn captions")
    report("PASS" if "libx264" in enc else "FAIL", "ffmpeg libx264")
    for name in ("loudnorm", "afftdn", "acompressor"):
        if f" {name} " not in flt:
            report("FAIL", f"ffmpeg filter {name}", "missing")
    if "h264_nvenc" not in enc:
        report("WARN" if has_gpu else "INFO", "ffmpeg h264_nvenc",
               "not built in: clips encode on the CPU")
        return
    if not has_gpu:
        report("INFO", "ffmpeg h264_nvenc", "built in, no NVIDIA GPU here (CPU encoding)")
        return
    if not deep:
        report("INFO", "ffmpeg h264_nvenc", "built in (run --deep to test the GPU)")
        return
    r = run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
             "testsrc2=size=1280x720:rate=30:duration=1", "-c:v", "h264_nvenc",
             "-f", "null", "-"], timeout=60)
    if r.returncode == 0:
        report("PASS", "NVENC hardware encoding", "works")
    else:
        report("WARN", "NVENC hardware encoding",
               f"not usable, clips encode on the CPU ({(r.stderr or '').strip()[-120:]})")


def check_gpu(deep: bool):
    smi = shutil.which("nvidia-smi") or (
        "/usr/lib/wsl/lib/nvidia-smi" if os.path.exists("/usr/lib/wsl/lib/nvidia-smi") else None)
    if not smi:
        report("INFO", "NVIDIA GPU", "none found: CPU mode")
        return False
    r = run([smi, "--query-gpu=name,memory.total,driver_version",
             "--format=csv,noheader"], timeout=30)
    if r.returncode != 0:
        report("WARN", "NVIDIA GPU", f"nvidia-smi failed: {r.stderr.strip()[:120]}")
        return False
    report("PASS", "NVIDIA GPU", r.stdout.strip().splitlines()[0])
    try:
        import torch
        if torch.cuda.is_available():
            free, total = torch.cuda.mem_get_info()
            report("PASS", "PyTorch CUDA",
                   f"{torch.cuda.get_device_name(0)}, {free / 2**30:.1f} of {total / 2**30:.1f} GB free")
        else:
            report("FAIL", "PyTorch CUDA",
                   f"torch {torch.__version__} cannot use the GPU (CPU build, or the "
                   "Windows NVIDIA driver is too old for CUDA 13: update it)")
    except Exception as e:
        report("FAIL", "PyTorch CUDA", f"{type(e).__name__}: {e}")
    try:
        import ctranslate2
        n = ctranslate2.get_cuda_device_count()
        report("PASS" if n else "FAIL", "Whisper (CTranslate2) CUDA",
               f"{n} device(s)" if n else "no CUDA device visible")
    except Exception as e:
        report("FAIL", "Whisper (CTranslate2) CUDA", f"{type(e).__name__}: {e}")
    if deep:
        check_whisper_gpu()
    return True


def check_whisper_gpu():
    """Load the tiny model on the GPU and transcribe a second of tone: this is
    where a missing cuBLAS / cuDNN library shows up (at inference, not import)."""
    try:
        import numpy as np
        from faster_whisper import WhisperModel
        t0 = time.time()
        model = WhisperModel("tiny", device="cuda",
                             compute_type=os.environ.get("WHISPER_COMPUTE") or "int8_float16")
        audio = (0.1 * np.sin(2 * np.pi * 440 * np.arange(16000) / 16000)).astype(np.float32)
        list(model.transcribe(audio, beam_size=1)[0])
        report("PASS", "Whisper on the GPU", f"tiny model ran in {time.time() - t0:.1f}s")
        del model
    except Exception as e:
        report("FAIL", "Whisper on the GPU",
               f"{type(e).__name__}: {str(e)[:160]} (cuBLAS/cuDNN libraries: re-run setup)")


def check_demucs():
    hub = Path(os.environ.get("TORCH_HOME", Path.home() / ".cache" / "torch")) / "hub" / "checkpoints"
    have = any(p.name.startswith("955717e8") for p in hub.glob("*.th")) if hub.exists() else False
    report("PASS" if have else "WARN", "voice focus model (htdemucs)",
           "downloaded" if have else "not downloaded yet: the first job fetches ~80 MB")


def check_fonts():
    """Captions use the bundled fonts folder (libass fontsdir), so only the
    files matter; fontconfig supplies the fallback for Hindi and other scripts."""
    from subtitles import _FONT_DIR, _FONT_FILES
    missing = sorted({f for f in _FONT_FILES.values()
                      if not os.path.exists(os.path.join(_FONT_DIR, f))})
    report("FAIL" if missing else "PASS", "caption fonts",
           f"missing {', '.join(missing)}" if missing else f"{len(set(_FONT_FILES.values()))} bundled")
    if not shutil.which("fc-match"):
        report("WARN", "fontconfig", "fc-match missing: Hindi captions may show boxes")
        return
    got = run(["fc-match", "-f", "%{family}", ":lang=hi"]).stdout
    ok = "Noto" in got or "Devanagari" in got or "Lohit" in got
    report("PASS" if ok else "WARN", "Hindi (Devanagari) font",
           got[:60] if ok else "none: install fonts-noto-core")


def check_tools():
    node = shutil.which("node")
    if node:
        v = run([node, "--version"]).stdout.strip()
        major = int(v.lstrip("v").split(".")[0] or 0)
        report("PASS" if major >= 20 else "FAIL", "node", v)
    else:
        report("FAIL", "node", "not found (the dashboard needs Node.js 20+)")
    report("PASS" if (ROOT / "dashboard" / "node_modules" / "vite").exists() else "FAIL",
           "dashboard packages", "" if (ROOT / "dashboard" / "node_modules").exists()
           else "run ./clipforge.sh setup")
    deno = shutil.which("deno") or (Path.home() / ".deno" / "bin" / "deno").exists()
    report("PASS" if deno else "WARN", "deno (YouTube challenge solver)",
           "" if deno else "some YouTube downloads may fail")
    report("PASS" if shutil.which("ss") else "WARN", "ss (port check)")


def check_config(deep: bool):
    path = ROOT / "clipforge.config.yaml"
    if not path.exists():
        report("FAIL", "config file", "clipforge.config.yaml missing: run setup")
        return
    import clipforge_config as cc
    try:
        values = cc.load(path)
    except Exception as e:
        report("FAIL", "config file", f"{type(e).__name__}: {e}")
        return
    report("PASS", "config file", str(path.name))
    key = os.environ.get("GEMINI_API_KEY") or values.get("GEMINI_API_KEY")
    if not key:
        report("FAIL", "Gemini API key", "not set: put it in llm.gemini.api_key")
    else:
        report("PASS", "Gemini API key", "set")
        if deep:
            check_gemini(key)
    for env, label in (("WHISPER_DEVICE", "transcription device"),
                       ("WHISPER_MODEL", "Whisper model"),
                       ("FFMPEG_ENCODER", "video encoder"),
                       ("CLIP_WORKERS", "clips in parallel"),
                       ("VOICE_FOCUS", "voice focus")):
        report("INFO", label, values.get(env) or "default")


def check_gemini(key: str):
    try:
        import gemini_worker
        client = gemini_worker.make_client(key, 60)
        last = None
        for model in [os.environ.get("GEMINI_MODEL") or "gemini-3.1-flash-lite"] + \
                gemini_worker.fallback_models(""):
            try:
                client.models.generate_content(model=model, contents="Reply with: ok")
                report("PASS", "Gemini API", f"{model} answers")
                return
            except Exception as e:
                last = e
                if not (gemini_worker.is_overload(e) or gemini_worker.is_unavailable_model(e)):
                    break
        report("FAIL", "Gemini API", f"{str(last)[:160]}")
    except Exception as e:
        report("FAIL", "Gemini API", f"{type(e).__name__}: {str(e)[:160]}")


def check_render_smoke():
    """Burn a caption on a 2-second clip with the app's own code: libass,
    the bundled fonts, the audio chain and the encoder together."""
    try:
        import subtitles
        with tempfile.TemporaryDirectory() as tmp:
            src, ass, out = (os.path.join(tmp, n) for n in ("in.mp4", "c.ass", "out.mp4"))
            r = run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                     "testsrc2=size=1080x1920:rate=30:duration=2", "-f", "lavfi", "-i",
                     "sine=frequency=300:duration=2", "-c:v", "libx264", "-preset", "ultrafast",
                     "-c:a", "aac", "-shortest", src], timeout=120)
            if r.returncode:
                raise RuntimeError(r.stderr[-200:])
            words = {"segments": [{"words": [
                {"word": " ready", "start": 0.1, "end": 0.8},
                {"word": " to", "start": 0.8, "end": 1.1},
                {"word": " clip", "start": 1.1, "end": 1.9}]}]}
            st = subtitles.resolve_caption_style("mrbeast", 100, "lower")
            ok = subtitles.generate_ass(words, 0, 2, ass, fontsize=st["font_size"],
                                        font_name=st["font_name"], effect=st["effect"],
                                        uppercase=True, alignment="lower",
                                        emphasis=["clip"], emphasis_color="#22E55C")
            if not ok:
                raise RuntimeError("caption file not written")
            subtitles.burn_subtitles(src, ass, out)
            size = os.path.getsize(out) if os.path.exists(out) else 0
            if size < 1000:
                raise RuntimeError("no output")
        report("PASS", "caption render test", "captions burned on a test clip")
    except Exception as e:
        report("FAIL", "caption render test", f"{type(e).__name__}: {str(e)[:200]}")


def check_disk():
    out = ROOT / "output"
    out.mkdir(exist_ok=True)
    free = shutil.disk_usage(out).free / 2**30
    report("PASS" if free >= 20 else "WARN", "free disk space", f"{free:.0f} GB"
           + ("" if free >= 20 else " (keep 20+ GB free for sources and clips)"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--deep", action="store_true", help="run the GPU/ffmpeg/Gemini for real")
    args = ap.parse_args(argv)
    os.chdir(ROOT)
    print(f"ClipForge install check ({'deep' if args.deep else 'quick'}) in {ROOT}\n")
    check_python()
    check_modules()
    has_gpu = check_gpu(args.deep)
    check_ffmpeg(args.deep, has_gpu)
    check_demucs()
    check_fonts()
    check_tools()
    check_config(args.deep)
    check_disk()
    if args.deep:
        check_render_smoke()
    fails = [r for r in RESULTS if r[0] == "FAIL"]
    warns = [r for r in RESULTS if r[0] == "WARN"]
    print()
    if fails:
        print(f"RESULT: {len(fails)} problem(s) to fix before running jobs:")
        for _, name, detail in fails:
            print(f"  - {name}: {detail}")
        return 1
    print(f"RESULT: ready ({len(warns)} warning(s)).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
