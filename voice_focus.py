"""Voice focus: pull the speaker forward when a music bed sits under them.

Podcasts and talks are often published with a music bed mixed into the same
track as the voice. Measured on a real source (nov-2026): the bed sat only
~12.5 dB under the voice, and the speech chain (compressor + loudness pass)
narrowed that to ~10.8 dB in the delivered clip, because the compressor lifts
everything between words — which is the bed. On a phone speaker that reads as
"the music is fine, the voice is quiet".

No EQ or compressor can take a music bed out of the voice's own frequencies, so
this separates the clip's audio into voice and everything else with Demucs
(htdemucs, CPU ~1.2x real time), turns the rest down by MUSIC_DUCK_DB and sums
them again. The speech chain then runs on a voice-forward mix. The bed is
lowered, not removed: removing it entirely exposes separation artefacts on the
voice, and a faint bed masks them.

It runs on the RAW source stretch (before the speech chain), and the cut takes
its audio from the remix. Everything here is optional and fails open: no
Demucs installed, no model, an error — the clip keeps its original audio.

Modes (VOICE_FOCUS / config render.voice_focus):
  auto (default) — separate, and use the remix only when the bed is within
                   MUSIC_GAP_DB of the voice (a clean recording is left as is);
  on             — always use the remix;
  off            — never separate.
The job's category can switch it off (gaming, sports, music keep their sound;
see clip_categories).
"""
import os
import subprocess
import threading
import time

import numpy as np

MODES = ("auto", "on", "off")
MODEL_NAME = "htdemucs"
SAMPLE_RATE = 44100

# One separation at a time per process: the model holds ~1.4 GB while it runs,
# and clips render in parallel threads (CLIP_WORKERS).
_LOCK = threading.Lock()
_MODEL = None
_MODEL_FAILED = False


_ALIASES = {"true": "on", "1": "on", "yes": "on", "false": "off", "0": "off", "no": "off"}


def mode():
    value = os.environ.get("VOICE_FOCUS", "auto").strip().lower()
    value = _ALIASES.get(value, value)  # YAML reads a bare on/off as a bool
    return value if value in MODES else "auto"


def duck_db():
    """How much quieter the bed ends up, in dB (positive)."""
    try:
        return max(0.0, min(40.0, float(os.environ.get("MUSIC_DUCK_DB", "") or 12)))
    except ValueError:
        return 12.0


def gap_threshold_db():
    """auto: a bed further than this under the voice is left alone."""
    try:
        return max(0.0, min(60.0, float(os.environ.get("MUSIC_GAP_DB", "") or 20)))
    except ValueError:
        return 20.0


def available():
    """Demucs importable (the model itself is fetched on first use)."""
    try:
        import demucs.apply  # noqa: F401
        import demucs.pretrained  # noqa: F401
        return True
    except Exception:
        return False


def _model():
    global _MODEL, _MODEL_FAILED
    if _MODEL is None and not _MODEL_FAILED:
        try:
            from demucs.pretrained import get_model
            _MODEL = get_model(MODEL_NAME)
            _MODEL.eval()
        except Exception as e:
            _MODEL_FAILED = True
            print(f"   🎙️ Voice focus unavailable ({type(e).__name__}: {e}); "
                  "clips keep their original audio.")
    return _MODEL


def _rms_db(x):
    return 20.0 * float(np.log10(float(np.sqrt(np.mean(np.square(x)))) + 1e-9))


def remix(voice, rest, duck):
    """voice + rest lowered by ``duck`` dB. Arrays (channels, samples)."""
    return voice + rest * (10.0 ** (-float(duck) / 20.0))


def decide(voice_db, rest_db, current_mode=None, threshold=None):
    """Whether to use the remix, from the stems' levels."""
    current_mode = current_mode or mode()
    if current_mode == "off":
        return False
    if current_mode == "on":
        return True
    threshold = gap_threshold_db() if threshold is None else threshold
    return (voice_db - rest_db) < threshold


def _decode(source, start, end):
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{float(start):.3f}", "-to", f"{float(end):.3f}",
           "-i", source, "-vn", "-f", "f32le", "-ac", "2", "-ar", str(SAMPLE_RATE), "-"]
    raw = subprocess.run(cmd, capture_output=True, timeout=600).stdout
    data = np.frombuffer(raw, dtype=np.float32)
    if data.size < SAMPLE_RATE:  # under half a second of stereo: nothing to do
        return None
    return data[: data.size - data.size % 2].reshape(-1, 2).T.copy()


def device():
    """cuda when a GPU is usable (VOICE_FOCUS_DEVICE=cpu forces the CPU)."""
    if os.environ.get("VOICE_FOCUS_DEVICE", "auto").strip().lower() == "cpu":
        return "cpu"
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def _separate(wav):
    import torch
    from demucs.apply import apply_model
    model = _model()
    if model is None:
        return None
    threads = max(1, (os.cpu_count() or 2) - 2)
    torch.set_num_threads(threads)
    x = torch.from_numpy(wav)
    ref = x.mean(0)
    mean, std = float(ref.mean()), float(ref.std()) or 1.0

    def run(dev):
        with torch.no_grad():
            return apply_model(model, ((x - mean) / std)[None], shifts=0, split=True,
                               overlap=0.25, progress=False, device=dev)[0].cpu()

    dev = device()
    try:
        out = run(dev)
    except RuntimeError as e:
        # A small card (4 GB) can be full while a clip renders next to this:
        # the CPU gives the same result, only slower.
        if dev != "cuda":
            raise
        print(f"   🎙️ Voice focus: GPU busy ({str(e)[:60]}); separating on the CPU.")
        torch.cuda.empty_cache()
        out = run("cpu")
    finally:
        if dev == "cuda":
            torch.cuda.empty_cache()
    out = out * std + mean
    voice = out[model.sources.index("vocals")].numpy()
    rest = out.sum(0).numpy() - voice
    return voice, rest


def prepare(source, start, end, out_path):
    """Write a voice-forward remix of ``source`` [start, end] to ``out_path``.

    Returns (path or None, report). The path is set only when the remix should
    replace the clip's audio; the report always says what happened, for the
    clip's metadata.
    """
    current = mode()
    report = {"mode": current, "applied": False}
    if current == "off":
        return None, report
    if not available():
        report["skipped"] = "demucs not installed"
        return None, report
    t0 = time.time()
    try:
        wav = _decode(source, start, end)
        if wav is None:
            report["skipped"] = "no audio"
            return None, report
        with _LOCK:
            stems = _separate(wav)
        if stems is None:
            report["skipped"] = "model unavailable"
            return None, report
        voice, rest = stems
        voice_db, rest_db = _rms_db(voice), _rms_db(rest)
        report.update(voice_db=round(voice_db, 1), music_db=round(rest_db, 1),
                      gap_db=round(voice_db - rest_db, 1))
        if not decide(voice_db, rest_db, current):
            report["skipped"] = "no music bed"
            return None, report
        duck = duck_db()
        mixed = remix(voice, rest, duck).astype(np.float32)
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SAMPLE_RATE),
               "-ac", "2", "-i", "-", "-c:a", "pcm_f32le", out_path]
        r = subprocess.run(cmd, input=mixed.T.tobytes(), capture_output=True, timeout=600)
        if r.returncode != 0 or not os.path.exists(out_path):
            report["skipped"] = "write failed"
            return None, report
        report.update(applied=True, duck_db=duck,
                      gap_after_db=round(voice_db - rest_db + duck, 1))
        return out_path, report
    except Exception as e:
        report["skipped"] = f"{type(e).__name__}"
        print(f"   🎙️ Voice focus skipped: {type(e).__name__}: {e}")
        return None, report
    finally:
        report["seconds"] = round(time.time() - t0, 1)
